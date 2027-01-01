"""The receipt-bound upload helper never discovers or rebuilds a package."""
import copy
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from printcal import Problem
from printcal.handoff import verify_upload


class AgentHandoff(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name).resolve()
        self.root = self.parent / "work"
        self.root.mkdir()
        self.outside = self.parent / "outside"
        self.outside.mkdir()
        (self.outside / "sentinel").write_bytes(b"PRIVATE-QA-OUTSIDE")
        self.a = self.fixture(b"A", draft=False)

    def fixture(self, token, draft=False):
        digest = hashlib.sha256(token).hexdigest()
        relative = "out/sample-2027-07" + ("-draft" if draft else "")
        project = {"id": "sample", "year": 2027, "start_month": 7, "printer": "printify",
                   "template": "1368", "size": "11x8.5"}
        package = {"folder": relative, "manifest": relative + "/manifest.json",
                   "upload_dir": relative + "/upload", "open": relative + "/OPEN.txt",
                   "contact": relative + "/preview/contact.png",
                   "contact_guides": relative + "/preview/contact-guides.png",
                   "digest": digest, "file_count": 2}
        warnings = ["synthetic draft warning"] if draft else []
        report = {"schema_version": 1, "command": "package", "mode": "draft" if draft else "normal",
                  "status": "ok", "ok": True, "project": project, "package": package,
                  "warnings": warnings, "readiness_gaps": [], "errors": [],
                  "review_checked": not draft, "approval": "not_checked",
                  "package_status": "draft_not_for_sale" if draft else "ready_for_owner_approval"}
        faces = {"cover_10.png": token + b" cover", "pg1_10.jpg": token + b" month"}
        manifest = dict(project, template=1368, hash=digest, warnings=warnings, not_ready=[],
                        files={name: hashlib.sha256(body).hexdigest() for name, body in faces.items()})
        captured = json.dumps(manifest, indent=1).encode()
        folder = self.root / relative
        if folder.exists():
            shutil.rmtree(folder)
        (folder / "upload").mkdir(parents=True)
        (folder / "manifest.json").write_bytes(captured)
        for name, body in faces.items():
            (folder / "upload" / name).write_bytes(body)
        return report, captured, folder

    def check(self, fixture):
        report, captured, folder = fixture
        self.assertEqual(verify_upload(report, captured, root=self.root),
                         (folder / "upload/cover_10.png", folder / "upload/pg1_10.jpg"))

    def rejected(self, report, captured, root=None):
        with self.assertRaises(Problem) as caught:
            verify_upload(report, captured, root=self.root if root is None else root)
        self.assertTrue(all(value.startswith("handoff: ") for value in caught.exception.items))
        self.assertNotIn("PRIVATE-QA-OUTSIDE", str(caught.exception))
        self.assertNotIn(str(self.outside), str(caught.exception))

    def test_normal_and_draft_use_only_verified_upload_faces(self):
        self.check(self.a)
        draft = self.fixture(b"D", draft=True)
        self.check(draft)
        report, captured, folder = self.a
        (folder / "OPEN.txt").write_bytes(b"not captured")
        (folder / "preview").mkdir()
        (folder / "preview/contact.png").write_bytes(b"not captured either")
        self.check(self.a)
        # No preview/OPEN/other package integrity or approval promise.
        self.assertEqual(report["approval"], "not_checked")

    def test_delayed_receipt_never_falls_back_to_latest_or_repackages(self):
        latest = self.root / "build/sample-2027-07/latest"
        latest.parent.mkdir(parents=True)
        latest.write_text("a different failed build")
        self.check(self.a)
        b = self.fixture(b"B")
        self.assertEqual(self.a[2], b[2])
        self.rejected(*self.a[:2])
        self.check(b)
        self.assertEqual(latest.read_text(), "a different failed build")

    def test_manifest_exact_bytes_and_upload_set_and_hash(self):
        for mutation in ("manifest-text", "bytes", "missing", "extra", "extra-dir",
                         "bad-face", "bad-hash", "duplicate", "invalid-json",
                         "wrong-capture"):
            with self.subTest(mutation=mutation):
                report, captured, folder = self.fixture(b"A")
                manifest = folder / "manifest.json"
                upload = folder / "upload"
                if mutation == "manifest-text":
                    manifest.write_bytes(captured + b"\n")
                elif mutation == "bytes":
                    (upload / "cover_10.png").write_bytes(b"wrong")
                elif mutation == "missing":
                    (upload / "cover_10.png").unlink()
                elif mutation == "extra":
                    (upload / "extra.png").write_bytes(b"extra")
                elif mutation == "extra-dir":
                    (upload / "extra").mkdir()
                elif mutation in ("bad-face", "bad-hash"):
                    m = json.loads(captured)
                    if mutation == "bad-face":
                        m["files"]["../sentinel"] = m["files"].pop("cover_10.png")
                    else:
                        m["files"]["cover_10.png"] = "abc"
                    captured = json.dumps(m).encode()
                    manifest.write_bytes(captured)
                elif mutation == "duplicate":
                    captured = captured[:-1] + b', "hash": "' + report["package"]["digest"].encode() + b'"}'
                    manifest.write_bytes(captured)
                elif mutation == "invalid-json":
                    captured = b"{"
                elif mutation == "wrong-capture":
                    m = json.loads(captured)
                    m["hash"] = "f" * 64
                    captured = json.dumps(m).encode()
                self.rejected(report, captured)

    def test_bad_receipt_or_captured_path_never_opens_or_lists_files(self):
        report, captured, _ = self.a
        for target, key, value in (("root", "schema_version", True), ("root", "ok", 1),
                                   ("root", "mode", "draft"), ("root", "status", "error"),
                                   ("project", "id", "../outside"), ("project", "year", True),
                                   ("project", "start_month", 13), ("package", "file_count", True),
                                   ("package", "digest", "abc"), ("package", "folder", str(self.outside)),
                                   ("package", "manifest", "../outside/sentinel"),
                                   ("package", "upload_dir", str(self.outside))):
            with self.subTest(key=key, value=value):
                bad = copy.deepcopy(report)
                (bad if target == "root" else bad[target])[key] = value
                with mock.patch.object(Path, "open", side_effect=AssertionError("unexpected open")), \
                     mock.patch.object(Path, "iterdir", side_effect=AssertionError("unexpected list")):
                    self.rejected(bad, captured)

    def test_symlink_fifo_and_ancestor_guards_do_not_open_or_list_outside(self):
        for component in ("face", "manifest", "upload", "folder", "out", "root-ancestor", "fifo"):
            if component == "fifo" and not hasattr(os, "mkfifo"):
                continue
            with self.subTest(component=component):
                # Independent ordinary workspace for each mutation.
                self.root = self.parent / ("work-" + component)
                self.root.mkdir()
                report, captured, folder = self.fixture(b"A")
                manifest, upload = folder / "manifest.json", folder / "upload"
                face = upload / "cover_10.png"
                root = self.root
                permitted_open, permitted_list = {manifest}, {upload}
                if component in ("face", "fifo"):
                    face.unlink()
                    if component == "fifo":
                        os.mkfifo(face)
                    else:
                        face.symlink_to(self.outside / "sentinel")
                elif component == "manifest":
                    manifest.unlink()
                    manifest.symlink_to(self.outside / "sentinel")
                    permitted_open.clear()
                    permitted_list.clear()
                elif component == "root-ancestor":
                    link = self.parent / "alias"
                    link.symlink_to(self.parent, target_is_directory=True)
                    root = link / self.root.name
                    permitted_open.clear()
                    permitted_list.clear()
                else:
                    changed = {"upload": upload, "folder": folder, "out": folder.parent}[component]
                    shutil.rmtree(changed)
                    changed.symlink_to(self.outside, target_is_directory=True)
                    permitted_list.clear()
                    if component != "upload":
                        permitted_open.clear()
                original_open, original_list = Path.open, Path.iterdir

                def guarded_open(path, *args, **kwargs):
                    self.assertIn(path, permitted_open)
                    return original_open(path, *args, **kwargs)

                def guarded_list(path, *args, **kwargs):
                    self.assertIn(path, permitted_list)
                    return original_list(path, *args, **kwargs)

                with mock.patch.object(Path, "open", guarded_open), mock.patch.object(Path, "iterdir", guarded_list):
                    self.rejected(report, captured, root=root)
                self.assertEqual((self.outside / "sentinel").read_bytes(), b"PRIVATE-QA-OUTSIDE")
