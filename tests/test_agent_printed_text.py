"""Validate authored printed-text types without altering accepted content."""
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
from printcal import ROOT, Problem, art, build, dates, package, render, review, setfile


class AgentPrintedText(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.record = self.path.with_suffix(".review.json")
        self.record.write_bytes(b"synthetic previous verdict record")
        self.sheet = self.root / "sheet.json"
        self.sheet.write_bytes(b"synthetic completed review sheet")
        self.data = json.loads((ROOT / "sets/dreamship-desk-2027.json").read_text())
        self.data.update(id="qa-printed-text", title="SYNTHETIC QA", written_by="qa-fixture", holidays=[])
        self.data["cover"].update(title="Hills", subtitle="2027")
        self.data["back"] = {"note": "QA only"}

    def save(self, data):
        self.path.write_text(json.dumps(data, ensure_ascii=True))
        return self.path.read_bytes()

    def problem(self, data, errors):
        before = self.save(data)
        with self.assertRaises(Problem) as cm:
            setfile.load_set(self.path)
        self.assertEqual(cm.exception.items, errors)
        self.assertEqual(self.path.read_bytes(), before)

    def test_printed_text_types_preserve_old_required_and_prior_checks(self):
        for value in (True, 7, 1.5, ["A"], {"A": 1}):
            d = copy.deepcopy(self.data)
            d["cover"]["title"] = value
            self.problem(d, ["cover.title: text"])
        for value in (None, False, 0, "", [], {}):
            d = copy.deepcopy(self.data)
            d["cover"]["title"] = value
            self.problem(d, ["cover.title: required"])
        d = copy.deepcopy(self.data)
        del d["cover"]["title"]
        self.problem(d, ["cover.title: required"])
        for value in (None, False, 0, [], "A"):
            d = copy.deepcopy(self.data)
            d["back"] = value
            self.problem(d, ["back: must be an object"])
        d = copy.deepcopy(self.data)
        d["cover"]["subtitle"] = None
        d["back"]["title"] = False
        d["back"]["note"] = {}
        d["months"][0]["caption"] = 1.5
        d["months"][11]["caption"] = ["A"]
        self.problem(d, ["cover.subtitle: text", "back.title: text", "back.note: text",
                         "months[0].caption: text", "months[11].caption: text"])
        d["events"] = [{"label": "Good", "date": "2027-02-29"}]
        self.problem(d, ["events: '2027-02-29' is not a date (MM-DD or YYYY-MM-DD)"])
        d["events"] = [{"label": 7, "date": "2027-03-20"}]
        self.problem(d, ["events[0].label: non-empty text"])
        d["id"] = False
        self.problem(d, ["id: lowercase letters, digits and '-' only"])

    def test_valid_text_defaults_whitespace_unicode_and_effective_hash(self):
        d = copy.deepcopy(self.data)
        d["cover"].update(title="   ", subtitle="")
        del d["back"]
        d["months"][11]["caption"] = "  Café Tết  "
        marker = {"cover.png": hashlib.sha256(b"opaque test face").hexdigest()}
        before = self.save(d)
        data, _, _, _ = setfile.load_set(self.path, 2027, 7)
        want = {**d, "year": 2027, "start_month": 7, "back": {},
                "theme": {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                          "rule": "#8C918C", "holiday": "#8A3B12"}}
        self.assertEqual(data, want)
        self.assertEqual(hashlib.sha256(json.dumps([marker, data], sort_keys=True).encode()).hexdigest(),
                         hashlib.sha256(json.dumps([marker, want], sort_keys=True).encode()).hexdigest())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(data["cover"]["title"], "   ")
        # No new year/text normalization: optional "" and omission remain
        # distinct in authored effective data; neither invents printed text.
        d["cover"].update(title="Café Tết", subtitle="2027-2028")
        d["back"] = {"title": "", "note": ""}
        d["months"][0]["caption"] = ""
        before = self.save(d)
        actual, _, _, _ = setfile.load_set(self.path, 2027, 7)
        build.check(actual)
        self.assertEqual(build.year_gaps(actual), [])
        self.assertEqual(actual["back"], {"title": "", "note": ""})
        self.assertEqual(actual["months"][0]["caption"], "")
        self.assertEqual(actual["months"][11]["caption"], "  Café Tết  ")
        self.assertEqual(self.path.read_bytes(), before)

    def test_real_parser_rejects_before_glyph_layout_or_terminal_write(self):
        actions = [(render, "missing_glyphs"), (build, "check"), (build, "check_layout"),
                   (art, "picture"), (build, "build"), (package, "package"),
                   (review, "record"), (pcal, "write_blank_review")]
        for field, bad_value, error in (("subtitle", None, "cover.subtitle: text"),
                                        ("title", ["A"], "cover.title: text"),
                                        ("back", [], "back: must be an object"),
                                        ("caption", {}, "months[11].caption: text")):
            d = copy.deepcopy(self.data)
            if field == "back":
                d["back"] = bad_value
            elif field == "caption":
                d["months"][11]["caption"] = bad_value
            else:
                d["cover"][field] = bad_value
            before = self.save(d)
            for cmd, opts in (("check", []), ("check", ["--date-span"]), ("build", []),
                              ("review", []), ("verdict", [str(self.sheet)]),
                              ("package", []), ("package", ["--draft"])):
                for machine in (False, True):
                    if not machine and opts == ["--date-span"]:
                        continue
                    argv = [cmd, str(self.path), *opts] + (["--json"] if machine else [])
                    out, err = io.StringIO(), io.StringIO()
                    with self.subTest(field=field, argv=argv), contextlib.ExitStack() as stack:
                        spies = [stack.enter_context(mock.patch.object(owner, method,
                                 side_effect=AssertionError("must stop before action")))
                                 for owner, method in actions]
                        stack.enter_context(contextlib.redirect_stdout(out))
                        stack.enter_context(contextlib.redirect_stderr(err))
                        self.assertEqual(pcal.main(argv), 1)
                        for spy in spies:
                            spy.assert_not_called()
                    if machine:
                        r = json.loads(out.getvalue())
                        self.assertEqual((r["status"], r["ok"], r["errors"], err.getvalue()),
                                         ("error", False, [error], ""))
                        self.assertIsNone(r["project"])
                        self.assertIs(r["review_checked"], False)
                        for key in ("artifact", "package", "review_sheet", "verdict", "date_span"):
                            if key in r:
                                self.assertIsNone(r[key])
                    else:
                        self.assertEqual((out.getvalue(), err.getvalue()), ("", "ERROR: " + error + "\n"))
            self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.record.read_bytes(), b"synthetic previous verdict record")
        self.assertEqual(self.sheet.read_bytes(), b"synthetic completed review sheet")
        self.assertEqual(set(self.root.iterdir()), {self.path, self.record, self.sheet})

    def test_package_safe_labels_exact_finite_set_only(self):
        safe = ["back: must be an object", "cover.title: text", "cover.subtitle: text",
                "back.title: text", "back.note: text", *(f"months[{i}].caption: text" for i in range(12))]
        unsafe = ["cover.title: required", "cover.title: text SECRET_QA", "back.note: SECRET_QA",
                  "months[12].caption: text", "months[00].caption: text", "months[-1].caption: text",
                  "months[١].caption: text", "months[0].caption: text\n", "back: must be an object SECRET_QA"]
        self.assertEqual(pcal._safe_package_errors(safe + unsafe, None),
                         safe + ["package: local check or gate failed"] * len(unsafe))
