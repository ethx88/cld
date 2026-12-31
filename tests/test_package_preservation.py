"""A failed preparation must not replace an already complete package."""
import copy
import json
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from printcal import ROOT, Problem, build, package, setfile


class PackagePreservation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = ROOT / "sets" / "dreamship-desk-2027.json"
        self.data, self.template, spec, self.base = setfile.load_set(self.path)
        # Small focused real-render fixture, existing cover and geometry.
        self.spec = dict(spec, pages=spec["pages"][:1])
        self.out, self.prior_manifest = self.make(self.data)
        self.before = self.snapshot(self.out.parent)
        self.before_out = self.snapshot(self.out)
        self.changed = copy.deepcopy(self.data)
        self.changed["cover"]["subtitle"] = "2027 Desk Calendar - revised"

    def make(self, data):
        return package.package(self.path, data, self.template, self.spec,
                               self.base, draft=True, root=self.root)

    def snapshot(self, root):
        result = {}
        for path in [root] + sorted(root.rglob("*")):
            mode = path.lstat().st_mode
            key = str(path.relative_to(root))
            if stat.S_ISDIR(mode):
                result[key] = ("dir", mode)
            elif stat.S_ISREG(mode):
                result[key] = ("file", mode, path.read_bytes())
            else:
                self.fail(f"unexpected entry {path}")
        return result

    def assert_prior(self):
        self.assertEqual(self.snapshot(self.out.parent), self.before)

    def test_preview_copy_failure_preserves_complete_prior(self):
        native = shutil.copytree
        seen = []

        def fail_preview(src, dst, *args, **kwargs):
            source, destination = Path(src), Path(dst)
            if source.name == destination.name == "preview":
                self.assertNotEqual(destination.parent, self.out)
                self.assertEqual(self.snapshot(destination.parent / "upload"),
                                 self.snapshot(source.parent / "files"))
                self.assertEqual(self.snapshot(self.out), self.before_out)  # before failure
                seen.append(destination)
                raise OSError("synthetic preview copy failure")
            return native(src, dst, *args, **kwargs)

        with mock.patch.object(package.shutil, "copytree", side_effect=fail_preview):
            with self.assertRaisesRegex(OSError, "synthetic preview copy failure"):
                self.make(self.changed)
        self.assertEqual(len(seen), 1)
        self.assertFalse(seen[0].parent.exists())
        self.assert_prior()

    def test_staged_upload_verification_failure_preserves_prior(self):
        native = build.verify_files
        seen = []

        def fail_verify(folder, spec, hashes=None):
            bad = native(folder, spec, hashes)
            if folder.name == "upload" and hashes is not None:
                self.assertEqual(bad, [])
                self.assertNotEqual(folder.parent, self.out)
                self.assertTrue((folder.parent / "preview").is_dir())
                self.assertTrue((folder.parent / "manifest.json").is_file())
                self.assertEqual(self.snapshot(self.out), self.before_out)
                seen.append(folder)
                return ["synthetic staged verification failure"]
            return bad

        with mock.patch.object(build, "verify_files", side_effect=fail_verify):
            with self.assertRaisesRegex(Problem, "synthetic staged verification failure"):
                self.make(self.changed)
        self.assertEqual(len(seen), 1)
        self.assertFalse(seen[0].parent.exists())
        self.assert_prior()

    def test_partial_open_write_failure_preserves_prior(self):
        native = Path.write_text
        seen = []

        def fail_open(path, text, *args, **kwargs):
            if path.name == "OPEN.txt":
                self.assertNotEqual(path.parent, self.out)
                self.assertTrue((path.parent / "manifest.json").is_file())
                self.assertEqual(self.snapshot(self.out), self.before_out)
                native(path, "partial staged instructions", *args, **kwargs)
                seen.append(path)
                raise OSError("synthetic OPEN write failure")
            return native(path, text, *args, **kwargs)

        with mock.patch.object(Path, "write_text", new=fail_open):
            with self.assertRaisesRegex(OSError, "synthetic OPEN write failure"):
                self.make(self.changed)
        self.assertEqual(len(seen), 1)
        self.assertFalse(seen[0].parent.exists())
        self.assert_prior()

    def test_success_replaces_complete_valid_package_and_mode(self):
        mode = self.out.stat().st_mode
        out, manifest = self.make(self.changed)
        self.assertEqual(out, self.out)
        self.assertEqual(out.stat().st_mode, mode)
        self.assertNotEqual(manifest["hash"], self.prior_manifest["hash"])
        self.assertNotEqual(manifest["files"], self.prior_manifest["files"])
        self.assertEqual(json.loads((out / "manifest.json").read_text()), manifest)
        self.assertEqual(build.verify_files(out / "upload", self.spec, manifest["files"]), [])
        self.assertEqual((out / "OPEN.txt").read_text().splitlines()[0], "DRAFT - NOT FOR SALE")
        self.assertEqual({p.name for p in out.iterdir()}, {"upload", "preview", "manifest.json", "OPEN.txt"})
        self.assertEqual({p.name for p in out.parent.iterdir()}, {out.name})

    def test_unsafe_old_destination_is_not_followed_or_overwritten(self):
        # Isolated deliberate unsafe destinations, no external path access.
        shutil.rmtree(self.out)
        self.out.write_bytes(b"reserved destination")
        with self.assertRaises(OSError):
            self.make(self.changed)
        self.assertEqual(self.out.read_bytes(), b"reserved destination")
        self.assertEqual({p.name for p in self.out.parent.iterdir()}, {self.out.name})
        self.out.unlink()
        outside = self.root / "sentinel"
        outside.mkdir()
        (outside / "keep").write_bytes(b"leave this alone")
        try:
            self.out.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("creating symlinks is unavailable")
        for destination in (outside, self.root / "missing-destination"):
            with self.subTest(destination=destination.name):
                self.out.unlink()
                self.out.symlink_to(destination, target_is_directory=True)
                with self.assertRaises(OSError):
                    self.make(self.changed)
                self.assertTrue(self.out.is_symlink())
                self.assertEqual(self.out.readlink(), destination)
                self.assertEqual((outside / "keep").read_bytes(), b"leave this alone")
                self.assertEqual({p.name for p in self.out.parent.iterdir()}, {self.out.name})
