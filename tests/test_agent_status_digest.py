"""Inspect a retained historical artifact by exact full digest, never latest."""
import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pcal
from printcal import Problem, art, build, dates, package, review, setfile, status

def sha(b):
    return hashlib.sha256(b).hexdigest()

class AgentStatusDigest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.raw = {"id": "qa-retained", "events": {}, "written_by": "synthetic"}
        self.path.write_text(json.dumps(self.raw))
        self.record = self.path.with_suffix(".review.json")
        self.effective = {**self.raw, "year": 2028, "start_month": 7, "week_start": "sunday",
                          "holidays": ["us"], "back": {}, "theme": {
                              "paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                              "rule": "#8C918C", "holiday": "#8A3B12"}}
        self.parent = self.root / "build/qa-retained-2028-07"
        self.versions = {}
        for name in ("A", "B"):
            content = {"cover.png": ("opaque synthetic " + name).encode(), "january.png": b"same face"}
            hashes = {key: sha(value) for key, value in content.items()}
            digest = sha(json.dumps([hashes, self.effective], sort_keys=True).encode())
            folder = self.parent / digest[:12]
            (folder / "files").mkdir(parents=True)
            for key, value in content.items():
                (folder / "files" / key).write_bytes(value)
            manifest = {"hash": digest, "id": "qa-retained", "year": 2028, "start_month": 7, "files": hashes}
            (folder / "manifest.json").write_text(json.dumps(manifest))
            self.versions[name] = digest, folder
        self.a, self.folder_a = self.versions["A"]
        self.b, self.folder_b = self.versions["B"]
        self.assertNotEqual(self.a[:12], self.b[:12])
        self.latest = self.parent / "latest"
        self.latest.write_text(self.b[:12])
        self.record.write_text(json.dumps({"hash": self.b, "note": "opaque synthetic record"}))

    def run_cli(self, digest=None, period=True, json_flag=True):
        argv = ["status", str(self.path)]
        if period:
            argv += ["--year", "2028", "--start-month", "7"]
        if digest is not None:
            argv += ["--digest", digest]
        if json_flag:
            argv += ["--json"]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(status, "ROOT", self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = pcal.main(argv)
            except SystemExit as exc:
                rc = exc.code
        if not json_flag:
            return rc, out.getvalue(), err.getvalue()
        self.assertTrue(out.getvalue().isascii())
        self.assertEqual(out.getvalue().count("\n"), 1)
        report = json.loads(out.getvalue())
        self.assertEqual(set(report), set(status.empty_report()))
        self.assertEqual([report[k] for k in ("input_freshness", "approval", "package_status")],
                         ["not_checked"] * 3)
        self.assertEqual(err.getvalue(), "")
        return rc, report

    def test_exact_a_despite_latest_b_missing_or_unsafe_no_alternate_read(self):
        rc, report = self.run_cli()
        self.assertEqual((rc, report["artifact"]["digest"]), (0, self.b))
        permitted = {self.path, self.record, self.folder_a / "manifest.json",
                     self.folder_a / "files/cover.png", self.folder_a / "files/january.png"}
        old_open, old_lstat, old_iter = Path.open, Path.lstat, Path.iterdir
        opened = []
        def guard(path, *a, **kw):
            self.assertIn(path, permitted)
            opened.append(path)
            return old_open(path, *a, **kw)
        def lst(path, *a, **kw):
            self.assertNotEqual(path, self.latest)
            self.assertFalse(path.is_relative_to(self.folder_b))
            return old_lstat(path, *a, **kw)
        def iterdir(path, *a, **kw):
            self.assertEqual(path, self.folder_a / "files")
            return old_iter(path, *a, **kw)
        for kind in ("b", "missing", "bad", "link"):
            if kind != "b":
                if self.latest.exists() or self.latest.is_symlink():
                    self.latest.unlink()
                if kind == "bad":
                    self.latest.write_text("../other")
                elif kind == "link":
                    self.latest.symlink_to(self.folder_b / "manifest.json")
            opened.clear()
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(Path, "open", guard))
                stack.enter_context(mock.patch.object(Path, "lstat", lst))
                stack.enter_context(mock.patch.object(Path, "iterdir", iterdir))
                blocked = [stack.enter_context(mock.patch.object(obj, method, side_effect=AssertionError("unexpected action")))
                           for obj, method in ((setfile, "load_set"), (setfile, "load_template"),
                           (dates, "load_holidays"), (art, "picture"), (build, "build"), (review, "stored"), (package, "package"))]
                rc, report = self.run_cli(self.a)
                for spy in blocked:
                    spy.assert_not_called()
            self.assertEqual(set(opened), permitted)
            self.assertEqual((rc, report["artifact"]["digest"], report["metadata_match"], report["review_hash"]["state"]),
                             (0, self.a, "matches", "mismatch"))
            self.assertEqual(report["artifact"]["folder"], self.folder_a.relative_to(self.root).as_posix())

    def test_invalid_full_digest_before_set_read_and_required_json(self):
        for value in ("", self.a[:12], self.a[:-1], self.a+"a", self.a.upper(),
                      "../other", self.a[:-1]+"g", " "+self.a, self.a+"\n"):
            with mock.patch.object(status, "_set_metadata", side_effect=AssertionError("no set read")) as meta:
                rc, report = self.run_cli(value)
                meta.assert_not_called()
            self.assertEqual((rc, report["project"], report["artifact"]["state"], report["errors"]),
                             (1, None, "not_checked", ["status: --digest must be a full lowercase SHA-256 digest"]))
        rc, out, err = self.run_cli(self.a, json_flag=False)
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("the following arguments are required: --json", err)

    def test_no_fallback_on_missing_collision_and_manifest_or_path_failure(self):
        other = "f"*64
        self.assertNotIn(other[:12], (self.a[:12], self.b[:12]))
        collision = self.a[:12]+("0" if self.a[12]!="0" else "1")+self.a[13:]
        def failure(digest, state, message):
            with contextlib.ExitStack() as stack:
                for obj, method in ((status, "_verify_faces"), (status, "_review_hash")):
                    spy = stack.enter_context(mock.patch.object(obj, method, side_effect=AssertionError("must not read faces or record")))
                    stack.callback(spy.assert_not_called)
                rc, report = self.run_cli(digest)
            self.assertEqual((rc, report["artifact"]["state"], report["artifact"]["errors"]),
                             (1, state, [message]))
            self.assertIsNone(report["artifact"]["digest"])
            self.assertEqual((report["metadata_match"], report["review_hash"]["state"]), ("not_checked", "not_checked"))
        failure(other, "missing", "artifact: selected build folder is missing")
        failure(collision, "invalid", "manifest.hash: does not match requested full digest")
        manifest = self.folder_a / "manifest.json";saved = manifest.read_bytes()
        manifest.unlink()
        failure(self.a, "invalid", "artifact: selected build manifest is missing")
        manifest.symlink_to(self.folder_b / "manifest.json")
        failure(self.a, "invalid", "status: unsafe local path "+manifest.relative_to(self.root).as_posix()+"; expected regular file (no symlinks)")
        manifest.unlink();manifest.write_bytes(saved)
        relocated = self.folder_a.with_name("saved-a")
        self.folder_a.rename(relocated);self.folder_a.symlink_to(relocated, target_is_directory=True)
        failure(self.a, "invalid", "status: unsafe local path "+self.folder_a.relative_to(self.root).as_posix()+"; expected directory (no symlinks)")

    def test_selected_bytes_metadata_review_hash_and_wrong_period_separate(self):
        before = (self.folder_a / "files/cover.png").read_bytes()
        (self.folder_a / "files/cover.png").write_bytes(b"corrupt synthetic")
        rc, report = self.run_cli(self.a)
        self.assertEqual((rc, report["artifact"]["state"], report["metadata_match"], report["review_hash"]["state"]),
                         (1, "mismatch", "matches", "mismatch"))
        (self.folder_a / "files/cover.png").write_bytes(before)
        self.path.write_text(json.dumps({**self.raw, "written_by": "changed metadata"}))
        rc, report = self.run_cli(self.a)
        self.assertEqual((rc, report["artifact"]["state"], report["metadata_match"], report["review_hash"]["state"]),
                         (1, "matches_manifest", "mismatch", "mismatch"))
        self.path.write_text(json.dumps(self.raw))
        self.record.unlink()
        rc, report = self.run_cli(self.a)
        self.assertEqual((rc, report["artifact"]["state"], report["metadata_match"], report["review_hash"]["state"]),
                         (0, "matches_manifest", "matches", "missing"))
        rc, report = self.run_cli(self.a, period=False)
        self.assertEqual((rc, report["project"]["year"], report["project"]["start_month"], report["artifact"]["state"]),
                         (1, 2027, 1, "missing"))
