"""Size keys are exact local text, with no inference or write on bad types."""
import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pcal
from printcal import ROOT, Problem, art, build, package, review, setfile
from printcal import dates

FINDING = "size: use an exact text key from the local catalog"
GENERIC = "package: local check or gate failed"
THEME = {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50", "rule": "#8C918C", "holiday": "#8A3B12"}

class AgentSizeKey(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.record = self.path.with_suffix(".review.json")
        self.sheet = self.root / "sheet.json"
        self.record.write_bytes(b"synthetic prior verdict")
        self.sheet.write_bytes(b"synthetic completed sheet")
        self.raw = json.loads((ROOT / "sets/dreamship-desk-2027.json").read_text())
        self.raw.update(id="qa-size-key", holidays=[])

    def save(self, raw):
        self.path.write_text(json.dumps(raw, ensure_ascii=True))
        return self.path.read_bytes()

    def problem(self, raw, expected):
        before = self.save(raw)
        with self.assertRaises(Problem) as cm:
            setfile.load_set(self.path)
        self.assertEqual(cm.exception.items, expected)
        self.assertEqual(self.path.read_bytes(), before)

    def test_nonstring_before_spec_provider_layout(self):
        for raw in (self.raw, json.loads((ROOT / "sets/sample-2027.json").read_text())):
            for value in ([], [10, 5], {}, {"width": 10, "height": 5}, None, False, True, 0, 10, 10.0, 10.5):
                data = {**raw, "size": value, "provider": "qa-missing", "holidays": []}
                with self.subTest(value=value, template=raw["template"]), \
                     mock.patch.object(setfile, "_check_size", side_effect=AssertionError("must stop before size spec")) as size, \
                     mock.patch.object(setfile, "_check_standard", side_effect=AssertionError("must stop before standard")) as standard, \
                     mock.patch.object(setfile, "check_provider", side_effect=AssertionError("must stop before provider")) as provider:
                    self.problem(data, [FINDING])
                    size.assert_not_called()
                    standard.assert_not_called()
                    provider.assert_not_called()

    def test_unknown_strings_missing_and_prior_config_precedence(self):
        for value in ("10x6", "", " 10x5", "10x5 ", "10X5", "[10,5]"):
            self.problem({**self.raw, "size": value}, [f"size: template desk-calendar has ['10x5'], not '{value}'"])
        missing = dict(self.raw)
        missing.pop("size")
        self.problem(missing, ["missing key 'size'"])
        self.problem({**self.raw, "size": [], "start_month": True}, ["start_month: integer 1..12"])
        self.problem({**self.raw, "size": {}, "printer": "qa-missing"}, ["printer: no data/printers/qa-missing/printer.json"])
        self.problem({**self.raw, "size": [], "template": "qa-missing"}, ["template: no data/printers/dreamship/qa-missing.json"])
        cfg = self.root / "data/printers/dreamship"
        cfg.mkdir(parents=True)
        (cfg / "printer.json").write_bytes((ROOT / "data/printers/dreamship/printer.json").read_bytes())
        tpl = json.loads((ROOT / "data/printers/dreamship/desk-calendar.json").read_text())
        for key, value, finding in (
                ("sizes", [], "'sizes' must be a non-empty object"),
                ("providers", [], "'providers' must be an object"),
                ("assumptions", False, "'assumptions' must be a list of texts")):
            (cfg / "desk-calendar.json").write_text(json.dumps({**tpl, key: value}))
            with self.subTest(key=key), mock.patch.object(setfile, "ROOT", self.root):
                self.problem({**self.raw, "size": []}, ["data/printers/dreamship/desk-calendar.json: " + finding])

    def test_valid_exact_keys_provider_and_effective_digest(self):
        marker = {"cover.png": hashlib.sha256(b"opaque face marker").hexdigest()}
        for printer, template, key, canvas, count in (
                ("dreamship", "desk-calendar", "10x5", [3075, 1575], 14),
                ("dreamship", "wall-calendar-11x17", "11x17", [3375, 5175], 14),
                ("dreamship", "wall-calendar", "11x8.5", [3375, 2625], 26),
                ("dreamship", "wall-calendar", "12x12", [3675, 3675], 26),
                ("dreamship", "wall-calendar", "14x11.5", [4275, 3525], 26),
                ("printify", "1368", "11x8.5", [3375, 2625], 26)):
            raw = copy.deepcopy(self.raw)
            raw.update(printer=printer, template=template, size=key)
            if printer == "printify":
                raw["provider"] = "99"
            before = self.save(raw)
            effective, selected, spec, _ = setfile.load_set(self.path)
            expected = {**raw, "theme": THEME}
            self.assertEqual(json.dumps(effective, sort_keys=True), json.dumps(expected, sort_keys=True))
            self.assertEqual(hashlib.sha256(json.dumps([marker, effective], sort_keys=True).encode()).hexdigest(),
                             hashlib.sha256(json.dumps([marker, expected], sort_keys=True).encode()).hexdigest())
            self.assertEqual((selected["printer"]["id"], spec["canvas_px"], len(spec["pages"]), spec["dpi"]),
                             (printer, canvas, count, 300))
            self.assertIn("cover.art: placeholder art", build.readiness(effective))
            self.assertEqual(dates.date_span(effective), dates.date_span(expected))
            self.assertEqual(self.path.read_bytes(), before)
        raw.pop("printer")
        raw["template"] = 1368
        raw["provider"] = 99
        before = self.save(raw)
        effective = setfile.load_set(self.path)[0]
        self.assertEqual(json.dumps(effective, sort_keys=True), json.dumps({**raw, "theme": THEME}, sort_keys=True))
        self.assertEqual(self.path.read_bytes(), before)

    def test_real_parser_write_boundaries_and_exact_safe_label(self):
        actions = ((art, "picture"), (build, "check"), (build, "check_layout"), (build, "build"),
                   (package, "package"), (review, "record"), (pcal, "write_blank_review"))
        for value in ([], {"private": "SECRET_QA"}, None, True, 10):
            before = self.save({**self.raw, "size": value})
            for cmd, opts in (("check", []), ("check", ["--date-span"]), ("build", []),
                              ("review", []), ("verdict", [str(self.sheet)]), ("package", []),
                              ("package", ["--draft"])):
                for machine in (False, True):
                    if not machine and opts == ["--date-span"]:
                        continue
                    argv = [cmd, str(self.path), *opts] + (["--json"] if machine else [])
                    out, err = io.StringIO(), io.StringIO()
                    with self.subTest(argv=argv, value=value), contextlib.ExitStack() as stack:
                        spies = [stack.enter_context(mock.patch.object(owner, name, side_effect=AssertionError("no action"))) for owner, name in actions]
                        stack.enter_context(contextlib.redirect_stdout(out))
                        stack.enter_context(contextlib.redirect_stderr(err))
                        self.assertEqual(pcal.main(argv), 1)
                        for spy in spies:
                            spy.assert_not_called()
                    if machine:
                        text = out.getvalue()
                        self.assertTrue(text.isascii() and text.count("\n") == 1)
                        report = json.loads(text)
                        self.assertEqual((report["status"], report["ok"], report["errors"], err.getvalue()),
                                         ("error", False, [FINDING], ""))
                        self.assertIsNone(report["project"])
                        self.assertIs(report["review_checked"], False)
                        for key in ("artifact", "review_sheet", "verdict", "package", "date_span"):
                            if key in report:
                                self.assertIsNone(report[key])
                        self.assertNotIn("SECRET_QA", text)
                    else:
                        self.assertEqual((out.getvalue(), err.getvalue()), ("", "ERROR: " + FINDING + "\n"))
            self.assertEqual(self.path.read_bytes(), before)
        unsafe = [FINDING + " SECRET_QA", FINDING + "\n", "size: template desk-calendar has ['10x5'], not 'SECRET_QA'", {"size": "SECRET_QA"}]
        self.assertEqual(pcal._safe_package_errors([FINDING, *unsafe], None), [FINDING, *([GENERIC] * len(unsafe))])
        self.assertEqual(self.record.read_bytes(), b"synthetic prior verdict")
        self.assertEqual(self.sheet.read_bytes(), b"synthetic completed sheet")
        self.assertEqual(set(self.root.iterdir()), {self.path, self.record, self.sheet})
