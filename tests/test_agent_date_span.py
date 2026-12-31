"""Explicit opt-in date coverage; technical check and sale gates remain unchanged."""
import contextlib
import copy
import datetime as dt
import io
import json
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

import pcal
from printcal import ROOT, Problem, dates, setfile

SET = ROOT / "sets" / "dreamship-desk-2027.json"
FIELDS = {"schema_version", "command", "status", "ok", "project", "spec",
          "warnings", "readiness_gaps", "errors", "review_checked", "package_status",
          "next_action"}


class AgentDateSpan(unittest.TestCase):
    def test_boundaries_one_off_indices_duplicates_and_distinct_recurring_labels(self):
        events = [{"date": date, "label": label} for date, label in [
            ("2027-06-30", "Before"), ("2027-07-01", "First"),
            ("2028-02-29", "Absolute leap"), ("2028-06-30", "Last"),
            ("2028-07-01", "After"), ("02-29", "Recurring leap"),
            ("07-02", "Recurring July"), ("2026-07-01", "Earlier"),
            ("2027-06-30", "Duplicate date")]]
        data = {"year": 2027, "start_month": 7, "events": events}
        saved = copy.deepcopy(data)
        self.assertEqual(dates.date_span(data), {
            "first_month": "2027-07", "last_month": "2028-06",
            "outside_one_off_events": [
                {"index": 0, "date": "2027-06-30"}, {"index": 4, "date": "2028-07-01"},
                {"index": 7, "date": "2026-07-01"}, {"index": 8, "date": "2027-06-30"}]})
        self.assertEqual(data, saved)
        self.assertEqual(dates.event_map(events, [2027, 2028])[
            dt.date(2028, 2, 29)], ["Absolute leap", "Recurring leap"])
        self.assertEqual(dates.date_span({**data, "year": 2028}), {
            "first_month": "2028-07", "last_month": "2029-06",
            "outside_one_off_events": [{"index": i, "date": events[i]["date"]}
                                       for i in (0, 1, 2, 3, 7, 8)]})

    def test_empty_legacy_values_and_effective_defaults_are_untouched(self):
        raw = json.loads(SET.read_text())
        for event_value in ([], {}, "", [{"date": "02-29", "label": "Repeat leap"}]):
            with self.subTest(events=event_value):
                value = {k: v for k, v in raw.items() if k not in ("year", "start_month")}
                value["events"] = event_value
                data = setfile.effective_set(value)
                before = copy.deepcopy(data)
                self.assertEqual(dates.date_span(data), {
                    "first_month": "2027-01", "last_month": "2027-12",
                    "outside_one_off_events": []})
                self.assertEqual(data, before)
                self.assertIs(type(data["events"]), type(event_value))

    def test_real_cli_schema2_is_opt_in_and_keeps_schema1_readiness(self):
        before = SET.read_bytes()
        args = [sys.executable, "-B", str(ROOT / "pcal.py"), "check", str(SET),
                "--start-month", "7", "--json"]
        old = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=120)
        new = subprocess.run(args + ["--date-span"], cwd=ROOT, capture_output=True, timeout=120)
        self.assertEqual((old.returncode, new.returncode), (0, 0))
        self.assertEqual((old.stderr, new.stderr), (b"", b""))
        self.assertTrue(new.stdout.isascii())
        self.assertEqual(new.stdout.count(b"\n"), 1)
        v1 = json.loads(old.stdout)
        self.assertEqual(set(v1), FIELDS)
        self.assertEqual(v1["schema_version"], 1)
        self.assertEqual(json.loads(new.stdout), {**v1, "schema_version": 2,
            "date_span": {"first_month": "2027-07", "last_month": "2028-06",
                          "outside_one_off_events": [{"index": 0, "date": "2027-03-20"}]}})
        self.assertEqual(v1["next_action"], "resolve_readiness")
        self.assertIs(v1["review_checked"], False)
        self.assertEqual(v1["package_status"], "not_checked")
        self.assertEqual(SET.read_bytes(), before)

    def test_informational_only_no_gaps_and_schema1_does_not_invoke_helper(self):
        args = SimpleNamespace(file=SET, year=None, start_month=None)
        data = {"id": "fixture", "year": 2027, "start_month": 7, "template": "fixture",
                "size": "fixture", "events": [{"date": "2027-03-20", "label": "Outside"}]}
        template = {"printer": {"id": "fixture"}}
        spec = {"format": "png", "pages": [{}], "canvas_px": [100, 100], "dpi": 300}
        with mock.patch.object(pcal.setfile, "load_set", return_value=(data, template, spec, ROOT)), \
             mock.patch.object(pcal.build, "check") as check, \
             mock.patch.object(pcal.build, "check_layout", return_value=[]) as layout, \
             mock.patch.object(pcal.build, "readiness", return_value=[]) as readiness, \
             mock.patch.object(dates, "date_span", wraps=dates.date_span) as span, \
             mock.patch.object(pcal.build, "build", side_effect=AssertionError("no build")):
            output = []
            for opt_in in (False, True):
                if opt_in:
                    args.date_span = True
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    self.assertEqual(pcal.check_json(args), 0)
                self.assertEqual(err.getvalue(), "")
                self.assertEqual(span.call_count, int(opt_in))
                output.append(json.loads(out.getvalue()))
            v1, v2 = output
            self.assertEqual(v2, {**v1, "schema_version": 2, "date_span": {
                "first_month": "2027-07", "last_month": "2028-06",
                "outside_one_off_events": [{"index": 0, "date": "2027-03-20"}]}})
            self.assertEqual((v1["warnings"], v1["readiness_gaps"], v1["next_action"]),
                             ([], [], "build_and_review"))
            self.assertEqual((check.call_count, layout.call_count, readiness.call_count), (2, 2, 2))

    def test_failure_is_null_and_no_partial_success_or_parser_write(self):
        args = SimpleNamespace(file=SET, year=None, start_month=None, date_span=True)
        before = SET.read_bytes()
        for kind in ("known", "late"):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                if kind == "known":
                    with mock.patch.object(pcal.setfile, "load_set", side_effect=Problem("synthetic known")), \
                         mock.patch.object(dates, "date_span") as span:
                        self.assertEqual(pcal.check_json(args), 1)
                        span.assert_not_called()
                else:
                    with mock.patch.object(pcal.build, "check_layout", wraps=pcal.build.check_layout) as layout, \
                         mock.patch.object(dates, "date_span", side_effect=RuntimeError("synthetic late coverage failure")):
                        self.assertEqual(pcal.check_json(args), 1)
                        layout.assert_called_once()
            report = json.loads(out.getvalue())
            self.assertEqual(set(report), FIELDS | {"date_span"})
            self.assertEqual(report["schema_version"], 2)
            self.assertIs(report["ok"], False)
            for name in ("project", "spec", "warnings", "readiness_gaps", "date_span"):
                self.assertIsNone(report[name])
            if kind == "known":
                self.assertEqual((report["status"], report["next_action"], report["errors"], err.getvalue()),
                                 ("error", "fix_errors", ["synthetic known"], ""))
            else:
                self.assertEqual((report["status"], report["next_action"], report["errors"]),
                                 ("internal_error", "inspect_error", ["Unexpected check failure; see stderr."]))
                self.assertIn("synthetic late coverage failure", err.getvalue())
                self.assertNotIn("synthetic late coverage failure", out.getvalue())
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(pcal.setfile, "load_set") as load, \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as result:
                pcal.main(["check", str(SET), "--date-span"])
            self.assertEqual(result.exception.code, 2)
            load.assert_not_called()
        self.assertEqual(out.getvalue(), "")
        self.assertIn("--date-span requires --json", err.getvalue())
        self.assertEqual(SET.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
