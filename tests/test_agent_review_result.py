"""Explicit review result: one existing build/reset, no review judgment or auto approval."""
import contextlib
import io
import json
import stat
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
          "review_sheet", "warnings", "readiness_gaps", "errors", "review_checked", "package_status"}
DIGEST = "a123456789ab" + "c" * 52


def manifest():
    return {"id": "fixture", "year": 2028, "start_month": 7,
            "printer": "dreamship", "template": "desk-calendar", "size": "10x5",
            "hash": DIGEST, "files": {"cover.png": "x", "pg1.png": "y"},
            "warnings": ["fixture warning"], "not_ready": ["owner not chosen"]}


class AgentReviewResult(unittest.TestCase):
    def capture(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pcal.review_json(args)
        raw = out.getvalue()
        self.assertTrue(raw.isascii())
        self.assertEqual(raw.count("\n"), 1)
        self.assertTrue(raw.endswith("\n"))
        report = json.loads(raw)
        self.assertEqual(set(report), FIELDS)
        self.assertEqual((report["schema_version"], report["command"]), (1, "review"))
        self.assertIs(report["review_checked"], False)
        self.assertEqual(report["package_status"], "not_checked")
        if code != 0:
            self.assertIs(report["ok"], False)
            for key in ("project", "artifact", "review_sheet", "warnings", "readiness_gaps"):
                self.assertIsNone(report[key])
        return code, report, err.getvalue()

    def test_one_build_one_blank_reset_returned_path_no_secondary_read_or_review(self):
        args = SimpleNamespace(file=SET, year=2028, start_month=7)
        data, template, spec, base = {}, {}, {}, SET.parent
        value = manifest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "build" / "fixture Unicode Á" / "a123456789ab"
            folder.mkdir(parents=True)
            sheet = folder / "review-blank.json"
            sheet.write_text("synthetic previous filled sheet")
            sheet.chmod(0o640)
            kept = root / "stored-negative-review.json"
            kept.write_text("synthetic old record must not be touched")
            with mock.patch.object(pcal, "ROOT", root), \
                 mock.patch.object(pcal.setfile, "load_set", return_value=(data, template, spec, base)) as load, \
                 mock.patch.object(pcal.build, "build", return_value=(folder, value)) as build, \
                 mock.patch.object(pcal.review, "blank", wraps=pcal.review.blank) as blank, \
                 mock.patch.object(pcal.review, "record", side_effect=AssertionError("no verdict")), \
                 mock.patch.object(pcal.review, "stored", side_effect=AssertionError("no review read")), \
                 mock.patch.object(pcal.review, "problems", side_effect=AssertionError("no review judgment")), \
                 mock.patch.object(pcal.package, "package", side_effect=AssertionError("no package")), \
                 mock.patch.object(pcal.status, "inspect", side_effect=AssertionError("no status")), \
                 mock.patch.object(Path, "read_text", side_effect=AssertionError("no secondary read")), \
                 mock.patch.object(Path, "exists", side_effect=AssertionError("no latest lookup")):
                code, report, err = self.capture(args)
            self.assertEqual((code, err), (0, ""))
            load.assert_called_once_with(SET, 2028, 7)
            build.assert_called_once_with(data, template, spec, base)
            blank.assert_called_once_with(value)
            self.assertEqual(sheet.read_bytes(), json.dumps(pcal.review.blank(value), indent=1).encode())
            self.assertEqual(stat.S_IMODE(sheet.stat().st_mode), 0o640)
            self.assertEqual(kept.read_text(), "synthetic old record must not be touched")
            rel = "build/fixture Unicode Á/a123456789ab"
            self.assertEqual(report, {"schema_version": 1, "command": "review", "status": "ok", "ok": True,
                "project": {"id": "fixture", "year": 2028, "start_month": 7, "printer": "dreamship",
                            "template": "desk-calendar", "size": "10x5"},
                "artifact": {"folder": rel, "manifest": rel + "/manifest.json",
                             "files_dir": rel + "/files", "contact": rel + "/preview/contact.png",
                             "contact_guides": rel + "/preview/contact-guides.png",
                             "digest": DIGEST, "file_count": 2},
                "review_sheet": {"path": rel + "/review-blank.json", "digest": DIGEST, "state": "blank"},
                "warnings": ["fixture warning"], "readiness_gaps": ["owner not chosen"], "errors": [],
                "review_checked": False, "package_status": "not_checked"})

    def test_known_errors_before_blank_write_preserve_exact_messages(self):
        args = SimpleNamespace(file=SET, year=None, start_month=None)
        messages = ["synthetic known problem", "Lỗi thử\u2028\ud800"]
        for phase in ("load", "build"):
            with self.subTest(phase=phase), \
                 mock.patch.object(pcal.setfile, "load_set") as load, \
                 mock.patch.object(pcal.build, "build") as build, \
                 mock.patch.object(pcal, "write_blank_review") as write:
                if phase == "load":
                    load.side_effect = Problem(messages)
                else:
                    load.return_value = ({}, {}, {}, ROOT)
                    build.side_effect = Problem(messages)
                code, report, err = self.capture(args)
                self.assertEqual((code, report["status"], report["errors"], err),
                                 (1, "error", messages, ""))
                self.assertEqual(build.call_count, int(phase == "build"))
                write.assert_not_called()

    def test_blank_write_and_late_report_failure_null_not_rollback(self):
        args = SimpleNamespace(file=SET, year=None, start_month=None)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "already-built"
            folder.mkdir()
            retained = folder / "existing-build-file"
            retained.write_text("synthetic committed artifact")
            sheet = folder / "review-blank.json"
            value = manifest()
            with mock.patch.object(pcal, "ROOT", root), \
                 mock.patch.object(pcal.setfile, "load_set", return_value=({}, {}, {}, ROOT)), \
                 mock.patch.object(pcal.build, "build", return_value=(folder, value)) as build, \
                 mock.patch.object(pcal, "write_blank_review", side_effect=OSError("synthetic failed sheet write")) as write:
                code, report, err = self.capture(args)
                build.assert_called_once()
                write.assert_called_once_with(folder, value)
                self.assertEqual((code, report["status"], report["errors"]),
                                 (1, "internal_error", ["Unexpected review failure; see stderr."]))
                self.assertIn("synthetic failed sheet write", err)
            self.assertFalse(sheet.exists())
            incomplete = dict(value)
            del incomplete["files"]
            with mock.patch.object(pcal, "ROOT", root), \
                 mock.patch.object(pcal.setfile, "load_set", return_value=({}, {}, {}, ROOT)), \
                 mock.patch.object(pcal.build, "build", return_value=(folder, incomplete)) as build:
                code, report, err = self.capture(args)
                self.assertEqual((code, report["status"], report["errors"]),
                                 (1, "internal_error", ["Unexpected review failure; see stderr."]))
                self.assertIn("KeyError", err)
                build.assert_called_once()
            # A failure to report is not rollback of the completed sheet write.
            self.assertEqual(sheet.read_bytes(), json.dumps(pcal.review.blank(incomplete), indent=1).encode())
            self.assertEqual(retained.read_text(), "synthetic committed artifact")

    def test_only_explicit_review_json_and_shared_default_blank_writer(self):
        folder = ROOT / "build" / "fixture"
        value = manifest()
        with mock.patch.object(pcal, "review_json", return_value=7) as machine, \
             mock.patch.object(pcal.setfile, "load_set", return_value=({}, {}, {}, ROOT)), \
             mock.patch.object(pcal.build, "build", return_value=(folder, value)) as build, \
             mock.patch.object(pcal, "write_blank_review", return_value=folder / "review-blank.json") as write:
            self.assertEqual(pcal.main(["review", str(SET), "--year", "2028", "--start-month", "7", "--json"]), 7)
            machine.assert_called_once()
            args = machine.call_args.args[0]
            self.assertEqual((args.file, args.year, args.start_month), (SET, 2028, 7))
            build.assert_not_called()
            write.assert_not_called()
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(pcal.main(["review", str(SET)]), 0)
            self.assertEqual(out.getvalue(), f"Look at {folder / 'preview'} and {folder / 'files'}; fill in {folder / 'review-blank.json'}\n")
            self.assertEqual(err.getvalue(), "")
            self.assertEqual(machine.call_count, 1)
            build.assert_called_once()
            write.assert_called_once_with(folder, value)
        for argv, flag in [
            (["verdict", str(SET), str(SET.with_name("qa-unused-review-sheet.json")), "--date-span"], "--date-span"),
            (["package", str(SET), "--date-span"], "--date-span"),
            (["review", str(SET), "--date-span"], "--date-span")]:
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(pcal.setfile, "load_set") as load, \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as result:
                    pcal.main(argv)
                self.assertEqual(result.exception.code, 2)
                load.assert_not_called()
            self.assertEqual(out.getvalue(), "")
            self.assertIn("unrecognized arguments: " + flag, err.getvalue())

    def test_real_missing_set_json_recognized_same_known_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.json"
            argv = [sys.executable, "-B", str(ROOT / "pcal.py"), "review", str(path)]
            human = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=120)
            machine = subprocess.run(argv + ["--json"], cwd=ROOT, capture_output=True, timeout=120)
            self.assertEqual((human.returncode, machine.returncode), (1, 1))
            self.assertEqual((human.stdout, machine.stderr), (b"", b""))
            self.assertTrue(machine.stdout.isascii() and machine.stdout.endswith(b"\n"))
            self.assertEqual(machine.stdout.count(b"\n"), 1)
            report = json.loads(machine.stdout)
            self.assertEqual(set(report), FIELDS)
            self.assertEqual(report["errors"], [v[7:] for v in human.stderr.decode().splitlines()])
            self.assertEqual(report["status"], "error")
            self.assertIs(report["ok"], False)
            for key in ("project", "artifact", "review_sheet", "warnings", "readiness_gaps"):
                self.assertIsNone(report[key])
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
