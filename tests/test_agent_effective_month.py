"""The effective period is typed before any art/layout/write action."""
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pcal
from printcal import ROOT, Problem, build, package, review, setfile

ERROR = "start_month: integer 1..12"


class AgentEffectiveMonth(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.raw = json.loads((ROOT / "sets/dreamship-desk-2027.json").read_text())
        self.raw["id"] = "qa-month"
        self.sheet = self.root / "completed.json"
        self.sheet.write_bytes(b"synthetic prior sheet")
        self.prior = self.path.with_suffix(".review.json")
        self.prior.write_bytes(b"synthetic prior record")

    def save(self, raw):
        self.path.write_text(json.dumps(raw))
        return self.path.read_bytes()

    def test_noninteger_and_out_of_range_are_early_problems(self):
        for value in (True, False, 1.0, 7.0, 0, 13, 1.5, "7", None, [], {}):
            with self.subTest(value=repr(value)):
                before = self.save({**self.raw, "start_month": value})
                with mock.patch.object(setfile, "_art") as art, \
                     mock.patch.object(setfile, "load_template") as template:
                    with self.assertRaises(Problem) as caught:
                        setfile.load_set(self.path)
                    self.assertEqual(caught.exception.items, [ERROR])
                    art.assert_not_called()
                    template.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)
        # Do not discard id/year findings already collected before the month guard.
        before = self.save({**self.raw, "id": "BAD ID", "year": 1800, "start_month": True})
        with mock.patch.object(setfile, "_art") as art:
            with self.assertRaises(Problem) as caught:
                setfile.load_set(self.path)
            self.assertEqual(caught.exception.items, [
                "id: lowercase letters, digits and '-' only", "year: integer 1900..2200", ERROR])
            art.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_defaults_explicit_integer_and_override_keep_effective_json(self):
        theme = {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                 "rule": "#8C918C", "holiday": "#8A3B12"}
        omitted = {k: v for k, v in self.raw.items() if k != "start_month"}
        cases = [(omitted, None, 1), *[({**self.raw, "start_month": n}, None, n) for n in (1, 7, 12)],
                 *[({**self.raw, "start_month": invalid}, 7, 7) for invalid in (True, 1.0, 7.0, None, [])]]
        by_month = {}
        for raw, override, month in cases:
            with self.subTest(raw=raw.get("start_month"), override=override):
                before = self.save(raw)
                data, _, _, _ = setfile.load_set(self.path, start_month=override)
                want = {**raw, "start_month": month, "theme": theme}
                self.assertIs(type(data["start_month"]), int)
                self.assertEqual(json.dumps(data, sort_keys=True), json.dumps(want, sort_keys=True))
                # Same effective data and a fixed marker face hash gives the
                # same digest expression; no actual build/print file is made.
                marker = {"cover.png": hashlib.sha256(b"opaque QA marker").hexdigest()}
                digest = hashlib.sha256(json.dumps([marker, data], sort_keys=True).encode()).hexdigest()
                self.assertEqual(digest, by_month.setdefault(month, digest))
                self.assertEqual(self.path.read_bytes(), before)
        before = self.save({**self.raw, "start_month": 7})
        with self.assertRaisesRegex(Problem, ERROR):
            setfile.load_set(self.path, start_month=0)
        self.assertEqual(self.path.read_bytes(), before)

    def test_actual_parser_load_rejects_before_any_action(self):
        actions = [(setfile, "_art"), (setfile, "load_template"), (build, "check"),
                   (build, "check_layout"), (build, "build"), (package, "package"),
                   (review, "record"), (pcal, "write_blank_review")]
        for month in (True, 1.0, 7.0, 0):
            before = self.save({**self.raw, "start_month": month})
            for command, opts in (("check", []), ("check", ["--date-span"]), ("build", []),
                                  ("review", []), ("verdict", [str(self.sheet)]),
                                  ("package", []), ("package", ["--draft"])):
                for machine in (False, True):
                    if not machine and opts == ["--date-span"]:
                        continue
                    argv = [command, str(self.path), *opts] + (["--json"] if machine else [])
                    out, err = io.StringIO(), io.StringIO()
                    with self.subTest(month=repr(month), argv=argv), contextlib.ExitStack() as stack:
                        blocked = [stack.enter_context(mock.patch.object(module, method,
                                             side_effect=AssertionError("must stop before action")))
                                   for module, method in actions]
                        stack.enter_context(contextlib.redirect_stdout(out))
                        stack.enter_context(contextlib.redirect_stderr(err))
                        self.assertEqual(pcal.main(argv), 1)
                        for spy in blocked:
                            spy.assert_not_called()
                    if machine:
                        self.assertTrue(out.getvalue().isascii())
                        self.assertEqual(out.getvalue().count("\n"), 1)
                        result = json.loads(out.getvalue())
                        self.assertEqual((result["status"], result["ok"], result["errors"], err.getvalue()),
                                         ("error", False, [ERROR], ""))
                        self.assertIsNone(result["project"])
                        self.assertIs(result["review_checked"], False)
                        for key in ("artifact", "review_sheet", "verdict", "package", "date_span", "spec"):
                            if key in result:
                                self.assertIsNone(result[key])
                    else:
                        self.assertEqual((out.getvalue(), err.getvalue()), ("", f"ERROR: {ERROR}\n"))
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(self.sheet.read_bytes(), b"synthetic prior sheet")
            self.assertEqual(self.prior.read_bytes(), b"synthetic prior record")
            self.assertEqual(set(self.root.iterdir()), {self.path, self.sheet, self.prior})

    def test_package_only_allows_exact_static_month_label(self):
        self.assertEqual(pcal._safe_package_errors([ERROR, ERROR + " PRIVATE_QA",
                         "start_month: 1..12", "start_month: 7.0"], None),
                         [ERROR] + ["package: local check or gate failed"] * 3)
