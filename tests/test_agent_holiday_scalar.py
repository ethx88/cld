"""Keep the explicit holiday choice and legacy iterable data intact."""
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
from printcal import ROOT, Problem, art, build, dates, package, review, setfile

FINDING = "holidays: use a list of local holiday IDs, or [] for no holidays"
GENERIC = "package: local check or gate failed"
SCALARS = (None, False, True, 0, 7, -1, 7.0, 0.5)
THEME = {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50", "rule": "#8C918C", "holiday": "#8A3B12"}

class AgentHolidayScalar(unittest.TestCase):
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
        self.raw.update(id="qa-holiday-scalar", events=[{"date": "07-15", "label": "QA event"}])

    def save(self, raw):
        self.path.write_text(json.dumps(raw, ensure_ascii=True))
        return self.path.read_bytes()

    def problem(self, raw, expected):
        before = self.save(raw)
        with self.assertRaises(Problem) as cm:
            setfile.load_set(self.path)
        self.assertEqual(cm.exception.items, expected)
        self.assertEqual(self.path.read_bytes(), before)

    def test_scalars_stop_before_holiday_iter_and_later_date(self):
        for value in SCALARS:
            raw = {**self.raw, "holidays": value, "events": [{"date": "2027-02-29", "label": "QA"}]}
            with self.subTest(value=value), mock.patch.object(dates, "load_holidays", side_effect=AssertionError("no scalar iteration")) as holidays, \
                    mock.patch.object(dates, "event_map", side_effect=AssertionError("no event map")) as events, \
                    mock.patch.object(setfile, "load_template", wraps=setfile.load_template) as template:
                self.problem(raw, [FINDING])
                template.assert_called_once()
                holidays.assert_not_called()
                events.assert_not_called()

    def test_earlier_errors_and_iterable_errors_unchanged(self):
        controls = (
            ({**self.raw, "holidays": None, "id": False}, "id: lowercase letters, digits and '-' only"),
            ({**self.raw, "holidays": False, "start_month": True}, "start_month: integer 1..12"),
            ({**self.raw, "holidays": None, "size": []}, "size: use an exact text key from the local catalog"),
            ({**self.raw, "holidays": 7, "provider": "qa-missing"}, "provider: 'qa-missing' does not offer 10x5; see data/printers/dreamship/desk-calendar.json"),
            ({**self.raw, "holidays": None, "events": None}, "events: must be an array"),
        )
        for raw, label in controls:
            with self.subTest(label=label), mock.patch.object(dates, "load_holidays", side_effect=AssertionError("prior finding")) as holidays:
                self.problem(raw, [label])
                holidays.assert_not_called()
        for value, name in ((["qa-missing"], "qa-missing"), (["us", "qa-missing"], "qa-missing"), ("us", "u"),
                            ({"qa-missing": 1}, "qa-missing"), ([None], "None"), ([{}], "{}"), ([[]], "[]")):
            self.problem({**self.raw, "holidays": value}, [f"holidays: no list named '{name}' in data/holidays/"])
        self.problem({**self.raw, "holidays": [], "events": [{"date": "2027-02-29", "label": "QA"}]},
                     ["events: '2027-02-29' is not a date (MM-DD or YYYY-MM-DD)"])

    def test_omission_empty_and_legacy_raw_digest_and_labels(self):
        omitted = copy.deepcopy(self.raw)
        omitted.pop("holidays")
        marker = {"cover.png": hashlib.sha256(b"opaque synthetic face").hexdigest()}
        hashes = []
        for raw, count in ((omitted, 1), ({**self.raw, "holidays": ["us"]}, 1),
                           ({**self.raw, "holidays": []}, 0), ({**self.raw, "holidays": ""}, 0),
                           ({**self.raw, "holidays": {}}, 0), ({**self.raw, "holidays": {"us": None}}, 1),
                           ({**self.raw, "holidays": {"us": {"qa": "ignored"}}}, 1),
                           ({**self.raw, "holidays": ["us", "us"]}, 2)):
            before = self.save(raw)
            data, _, spec, _ = setfile.load_set(self.path)
            expected = {**raw, "holidays": raw.get("holidays", ["us"]), "theme": THEME}
            self.assertEqual(json.dumps(data, sort_keys=True), json.dumps(expected, sort_keys=True))
            self.assertIs(type(data["holidays"]), type(expected["holidays"]))
            got = hashlib.sha256(json.dumps([marker, data], sort_keys=True).encode()).hexdigest()
            self.assertEqual(got, hashlib.sha256(json.dumps([marker, expected], sort_keys=True).encode()).hexdigest())
            hashes.append(got)
            months, rules, labels = build.plan(data)
            self.assertEqual(months, [(2027, m) for m in range(1, 13)])
            self.assertEqual(len(rules), 21 * count)
            self.assertEqual(labels.get((2027, 1, 1), []), ["New Year's Day"] * count)
            self.assertEqual(labels.get((2027, 7, 4), []), ["Independence Day"] * count)
            self.assertEqual(labels.get((2027, 7, 5), []), ["Independence Day (observed)"] * count)
            self.assertEqual(labels[(2027, 7, 15)], ["QA event"])
            self.assertEqual((spec["canvas_px"], len(spec["pages"])), ([3075, 1575], 14))
            self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(hashes[0], hashes[1])
        self.assertEqual(len(set(hashes)), 7)

    def test_real_parser_write_boundaries_and_static_package_label(self):
        actions = ((dates, "load_holidays"), (dates, "event_map"), (art, "picture"), (build, "check"),
                   (build, "check_layout"), (build, "build"), (package, "package"), (review, "record"),
                   (pcal, "write_blank_review"))
        for value in (None, False, 7.0):
            before = self.save({**self.raw, "holidays": value})
            for cmd, opts in (("check", []), ("check", ["--date-span"]), ("build", []), ("review", []),
                              ("verdict", [str(self.sheet)]), ("package", []), ("package", ["--draft"])):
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
                        r = json.loads(text)
                        self.assertEqual((r["status"], r["ok"], r["errors"], err.getvalue()), ("error", False, [FINDING], ""))
                        self.assertIsNone(r["project"])
                        self.assertIs(r["review_checked"], False)
                        for key in ("artifact", "review_sheet", "verdict", "package", "date_span"):
                            if key in r:
                                self.assertIsNone(r[key])
                        if cmd == "check":
                            self.assertEqual(r["next_action"], "fix_errors")
                    else:
                        self.assertEqual((out.getvalue(), err.getvalue()), ("", "ERROR: " + FINDING + "\n"))
            self.assertEqual(self.path.read_bytes(), before)
        unsafe = [FINDING + " SECRET_QA", FINDING + "\n", "holidays: no list named 'SECRET_QA' in data/holidays/", None]
        self.assertEqual(pcal._safe_package_errors([FINDING, *unsafe], None), [FINDING, *([GENERIC] * len(unsafe))])
        self.assertEqual(self.record.read_bytes(), b"synthetic prior verdict")
        self.assertEqual(self.sheet.read_bytes(), b"synthetic completed sheet")
        self.assertEqual(set(self.root.iterdir()), {self.path, self.record, self.sheet})
