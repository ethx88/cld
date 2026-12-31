"""Opt-in machine-readable check; human output and write gates remain separate."""
import contextlib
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
from printcal import ROOT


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
                     ("build", SET, "--json")]:
            result = self.cli(*args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("usage:", result.stderr)

    def test_unexpected_shape_is_generic_json_and_diagnostic_stderr(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            data = json.loads(SET.read_text())
            data["cover"] = []
            path.write_text(json.dumps(data))
            before = path.read_bytes()
            human = self.cli("check", path)
            machine = self.cli("check", path, "--json")
            self.assertEqual((human.returncode, machine.returncode), (1, 1))
            self.assertIn("Traceback", machine.stderr)
            self.assertEqual(human.stderr.splitlines()[-1], machine.stderr.splitlines()[-1])
            report = self.report(machine.stdout, "internal_error", False)
            self.assertEqual(report["errors"], ["Unexpected check failure; see stderr."])
            self.assertEqual(report["next_action"], "inspect_error")
            self.assertNotIn("Traceback", machine.stdout)
            self.assertEqual(path.read_bytes(), before)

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
