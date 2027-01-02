"""Synchronous single-writer promotion faults, no crash/concurrency guarantee."""
import errno
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from printcal import package


class PackagePromotion(unittest.TestCase):
    def make(self, root):
        out = root / "same-key"
        stage = root / "stage"
        for path, content in ((out, b"A"), (stage, b"B")):
            path.mkdir()
            (path / "upload").mkdir()
            (path / "upload" / "face.png").write_bytes(content)
            (path / "OPEN.txt").write_bytes(content + b" instructions")
        out.chmod(0o751)
        (out / "OPEN.txt").chmod(0o640)
        (out / "upload" / "face.png").chmod(0o600)
        return out, stage

    def snapshot(self, folder):
        result = {}
        for path in (folder, *sorted(folder.rglob("*"))):
            s = path.lstat()
            mode = s.st_mode
            self.assertTrue(stat.S_ISDIR(mode) or stat.S_ISREG(mode))
            result[str(path.relative_to(folder))] = (
                mode, s.st_uid, s.st_gid, s.st_dev, s.st_ino,
                path.read_bytes() if stat.S_ISREG(mode) else None,
            )
        return result

    def backup(self, root, out):
        (container,) = root.glob(".previous-package-*")
        self.assertEqual(stat.S_IMODE(container.lstat().st_mode), 0o700)
        self.assertEqual(list(container.iterdir()), [container / out.name])
        return container / out.name

    def test_primary_failure_restores_exact_prior_and_original_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, stage = self.make(root)
            prior = self.snapshot(out)
            native = Path.rename
            failure = OSError(errno.EIO, "synthetic promotion fault")
            calls = []

            def rename(path, target):
                calls.append((path, Path(target)))
                if path == stage:
                    self.assertFalse(out.exists())
                    self.assertEqual(self.snapshot(self.backup(root, out)), prior)
                    raise failure
                return native(path, target)

            with mock.patch.object(Path, "rename", new=rename):
                with self.assertRaises(OSError) as caught:
                    package._promote(stage, out)
            self.assertIs(caught.exception, failure)
            self.assertEqual((caught.exception.errno, caught.exception.args), (errno.EIO, failure.args))
            self.assertEqual(self.snapshot(out), prior)
            self.assertEqual(len(calls), 3)
            self.assertEqual(calls[0][0], out)
            self.assertEqual(calls[2], (calls[0][1], out))
            self.assertEqual(set(root.iterdir()), {out, stage})

    def test_occupied_destination_is_never_overwritten_during_recovery(self):
        for kind in ("file", "directory", "dangling"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                out, stage = self.make(root)
                prior = self.snapshot(out)
                native = Path.rename
                calls = []

                def rename(path, target):
                    calls.append((path, Path(target)))
                    if path == stage:
                        if kind == "file":
                            out.write_bytes(b"competing")
                        elif kind == "directory":
                            out.mkdir()
                        else:
                            out.symlink_to(root / "missing")
                        raise OSError(errno.EIO, "synthetic promotion fault")
                    return native(path, target)

                with mock.patch.object(Path, "rename", new=rename):
                    with self.assertRaises(OSError) as caught:
                        package._promote(stage, out)
                old = self.backup(root, out)
                self.assertIn(str(old), str(caught.exception))
                self.assertEqual(self.snapshot(old), prior)
                self.assertEqual(len(calls), 2)
                if kind == "file":
                    self.assertEqual(out.read_bytes(), b"competing")
                elif kind == "directory":
                    self.assertTrue(out.is_dir())
                    self.assertEqual(list(out.iterdir()), [])
                else:
                    self.assertTrue(out.is_symlink())
                    self.assertEqual(out.readlink(), root / "missing")

    def test_inspection_or_restore_failure_retains_exact_recovery_path(self):
        for fault in ("inspect", "restore"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                out, stage = self.make(root)
                prior = self.snapshot(out)
                native_rename, native_lstat = Path.rename, Path.lstat
                failed = False
                calls = []

                def rename(path, target):
                    nonlocal failed
                    calls.append((path, Path(target)))
                    if path == stage:
                        failed = True
                        raise OSError(errno.EIO, "synthetic promotion fault")
                    if failed and fault == "restore":
                        raise OSError(errno.EACCES, "synthetic restoration fault")
                    return native_rename(path, target)

                def lstat(path, *args, **kwargs):
                    if failed and fault == "inspect" and path == out:
                        raise OSError(errno.EIO, "synthetic inspection fault")
                    return native_lstat(path, *args, **kwargs)

                with mock.patch.object(Path, "rename", new=rename), mock.patch.object(Path, "lstat", new=lstat):
                    with self.assertRaises(OSError) as caught:
                        package._promote(stage, out)
                old = self.backup(root, out)
                self.assertFalse(out.exists())
                self.assertIn(str(old), str(caught.exception))
                self.assertEqual(self.snapshot(old), prior)
                self.assertEqual(len(calls), 2 if fault == "inspect" else 3)

    def test_old_move_fault_preserves_prior_and_success_cleans_backup(self):
        for after in (False, True):
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                out, stage = self.make(root)
                prior = self.snapshot(out)
                native = Path.rename
                failure = OSError(errno.EIO, "synthetic prior move fault")

                def rename(path, target):
                    self.assertEqual(path, out)
                    if after:
                        native(path, target)
                    raise failure

                with mock.patch.object(Path, "rename", new=rename):
                    with self.assertRaises(OSError) as caught:
                        package._promote(stage, out)
                if after:
                    old = self.backup(root, out)
                    self.assertFalse(out.exists())
                    self.assertEqual(self.snapshot(old), prior)
                    self.assertIn(str(old), str(caught.exception))
                else:
                    self.assertIs(caught.exception, failure)
                    self.assertEqual(self.snapshot(out), prior)
                    self.assertEqual(set(root.iterdir()), {out, stage})
                    new = self.snapshot(stage)
                    package._promote(stage, out)
                    self.assertEqual(self.snapshot(out), new)
                    self.assertEqual(set(root.iterdir()), {out})

    def test_partial_backup_cleanup_error_retains_promoted_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, stage = self.make(root)
            before, new = self.snapshot(out), self.snapshot(stage)

            def fail_cleanup(container):
                old = Path(container) / out.name
                self.assertEqual(self.snapshot(old), before)
                self.assertEqual(self.snapshot(out), new)
                (old / "OPEN.txt").unlink()
                raise OSError(errno.EIO, "synthetic cleanup fault")

            with mock.patch.object(shutil, "rmtree", side_effect=fail_cleanup):
                with self.assertRaises(OSError) as caught:
                    package._promote(stage, out)
            old = self.backup(root, out)
            self.assertIn(str(old), str(caught.exception))
            self.assertEqual(self.snapshot(out), new)
            self.assertEqual(self.snapshot(old), {n: v for n, v in before.items() if n != "OPEN.txt"})
