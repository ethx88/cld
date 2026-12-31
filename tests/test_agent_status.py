"""Historical artifact inspection: byte/hash evidence, not current input freshness or approval."""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pcal
from printcal import ROOT, art, build, dates, package, review, setfile, status


def sha(data):
    return hashlib.sha256(data).hexdigest()


class AgentStatus(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "sets/status.json"
        self.path.parent.mkdir()
        # Intentionally minimal metadata and opaque synthetic bytes, not an
        # assertion that a real printer build or current source check passed.
        self.raw = {"id": "qa-status", "events": {}, "written_by": "synthetic"}
        self.path.write_text(json.dumps(self.raw))
        self.effective = {**self.raw, "year": 2027, "start_month": 1, "week_start": "sunday",
                          "holidays": ["us"], "back": {},
                          "theme": {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                                    "rule": "#8C918C", "holiday": "#8A3B12"}}
        self.bytes = {"cover.png": b"synthetic historical A", "january.png": b"synthetic historical B"}
        self.hashes = {name: sha(data) for name, data in self.bytes.items()}
        self.digest = sha(json.dumps([self.hashes, self.effective], sort_keys=True).encode())
        self.parent = self.root / "build/qa-status-2027-01"
        self.folder = self.parent / self.digest[:12]
        self.files = self.folder / "files"
        self.files.mkdir(parents=True)
        for name, data in self.bytes.items():
            (self.files / name).write_bytes(data)
        self.latest = self.parent / "latest"
        self.latest.write_text(self.digest[:12])
        self.manifest = self.folder / "manifest.json"
        self.raw_manifest = {"id": "qa-status", "year": 2027, "start_month": 1,
                             "hash": self.digest, "files": self.hashes}
        self.manifest.write_text(json.dumps(self.raw_manifest))
        self.sheet = self.path.with_suffix(".review.json")
        self.sheet.write_text(json.dumps({"hash": self.digest, "other": "not a verdict"}))

    def run_status(self, path=None, year=None, start_month=None):
        args = SimpleNamespace(file=path if path is not None else self.path,
                               year=year, start_month=start_month)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(status, "ROOT", self.root),              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pcal.status_json(args)
        self.assertTrue(out.getvalue().isascii())
        self.assertEqual(out.getvalue().count("\n"), 1)
        result = json.loads(out.getvalue())
        self.assertEqual(set(result), set(status.empty_report()))
        self.assertEqual((result["schema_version"], result["command"], result["scope"]),
                         (1, "status", "historical_artifact"))
        self.assertEqual((result["input_freshness"], result["approval"], result["package_status"]),
                         ("not_checked", "not_checked", "not_checked"))
        return rc, result, err.getvalue()

    def test_historical_matches_no_hidden_loader_render_or_review(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with contextlib.ExitStack() as stack:
            blocked = [stack.enter_context(mock.patch.object(module, method,
                       side_effect=AssertionError("unexpected hidden operation")))
                       for module, method in ((setfile, "load_set"), (setfile, "load_template"),
                                              (dates, "load_holidays"), (art, "picture"),
                                              (build, "check"), (build, "check_layout"), (build, "build"),
                                              (review, "problems"), (review, "stored"), (package, "package"))]
            rc, report, err = self.run_status()
            self.assertEqual((rc, err, report["ok"]), (0, "", True))
            self.assertEqual(report["artifact"], {"state": "matches_manifest",
                             "folder": str(self.folder.relative_to(self.root).as_posix()), "digest": self.digest,
                             "declared_files": 2, "matched_files": 2, "errors": []})
            self.assertEqual(report["metadata_match"], "matches")
            self.assertEqual(report["review_hash"], {"state": "matches", "digest": self.digest, "errors": []})
            for call in blocked:
                call.assert_not_called()
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, before)
        self.sheet.unlink()
        rc, report, err = self.run_status()
        self.assertEqual((rc, err, report["review_hash"]["state"]), (0, "", "missing"))
        other = self.digest[:12] + ("0" if self.digest[12] != "0" else "1") + self.digest[13:]
        self.sheet.write_text(json.dumps({"hash": other}))
        rc, report, err = self.run_status()
        self.assertEqual((rc, err, report["review_hash"]["state"]), (0, "", "mismatch"))
        self.sheet.write_text(json.dumps({"hash": self.digest[:12]}))
        rc, report, err = self.run_status()
        self.assertEqual((rc, err, report["review_hash"]["state"]), (1, "", "invalid"))

    def test_metadata_match_and_artifact_integrity_are_separate(self):
        self.path.write_text(json.dumps({**self.raw, "written_by": "different synthetic metadata"}))
        rc, report, err = self.run_status()
        self.assertEqual((rc, err), (1, ""))
        self.assertEqual((report["artifact"]["state"], report["metadata_match"],
                          report["review_hash"]["state"]), ("matches_manifest", "mismatch", "matches"))
        self.path.write_text(json.dumps(self.raw))
        (self.files / "cover.png").write_bytes(b"corrupt")
        rc, report, err = self.run_status()
        self.assertEqual((rc, err, report["artifact"]["matched_files"]), (1, "", 1))
        self.assertEqual((report["artifact"]["state"], report["metadata_match"],
                          report["review_hash"]["state"]), ("mismatch", "matches", "matches"))
        self.assertEqual(report["artifact"]["errors"], ["cover.png: bytes do not match stored SHA-256"])
        (self.files / "cover.png").unlink()
        (self.files / "extra.png").write_bytes(b"extra")
        rc, report, err = self.run_status()
        self.assertEqual((rc, err, report["artifact"]["matched_files"]), (1, "", 1))
        self.assertEqual(report["artifact"]["errors"], ["files: missing ['cover.png'], unexpected ['extra.png']"])

    def test_manifest_full_digest_identity_and_safe_face_names(self):
        cases = [
            ([], "manifest: must be an object"),
            ({**self.raw_manifest, "hash": self.digest[:12]}, "manifest.hash: must be a full lowercase SHA-256 digest"),
            ({**self.raw_manifest, "hash": "0" * 64}, "manifest.hash: does not match latest folder suffix"),
            ({**self.raw_manifest, "start_month": 2}, "manifest: id/year/start_month do not match selected project"),
            ({**self.raw_manifest, "files": {}}, "manifest.files: must be a nonempty object"),
            ({**self.raw_manifest, "files": {"../outside.png": "0" * 64}}, "manifest.files: unsafe face name '../outside.png'"),
            ({**self.raw_manifest, "files": {"cover.png": self.digest[:12]}}, "manifest.files: cover.png must have a full lowercase SHA-256 digest"),
        ]
        for manifest, message in cases:
            with self.subTest(message=message):
                self.manifest.write_text(json.dumps(manifest))
                with mock.patch.object(status, "_hash_file", side_effect=AssertionError("manifest not validated")) as read:
                    rc, report, err = self.run_status()
                read.assert_not_called()
                self.assertEqual((rc, err, report["artifact"]["state"]), (1, "", "invalid"))
                self.assertEqual(report["artifact"]["errors"], [message])
                self.assertEqual((report["metadata_match"], report["review_hash"]["state"]),
                                 ("not_checked", "not_checked"))
        self.manifest.write_text(json.dumps(self.raw_manifest))
        self.latest.write_text("../outside")
        rc, report, err = self.run_status()
        self.assertEqual((rc, err, report["artifact"]["state"]), (1, "", "invalid"))
        self.assertEqual(report["artifact"]["errors"],
                         ["artifact: latest must contain a 12-character lowercase hexadecimal folder suffix"])

    def test_unsafe_local_ancestors_and_files_are_never_opened(self):
        sentinel = self.root / "sentinel"
        sentinel.write_bytes(b"synthetic sentinel")
        real_open = Path.open

        def check_unsafe(target, section, directory=False):
            saved = target.with_name(target.name + "-saved")
            target.rename(saved)
            try:
                target.symlink_to(saved if directory else sentinel, target_is_directory=directory)
            except (OSError, NotImplementedError):
                saved.rename(target)
                return
            try:
                def guard(path, *args, **kwargs):
                    if path == target or path == sentinel or path.is_relative_to(target):
                        raise AssertionError("unsafe path opened")
                    return real_open(path, *args, **kwargs)
                with mock.patch.object(Path, "open", guard):
                    rc, report, err = self.run_status()
                self.assertEqual((rc, err), (1, ""))
                errors = report["errors"] if section == "global" else report[section]["errors"]
                self.assertTrue(any("unsafe local path " + target.relative_to(self.root).as_posix() in msg
                                    for msg in errors), errors)
                self.assertEqual(sentinel.read_bytes(), b"synthetic sentinel")
                self.assertTrue(target.is_symlink())
            finally:
                target.unlink()
                saved.rename(target)

        check_unsafe(self.path, "global")
        check_unsafe(self.root / "build", "artifact", directory=True)
        check_unsafe(self.latest, "artifact")
        check_unsafe(self.manifest, "artifact")
        check_unsafe(self.files, "artifact", directory=True)
        check_unsafe(self.files / "cover.png", "artifact")
        check_unsafe(self.sheet, "review_hash")

        if hasattr(os, "mkfifo"):
            target = self.files / "cover.png"
            original = target.read_bytes()
            target.unlink()
            os.mkfifo(target)
            try:
                def guard(path, *args, **kwargs):
                    if path == target:
                        raise AssertionError("FIFO opened")
                    return real_open(path, *args, **kwargs)
                with mock.patch.object(Path, "open", guard):
                    rc, report, err = self.run_status()
                self.assertEqual((rc, err, report["artifact"]["state"]), (1, "", "invalid"))
                self.assertIn("expected regular file (no symlinks)", report["artifact"]["errors"][0])
            finally:
                target.unlink()
                target.write_bytes(original)
        rc, report, err = self.run_status(path=self.path.parent / ".." / "sets/status.json")
        self.assertEqual((rc, err), (1, ""))
        self.assertEqual(report["errors"], ["status: path must be inside the local repository without '..'"])

    def test_effective_defaults_overrides_cli_and_true_internal_error(self):
        self.assertEqual(setfile.effective_set(self.raw), self.effective)
        self.assertIs(type(setfile.effective_set(self.raw)["events"]), dict)
        for empty in ([], {}, ""):
            raw = {**self.raw, "events": empty}
            self.assertIs(type(setfile.effective_set(raw, 2028, 7)["events"]), type(empty))
            self.assertEqual(setfile.effective_set(raw, 2028, 7)["events"], empty)
        rc, report, err = self.run_status(year=2028, start_month=7)
        self.assertEqual((rc, err, report["artifact"]["state"]), (1, "", "missing"))
        self.assertEqual(report["project"], {"id": "qa-status", "year": 2028, "start_month": 7})
        result = subprocess.run([sys.executable, "-B", str(ROOT / "pcal.py"), "status", "sets/sample-2027.json"],
                                cwd=ROOT, capture_output=True, timeout=30)
        self.assertEqual((result.returncode, result.stdout), (2, b""))
        self.assertIn(b"the following arguments are required: --json", result.stderr)
        with mock.patch.object(status, "inspect", side_effect=RuntimeError("synthetic private diagnostic")):
            rc, report, err = self.run_status()
        self.assertEqual((rc, report["status"], report["project"]), (1, "internal_error", None))
        self.assertEqual(report["errors"], ["Unexpected status failure; see stderr."])
        self.assertEqual(report["artifact"]["state"], "not_checked")
        self.assertIn("synthetic private diagnostic", err)
