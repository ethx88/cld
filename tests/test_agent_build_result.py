"""Opt-in build result: exactly one existing build, no implicit review or package."""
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
from printcal import ROOT, Problem

SET = ROOT / "sets" / "dreamship-desk-2027.json"
FIELDS = {"schema_version", "command", "status", "ok", "project", "artifact",
          "warnings", "readiness_gaps", "errors", "review_checked", "package_status"}


class AgentBuildResult(unittest.TestCase):
    def capture(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pcal.build_json(args)
        raw = out.getvalue()
        self.assertTrue(raw.isascii())
        self.assertEqual(raw.count("\n"), 1)
        self.assertTrue(raw.endswith("\n"))
        value = json.loads(raw)
        self.assertEqual(set(value), FIELDS)
        self.assertEqual((value["schema_version"], value["command"]), (1, "build"))
        self.assertIs(value["review_checked"], False)
        self.assertEqual(value["package_status"], "not_checked")
        if code != 0:
            self.assertIs(value["ok"], False)
            for key in ("project", "artifact", "warnings", "readiness_gaps"):
                self.assertIsNone(value[key])
        return code, value, err.getvalue()

    def test_returned_artifact_one_call_no_secondary_io_or_approval(self):
        args = SimpleNamespace(file=SET, year=2028, start_month=7)
        data, template, spec, base = {}, {}, {}, SET.parent
        folder = ROOT / "build" / "fixture Unicode Á" / "a123456789ab"
        digest = "a123456789ab" + "c" * 52
        manifest = {"id": "fixture", "year": 2028, "start_month": 7,
                    "printer": "dreamship", "template": "desk-calendar", "size": "10x5",
                    "hash": digest, "files": {"cover.png": "x", "pg1.png": "y"},
                    "warnings": ["low dpi"], "not_ready": ["owner not chosen"]}
        with mock.patch.object(pcal.setfile, "load_set", return_value=(data, template, spec, base)) as load, \
             mock.patch.object(pcal.build, "build", return_value=(folder, manifest)) as build, \
             mock.patch.object(pcal.status, "inspect", side_effect=AssertionError("no status")), \
             mock.patch.object(pcal.review, "blank", side_effect=AssertionError("no review")), \
             mock.patch.object(pcal.review, "stored", side_effect=AssertionError("no review read")), \
             mock.patch.object(pcal.review, "record", side_effect=AssertionError("no verdict")), \
             mock.patch.object(pcal.package, "package", side_effect=AssertionError("no package")), \
             mock.patch.object(Path, "read_text", side_effect=AssertionError("no secondary read")), \
             mock.patch.object(Path, "exists", side_effect=AssertionError("no output lookup")):
            code, value, err = self.capture(args)
        self.assertEqual((code, err), (0, ""))
        load.assert_called_once_with(SET, 2028, 7)
        build.assert_called_once_with(data, template, spec, base)
        self.assertEqual(value, {"schema_version": 1, "command": "build", "status": "ok", "ok": True,
            "project": {"id": "fixture", "year": 2028, "start_month": 7, "printer": "dreamship",
                        "template": "desk-calendar", "size": "10x5"},
            "artifact": {"folder": "build/fixture Unicode Á/a123456789ab",
                         "manifest": "build/fixture Unicode Á/a123456789ab/manifest.json",
                         "files_dir": "build/fixture Unicode Á/a123456789ab/files",
                         "contact": "build/fixture Unicode Á/a123456789ab/preview/contact.png",
                         "contact_guides": "build/fixture Unicode Á/a123456789ab/preview/contact-guides.png",
                         "digest": digest, "file_count": 2},
            "warnings": ["low dpi"], "readiness_gaps": ["owner not chosen"], "errors": [],
            "review_checked": False, "package_status": "not_checked"})

    def test_exact_known_problems_from_load_or_build_ascii(self):
        args = SimpleNamespace(file=SET, year=None, start_month=None)
        messages = ["synthetic layout problem", "Lỗi thử\u2028\ud800"]
        for phase in ("load", "build"):
            with self.subTest(phase=phase), \
                 mock.patch.object(pcal.setfile, "load_set") as load, \
                 mock.patch.object(pcal.build, "build") as build:
                if phase == "load":
                    load.side_effect = Problem(messages)
                else:
                    load.return_value = ({}, {}, {}, ROOT)
                    build.side_effect = Problem(messages)
                code, value, err = self.capture(args)
                self.assertEqual((code, value["status"], value["errors"], err),
                                 (1, "error", messages, ""))
                self.assertEqual(build.call_count, int(phase == "build"))

    def test_unexpected_build_and_late_result_failure_no_partial_success(self):
        args = SimpleNamespace(file=SET, year=None, start_month=None)
        for phase in ("build", "late"):
            with self.subTest(phase=phase), \
                 mock.patch.object(pcal.setfile, "load_set", return_value=({}, {}, {}, ROOT)), \
                 mock.patch.object(pcal.build, "build") as build:
                if phase == "build":
                    build.side_effect = OSError("synthetic unexpected build failure")
                else:
                    # Simulate a returned result missing a required field: a
                    # failure to report does not imply the build was undone.
                    build.return_value = (ROOT / "build" / "fixture", {"id": "incomplete"})
                code, value, err = self.capture(args)
                self.assertEqual((code, value["status"], value["errors"]),
                                 (1, "internal_error", ["Unexpected build failure; see stderr."]))
                self.assertIn("Traceback", err)
                self.assertIn("synthetic unexpected build failure" if phase == "build" else "KeyError", err)
                build.assert_called_once()

    def test_parser_routes_only_explicit_build_json_and_ordinary_human_unchanged(self):
        with mock.patch.object(pcal, "build_json", return_value=7) as machine, \
             mock.patch.object(pcal.setfile, "load_set", return_value=({}, {}, {}, ROOT)), \
             mock.patch.object(pcal.build, "build", return_value=(ROOT / "build" / "fixture",
                 {"files": {"one.png": "x"}, "warnings": ["fixture warning"]})) as build:
            self.assertEqual(pcal.main(["build", str(SET), "--year", "2028", "--start-month", "7", "--json"]), 7)
            machine.assert_called_once()
            args = machine.call_args.args[0]
            self.assertEqual((args.file, args.year, args.start_month), (SET, 2028, 7))
            build.assert_not_called()
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(pcal.main(["build", str(SET)]), 0)
            folder = ROOT / "build" / "fixture"
            self.assertEqual(out.getvalue(), f"Built 1 files: {folder}\nPreview: {folder / 'preview/contact.png'}\n  warning: fixture warning\n")
            self.assertEqual(err.getvalue(), "")
            self.assertEqual(machine.call_count, 1)
            build.assert_called_once()
        for command, flag in (("verdict", "--date-span"), ("package", "--date-span"), ("build", "--date-span")):
            argv = [command, str(SET)]
            if command == "verdict":
                argv.append(str(SET.with_name("qa-unused-review-sheet.json")))
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(pcal.setfile, "load_set") as load, \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as result:
                    pcal.main(argv + [flag])
                self.assertEqual(result.exception.code, 2)
                load.assert_not_called()
            self.assertEqual(out.getvalue(), "")
            self.assertIn("unrecognized arguments: " + flag, err.getvalue())

    def test_real_missing_set_json_recognized_and_same_known_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.json"
            argv = [sys.executable, "-B", str(ROOT / "pcal.py"), "build", str(path)]
            human = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=120)
            machine = subprocess.run(argv + ["--json"], cwd=ROOT, capture_output=True, timeout=120)
            self.assertEqual((human.returncode, machine.returncode), (1, 1))
            self.assertEqual((human.stdout, machine.stderr), (b"", b""))
            self.assertTrue(machine.stdout.isascii() and machine.stdout.endswith(b"\n"))
            self.assertEqual(machine.stdout.count(b"\n"), 1)
            value = json.loads(machine.stdout)
            self.assertEqual(set(value), FIELDS)
            self.assertEqual(value["status"], "error")
            self.assertEqual(value["errors"], [v[7:] for v in human.stderr.decode().splitlines()])
            for key in ("project", "artifact", "warnings", "readiness_gaps"):
                self.assertIsNone(value[key])
            self.assertFalse(path.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
