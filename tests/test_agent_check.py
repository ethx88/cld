"""Opt-in machine-readable check; human output and write gates remain separate."""
import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pcal
from printcal import ROOT, Problem, setfile


SET = ROOT / "sets" / "dreamship-desk-2027.json"
FIELDS = {"schema_version", "command", "status", "ok", "project", "spec",
          "warnings", "readiness_gaps", "errors", "review_checked", "package_status",
          "next_action"}


class AgentCheck(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(ROOT / "pcal.py"), *map(str, args)],
                              cwd=ROOT, capture_output=True, text=True, timeout=120)

    def report(self, out, status, ok):
        self.assertTrue(out.endswith("\n"))
        self.assertEqual(len(out.splitlines()), 1)
        report = json.loads(out)
        self.assertEqual(set(report), FIELDS)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["command"], "check")
        self.assertEqual(report["status"], status)
        self.assertIs(report["ok"], ok)
        self.assertIs(report["review_checked"], False)
        self.assertEqual(report["package_status"], "not_checked")
        if not ok:
            for field in ("project", "spec", "warnings", "readiness_gaps"):
                self.assertIsNone(report[field])
            self.assertTrue(report["errors"])
        return report

    def test_real_valid_override_json_matches_human_readiness(self):
        before = SET.read_bytes()
        human = self.cli("check", SET, "--year", 2028, "--start-month", 7)
        machine = self.cli("check", SET, "--year", 2028, "--start-month", 7, "--json")
        self.assertEqual((human.returncode, machine.returncode), (0, 0))
        self.assertEqual((human.stderr, machine.stderr), ("", ""))
        report = self.report(machine.stdout, "ok", True)
        self.assertEqual(report["project"], {"id": "dreamship-desk-2027", "year": 2028,
                         "start_month": 7, "printer": "dreamship", "template": "desk-calendar", "size": "10x5"})
        self.assertEqual(report["spec"], {"format": "png", "file_count": 14,
                         "canvas_px": [3075, 1575], "dpi": 300})
        self.assertEqual(report["warnings"], [x[11:] for x in human.stdout.splitlines()
                          if x.startswith("  warning: ")])
        self.assertEqual(report["readiness_gaps"], [x[18:] for x in human.stdout.splitlines()
                          if x.startswith("  before package: ")])
        self.assertTrue(report["readiness_gaps"])
        self.assertEqual(report["next_action"], "resolve_readiness")
        self.assertEqual(report["errors"], [])
        self.assertEqual(SET.read_bytes(), before)

    def test_known_problem_json_and_parser_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.json"
            human = self.cli("check", path)
            machine = self.cli("check", path, "--json")
            self.assertEqual((human.returncode, machine.returncode), (1, 1))
            self.assertEqual(machine.stderr, "")
            report = self.report(machine.stdout, "error", False)
            self.assertEqual(report["errors"], [x[7:] for x in human.stderr.splitlines()])
            self.assertEqual(report["next_action"], "fix_errors")
            self.assertFalse(path.exists())
        # An escaped non-ASCII/error code point must not break the single
        # machine-readable stdout line, even on a non-UTF8 output stream.
        args = SimpleNamespace(file=SET, year=None, start_month=None)
        message = "Lỗi thử\u2028\ud800"
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(pcal.setfile, "load_set", side_effect=pcal.Problem(message)), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(pcal.check_json(args), 1)
        self.assertTrue(out.getvalue().isascii())
        self.assertEqual(self.report(out.getvalue(), "error", False)["errors"], [message])
        self.assertEqual(err.getvalue(), "")
        for args in [("check", SET, "--json", "--year", "not-int"),
                     ("package", SET, "--date-span")]:
            result = self.cli(*args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("usage:", result.stderr)

    def test_cover_shape_is_repairable_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            data = json.loads(SET.read_text())
            data["cover"] = []
            path.write_text(json.dumps(data))
            before = path.read_bytes()
            human = self.cli("check", path)
            machine = self.cli("check", path, "--json")
            self.assertEqual((human.returncode, machine.returncode), (1, 1))
            self.assertEqual((human.stdout, human.stderr, machine.stderr),
                             ("", "ERROR: cover: must be an object\n", ""))
            report = self.report(machine.stdout, "error", False)
            self.assertEqual(report["errors"], ["cover: must be an object"])
            self.assertEqual(report["next_action"], "fix_errors")
            self.assertEqual(path.read_bytes(), before)

    def test_set_container_shape_paths_and_existing_keys(self):
        raw = json.loads(SET.read_text())
        null_month = copy.deepcopy(raw)
        null_month["months"][0] = None
        cases = [
            (None, "set: must be a JSON object"),
            ([raw], "set: must be a JSON object"),
            ({**raw, "cover": []}, "cover: must be an object"),
            ({**raw, "months": None}, "months: must be an array"),
            (null_month, "months[0]: must be an object"),
            ({**raw, "theme": []}, "theme: must be an object"),
            ({**raw, "events": None}, "events: must be an array"),
            ({**raw, "events": [42]}, "events[0]: must be an object"),
            ({**raw, "qa_unknown": True, "cover": []}, "unknown key 'qa_unknown'"),
            ({k: v for k, v in raw.items() if k != "cover"}, "missing key 'cover'"),
            ({**raw, "months": []}, "months: need 12 entries in calendar order, got 0"),
            ({**raw, "events": [{"date": "bad", "label": "Test"}]},
             "events[0]: needs date (MM-DD or YYYY-MM-DD) and label"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shape.json"
            for index, (data, expected) in enumerate(cases):
                with self.subTest(index=index):
                    path.write_text(json.dumps(data))
                    before = path.read_bytes()
                    with self.assertRaises(Problem) as raised:
                        setfile.load_set(path)
                    self.assertEqual(raised.exception.items, [expected])
                    self.assertEqual(path.read_bytes(), before)

    def test_legacy_empty_events_and_omitted_defaults_unchanged(self):
        raw = json.loads(SET.read_text())
        theme = {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                 "rule": "#8C918C", "holiday": "#8A3B12"}
        omitted = {k: v for k, v in raw.items() if k not in
                   ("year", "start_month", "week_start", "holidays", "events", "back", "theme", "research")}
        want = {**omitted, "year": 2027, "start_month": 1, "week_start": "sunday",
                "holidays": ["us"], "events": [], "back": {}, "theme": theme}
        cases = [(omitted, want)]
        for events in ([], {}, ""):
            original = {**raw, "events": events, "theme": {}, "back": {}, "research": {}}
            cases.append((original, {**original, "theme": theme}))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.json"
            for original, expected in cases:
                with self.subTest(events=repr(expected["events"])):
                    path.write_text(json.dumps(original))
                    before = path.read_bytes()
                    data, _, _, _ = setfile.load_set(path)
                    self.assertEqual(data, expected)
                    self.assertIs(type(data["events"]), type(expected["events"]))
                    self.assertEqual(path.read_bytes(), before)

    def test_real_layout_then_unexpected_engine_failure_stays_internal(self):
        # Real valid source and layout; inject only the late unexpected failure.
        args = SimpleNamespace(file=SET, year=None, start_month=None)
        before = SET.read_bytes()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(pcal.build, "check_layout", wraps=pcal.build.check_layout) as layout, \
             mock.patch.object(pcal.build, "readiness", side_effect=RuntimeError("synthetic late engine failure")) as readiness, \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(pcal.check_json(args), 1)
        self.assertEqual(layout.call_count, 1)
        self.assertEqual(readiness.call_count, 1)
        report = self.report(out.getvalue(), "internal_error", False)
        self.assertEqual(report["errors"], ["Unexpected check failure; see stderr."])
        self.assertEqual(report["next_action"], "inspect_error")
        self.assertNotIn("synthetic late engine failure", out.getvalue())
        self.assertIn("Traceback", err.getvalue())
        self.assertIn("synthetic late engine failure", err.getvalue())
        self.assertEqual(SET.read_bytes(), before)

    def test_no_gaps_advisory_and_late_readiness_failure_never_partial(self):
        # A mock of the check result tests protocol state, not owner approval.
        args = SimpleNamespace(file=SET, year=None, start_month=None)
        data = {"id": "synthetic-state", "year": 2027, "start_month": 1,
                "template": "synthetic", "size": "fixture"}
        template = {"printer": {"id": "fixture"}}
        spec = {"format": "png", "pages": [{}], "canvas_px": [100, 100], "dpi": 300}
        with mock.patch.object(pcal.setfile, "load_set", return_value=(data, template, spec, ROOT)), \
             mock.patch.object(pcal.build, "check"), \
             mock.patch.object(pcal.build, "check_layout", return_value=[]) as layout, \
             mock.patch.object(pcal.build, "readiness", return_value=[]) as readiness:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(pcal.check_json(args), 0)
            report = self.report(out.getvalue(), "ok", True)
            self.assertEqual(report["warnings"], [])
            self.assertEqual(report["readiness_gaps"], [])
            self.assertEqual(report["next_action"], "build_and_review")
            self.assertEqual(err.getvalue(), "")
            self.assertEqual(layout.call_count, 1)
            self.assertEqual(readiness.call_count, 1)
            readiness.side_effect = RuntimeError("synthetic late private diagnostic")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(pcal.check_json(args), 1)
            report = self.report(out.getvalue(), "internal_error", False)
            self.assertEqual(report["errors"], ["Unexpected check failure; see stderr."])
            self.assertEqual(report["next_action"], "inspect_error")
            self.assertNotIn("synthetic late private diagnostic", out.getvalue())
            self.assertIn("synthetic late private diagnostic", err.getvalue())
            self.assertEqual(layout.call_count, 2)
            self.assertEqual(readiness.call_count, 2)
