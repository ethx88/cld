"""Event label validation keeps date precedence and authored text unchanged."""
import contextlib
import datetime as dt
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pcal
from printcal import ROOT, Problem, art, build, dates, package, render, review, setfile

DATE = "2027-03-20"
LABEL = "events[0].label: non-empty text"
COMBINED = "events[0]: needs date (MM-DD or YYYY-MM-DD) and label"


class AgentEventLabels(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.raw = json.loads((ROOT / "sets/dreamship-desk-2027.json").read_text())
        self.raw.update(id="qa-event-label", holidays=[])
        self.sheet = self.root / "completed.json"
        self.sheet.write_bytes(b"synthetic prior sheet")
        self.record = self.path.with_suffix(".review.json")
        self.record.write_bytes(b"synthetic prior record")

    def save(self, events):
        self.path.write_text(json.dumps({**self.raw, "events": events}))
        return self.path.read_bytes()

    def problem(self, events, expected):
        before = self.save(events)
        with self.assertRaises(Problem) as result:
            setfile.load_set(self.path)
        self.assertEqual(result.exception.items, expected)
        self.assertEqual(self.path.read_bytes(), before)

    def test_nontext_and_blank_labels_static_after_existing_date_errors(self):
        for label in (True, 7, 1.5, -3, ["A"], [7], {"A": 1}, "   ", "\t\n", "\u00a0"):
            with self.subTest(label=repr(label)):
                self.problem([{"date": DATE, "label": label}], [LABEL])
        self.problem([{"date": DATE, "label": "Good"}, {"date": DATE, "label": 7},
                      {"date": DATE, "label": ["A"]}],
                     ["events[1].label: non-empty text", "events[2].label: non-empty text"])
        # Existing falsy/missing/malformed date paths stay on their exact old finding.
        for label in (False, 0, 0.0, None, [], {}, ""):
            self.problem([{"date": DATE, "label": label}], [COMBINED])
        self.problem([{"date": DATE}], [COMBINED])
        self.problem([{"label": True}], [COMBINED])
        self.problem([{"date": "bad", "label": True}], [COMBINED])
        for invalid in ("2027-02-29", "2027-02-30", "02-30"):
            old_date_error = f"events: '{invalid}' is not a date (MM-DD or YYYY-MM-DD)"
            self.problem([{"date": invalid, "label": True}], [old_date_error])
            self.problem([{"date": DATE, "label": True}, {"date": invalid, "label": "Text"}], [old_date_error])

    def test_valid_authored_labels_order_duplicates_leap_and_span(self):
        events = [{"date": date, "label": label} for date, label in [
            ("2027-06-30", "Before"), ("2027-07-15", "Alpha"), ("07-15", "  Beta  "),
            ("2027-07-15", "Alpha"), ("07-15", "Café Tết"), ("02-29", "Leap"),
            ("2028-02-29", "Absolute leap"), ("2028-07-01", "After")]]
        before = self.save(events)
        data, _, _, _ = setfile.load_set(self.path, 2027, 7)
        self.assertEqual(json.dumps(data["events"], ensure_ascii=True),
                         json.dumps(events, ensure_ascii=True))
        mapped = dates.event_map(data["events"], [2027, 2028])
        self.assertEqual(mapped[dt.date(2027, 7, 15)], ["Alpha", "  Beta  ", "Café Tết"])
        self.assertEqual(mapped[dt.date(2028, 2, 29)], ["Leap", "Absolute leap"])
        self.assertEqual(mapped[dt.date(2028, 7, 15)], ["  Beta  ", "Café Tết"])
        self.assertEqual(dates.date_span(data), {"first_month": "2027-07", "last_month": "2028-06",
            "outside_one_off_events": [{"index": 0, "date": "2027-06-30"},
                                       {"index": 7, "date": "2028-07-01"}]})
        marker = {"cover.png": hashlib.sha256(b"opaque marker").hexdigest()}
        want = {**self.raw, "events": events, "year": 2027, "start_month": 7,
                "theme": {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                          "rule": "#8C918C", "holiday": "#8A3B12"}}
        self.assertEqual(hashlib.sha256(json.dumps([marker, data], sort_keys=True).encode()).hexdigest(),
                         hashlib.sha256(json.dumps([marker, want], sort_keys=True).encode()).hexdigest())
        self.assertEqual(self.path.read_bytes(), before)
        for empty in ([], {}, ""):
            before = self.save(empty)
            actual, _, _, _ = setfile.load_set(self.path)
            self.assertIs(type(actual["events"]), type(empty))
            self.assertEqual(actual["events"], empty)
            self.assertEqual(self.path.read_bytes(), before)

    def test_actual_tiny_annotation_keeps_valid_outer_spaces(self):
        theme = {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                 "rule": "#8C918C", "holiday": "#8A3B12"}
        spec = {"canvas_px": [160, 100], "view_box": [160, 100],
                "geometries": {"qa": {"safe": [0, 0, 160, 100], "keepout": []}}}
        pixels = []
        for label in ("Spring", "  Spring  "):
            before = self.save([{"date": DATE, "label": label}])
            data, _, _, _ = setfile.load_set(self.path)
            build.check(data)
            labels = dates.event_map(data["events"], [2027, 2028])[dt.date(2027, 3, 20)]
            self.assertEqual(labels, [label])
            p = render.Page(spec, "qa", theme)
            render._labels(p, labels, 6, 6, 142, 85)
            self.assertIsNotNone(p.content.getchannel("A").getbbox())
            pixels.append(p.content.tobytes())
            self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(pixels[0], pixels[1])
        self.problem([{"date": DATE, "label": "   "}], [LABEL])

    def test_real_parser_stops_before_glyph_layout_write_and_safe_labels(self):
        actions = [(render, "missing_glyphs"), (build, "check"), (build, "check_layout"),
                   (render, "_labels"), (art, "picture"), (build, "build"), (package, "package"),
                   (review, "record"), (pcal, "write_blank_review")]
        for label in (7, {"A": 1}, "   "):
            before = self.save([{"date": DATE, "label": label}])
            for cmd, opts in (("check", []), ("check", ["--date-span"]), ("build", []),
                              ("review", []), ("verdict", [str(self.sheet)]),
                              ("package", []), ("package", ["--draft"])):
                for machine in (False, True):
                    if not machine and opts == ["--date-span"]:
                        continue
                    argv = [cmd, str(self.path), *opts] + (["--json"] if machine else [])
                    out, err = io.StringIO(), io.StringIO()
                    with self.subTest(label=repr(label), argv=argv), contextlib.ExitStack() as stack:
                        spies = [stack.enter_context(mock.patch.object(owner, method,
                                   side_effect=AssertionError("label must stop before action")))
                                 for owner, method in actions]
                        stack.enter_context(contextlib.redirect_stdout(out))
                        stack.enter_context(contextlib.redirect_stderr(err))
                        self.assertEqual(pcal.main(argv), 1)
                        for spy in spies:
                            spy.assert_not_called()
                    if machine:
                        p = json.loads(out.getvalue())
                        self.assertEqual((p["status"], p["ok"], p["errors"], err.getvalue()),
                                         ("error", False, [LABEL], ""))
                        self.assertIsNone(p["project"])
                        self.assertIs(p["review_checked"], False)
                        for key in ("artifact", "package", "review_sheet", "verdict", "date_span"):
                            if key in p:
                                self.assertIsNone(p[key])
                    else:
                        self.assertEqual((out.getvalue(), err.getvalue()), ("", "ERROR: " + LABEL + "\n"))
            self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.sheet.read_bytes(), b"synthetic prior sheet")
        self.assertEqual(self.record.read_bytes(), b"synthetic prior record")
        self.assertEqual(set(self.root.iterdir()), {self.path, self.sheet, self.record})
        safe = ["events[0].label: non-empty text", "events[123].label: non-empty text"]
        private = [safe[0] + " PRIVATE_QA", "events[-1].label: non-empty text",
                   "events[١].label: non-empty text", "events[0].label: SECRET_QA"]
        self.assertEqual(pcal._safe_package_errors(safe + private, None),
                         safe + ["package: local check or gate failed"] * len(private))
