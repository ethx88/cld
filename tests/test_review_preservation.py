"""Preserving the editable review artifact is separate from accepting a verdict."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from printcal import ROOT, Problem, build, setfile


DIGEST = "123456789abc" + "d" * 52


class ReviewPreservation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.final = self.root / DIGEST[:12]
        self.work = self.root / "work"
        self.final.mkdir()
        self.work.mkdir()
        self.sheet = self.final / "review-blank.json"
        self.manifest = self.final / "manifest.json"
        self.manifest.write_text(json.dumps({"hash": DIGEST}))
        # Deliberately opaque, not a valid verdict: the user's editable
        # artifact must survive regardless of whether review later accepts it.
        self.raw = b"{ incomplete notes \n  \xc3\xa9 \n"
        self.sheet.write_bytes(self.raw)
        self.sheet.chmod(0o640)

    def test_same_full_digest_preserves_opaque_bytes_and_mode(self):
        original = self.sheet.stat()
        build.preserve_review_sheet(self.final, self.work, DIGEST)
        copied = self.work / self.sheet.name
        self.assertEqual(copied.read_bytes(), self.raw)
        self.assertEqual(copied.stat().st_mode, original.st_mode)
        self.assertEqual(copied.stat().st_mtime_ns, original.st_mtime_ns)
        self.assertEqual(self.sheet.read_bytes(), self.raw)

    def test_no_generated_sheet_is_a_noop(self):
        self.sheet.unlink()
        self.manifest.unlink()
        build.preserve_review_sheet(self.final, self.work, DIGEST)
        self.assertEqual(list(self.work.iterdir()), [])

    def test_old_manifest_must_match_full_digest_before_copy(self):
        for previous in (None, "not-json", "[]",
                         json.dumps({"hash": DIGEST[:12] + "e" * 52})):
            with self.subTest(previous=previous):
                if self.manifest.exists():
                    self.manifest.unlink()
                if previous is not None:
                    self.manifest.write_text(previous)
                with self.assertRaises(Problem):
                    build.preserve_review_sheet(self.final, self.work, DIGEST)
                self.assertEqual(self.sheet.read_bytes(), self.raw)
                self.assertEqual(list(self.work.iterdir()), [])

    def test_nonregular_sheet_does_not_get_replaced(self):
        self.sheet.unlink()
        self.sheet.mkdir()
        with self.assertRaisesRegex(Problem, "not a regular file"):
            build.preserve_review_sheet(self.final, self.work, DIGEST)
        self.assertTrue(self.sheet.is_dir())
        self.assertEqual(list(self.work.iterdir()), [])

    def test_symlinked_artifact_manifest_or_build_is_not_followed(self):
        outside = self.root / "outside"
        outside.write_bytes(b"outside sentinel")
        self.sheet.unlink()
        try:
            self.sheet.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("creating symlinks is unavailable")
        with self.assertRaisesRegex(Problem, "not a regular file"):
            build.preserve_review_sheet(self.final, self.work, DIGEST)
        self.assertTrue(self.sheet.is_symlink())
        self.assertEqual(outside.read_bytes(), b"outside sentinel")
        self.sheet.unlink()
        self.sheet.write_bytes(self.raw)
        self.manifest.unlink()
        self.manifest.symlink_to(outside)
        with self.assertRaisesRegex(Problem, "regular previous manifest"):
            build.preserve_review_sheet(self.final, self.work, DIGEST)
        self.assertEqual(self.sheet.read_bytes(), self.raw)
        alias = self.root / "alias"
        alias.symlink_to(self.final, target_is_directory=True)
        with self.assertRaisesRegex(Problem, "symlinked build"):
            build.preserve_review_sheet(alias, self.work, DIGEST)
        self.assertEqual(outside.read_bytes(), b"outside sentinel")
        self.assertEqual(list(self.work.iterdir()), [])

    def test_copy_failure_in_actual_rebuild_preserves_prior_build(self):
        data, template, spec, base = setfile.load_set(ROOT / "sets" / "sample-2027.json")
        # Single real cover with its unchanged geometry; no provider contact.
        spec = dict(spec, pages=spec["pages"][:1])
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            folder, manifest = build.build(data, template, spec, base, target)
            (folder / "review-blank.json").write_bytes(self.raw)
            def snapshot():
                return {str(p.relative_to(folder.parent)): (p.read_bytes(), p.stat().st_mode)
                        for p in folder.parent.rglob("*") if p.is_file()}
            before = snapshot()
            def fail_copy(source, destination, **options):
                destination.write_bytes(b"partial")
                raise OSError("synthetic copy failure")
            with mock.patch.object(build.shutil, "copy2", side_effect=fail_copy):
                with self.assertRaisesRegex(Problem, "cannot preserve review sheet"):
                    build.build(data, template, spec, base, target)
            self.assertEqual(snapshot(), before)
            self.assertFalse(list(folder.parent.glob(".work-*")))
