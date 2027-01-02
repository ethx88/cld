"""Build promotion at real local write/readback/manifest boundaries, tiny draw stub."""
import copy
import errno
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image
from printcal import ROOT, build, setfile


class Page:
    def __init__(self, color):
        self.color = color

    def flatten(self):
        return Image.new("RGB", (20, 15), self.color)


class BuildPromotion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data, self.template, spec, self.base = setfile.load_set(ROOT / "sets/dreamship-desk-2027.json")
        self.spec = dict(spec, pages=[{"position": "cover_qa", "role": "cover", "geometry": "qa"}],
                         canvas_px=[20, 15], dpi=300, format="png", max_bytes=100000,
                         view_box=[72, 54], bleed_in=0, geometries={"qa": {"safe": [0, 0, 72, 54], "keepout": []}})
        patcher = mock.patch.object(build, "draw_pages", new=self.draw)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.folder, self.manifest = self.make(self.data)
        self.latest = self.folder.parent / "latest"
        self.sheet = self.folder / "review-blank.json"
        self.raw = b"opaque editable notes, not a verdict\n\xc3\xa9"
        self.sheet.write_bytes(self.raw)
        self.sheet.chmod(0o640)
        self.folder.chmod(0o751)
        self.before = self.snapshot(self.folder)

    def draw(self, data, spec, base, months, rules, labels, phases, bad, warnings):
        yield "cover_qa", Page((15, 28, 39) if data["title"] == self.data["title"] else (89, 42, 17)), {}

    def make(self, data):
        return build.build(data, self.template, self.spec, self.base, self.root)

    def snapshot(self, path):
        rows = {}
        for p in (path, *sorted(path.rglob("*"))):
            s = p.lstat()
            self.assertTrue(stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode))
            rows[str(p.relative_to(path))] = (
                s.st_mode, s.st_uid, s.st_gid, s.st_dev, s.st_ino,
                p.read_bytes() if stat.S_ISREG(s.st_mode) else None)
        return rows

    def backup(self):
        (container,) = self.folder.parent.glob(".previous-build-*")
        self.assertEqual(stat.S_IMODE(container.lstat().st_mode), 0o700)
        return container / self.folder.name

    def clean(self):
        self.assertFalse(list(self.folder.parent.glob(".previous-build-*")))
        self.assertFalse(list(self.folder.parent.glob(".work-*")))

    def test_rename_failure_restores_exact_prior_and_latest(self):
        native = Path.rename
        error = OSError(errno.EIO, "synthetic promotion failure")
        moves = []

        def rename(path, target):
            moves.append((path, Path(target)))
            if path.name.startswith(".work-"):
                self.assertEqual(stat.S_IMODE(path.lstat().st_mode), 0o755)
                self.assertEqual((path / self.sheet.name).read_bytes(), self.raw)
                self.assertEqual(self.snapshot(self.backup()), self.before)
                self.assertEqual(build.verify_files(path / "files", self.spec, self.manifest["files"]), [])
                self.assertFalse(self.folder.exists())
                raise error
            return native(path, target)

        with mock.patch.object(Path, "rename", new=rename):
            with self.assertRaises(OSError) as caught:
                self.make(self.data)
        self.assertIs(caught.exception, error)
        self.assertEqual(self.snapshot(self.folder), self.before)
        self.assertEqual(self.latest.read_text(), self.folder.name)
        self.assertEqual(len(moves), 3)
        self.assertEqual(moves[-1], (moves[0][1], self.folder))
        self.clean()

    def test_stage_chmod_failure_does_not_move_prior(self):
        native = Path.chmod
        error = OSError(errno.EIO, "synthetic chmod failure")
        calls = []

        def chmod(path, mode):
            if path.name.startswith(".work-"):
                calls.append(path)
                self.assertEqual(mode, 0o755)
                self.assertEqual(self.snapshot(self.folder), self.before)
                raise error
            return native(path, mode)

        with mock.patch.object(Path, "chmod", new=chmod):
            with self.assertRaises(OSError) as caught:
                self.make(self.data)
        self.assertIs(caught.exception, error)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.snapshot(self.folder), self.before)
        self.assertEqual(self.latest.read_text(), self.folder.name)
        self.clean()

    def test_competing_destination_retains_prior_recovery(self):
        native = Path.rename

        def rename(path, target):
            if path.name.startswith(".work-"):
                Path(target).mkdir()
                raise OSError(errno.EIO, "synthetic promotion failure")
            return native(path, target)

        with mock.patch.object(Path, "rename", new=rename):
            with self.assertRaises(OSError) as caught:
                self.make(self.data)
        prior = self.backup()
        self.assertIn(str(prior), str(caught.exception))
        self.assertEqual(self.snapshot(prior), self.before)
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertEqual(self.latest.read_text(), self.folder.name)
        self.assertFalse(list(self.folder.parent.glob(".work-*")))

    def test_alternate_latest_stays_on_partial_cleanup_failure(self):
        other = copy.deepcopy(self.data)
        other["title"] += " B"
        second, unused = self.make(other)
        old_second = self.snapshot(second)
        self.assertEqual(self.latest.read_text(), second.name)
        native = shutil.rmtree

        def cleanup(path, *args, **kwargs):
            path = Path(path)
            if path.name.startswith(".previous-build-"):
                self.assertEqual(self.snapshot(path / self.folder.name), self.before)
                self.assertEqual(build.verify_files(self.folder / "files", self.spec, self.manifest["files"]), [])
                (path / self.folder.name / self.sheet.name).unlink()
                raise OSError(errno.EIO, "synthetic backup cleanup failure")
            return native(path, *args, **kwargs)

        with mock.patch.object(shutil, "rmtree", new=cleanup):
            with self.assertRaises(OSError) as caught:
                self.make(self.data)
        prior = self.backup()
        self.assertIn(str(prior), str(caught.exception))
        self.assertEqual(self.snapshot(prior), {k:v for k,v in self.before.items() if k != self.sheet.name})
        self.assertEqual(self.sheet.read_bytes(), self.raw)
        self.assertEqual(build.verify_files(self.folder / "files", self.spec, self.manifest["files"]), [])
        self.assertEqual(self.latest.read_text(), second.name)
        self.assertEqual(self.snapshot(second), old_second)
        self.assertFalse(list(self.folder.parent.glob(".work-*")))

    def test_success_keeps_same_digest_sheet_and_changed_digest_separate(self):
        folder, manifest = self.make(self.data)
        self.assertEqual(folder, self.folder)
        self.assertEqual(manifest, self.manifest)
        self.assertEqual(self.sheet.read_bytes(), self.raw)
        self.assertEqual(stat.S_IMODE(self.sheet.lstat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(folder.lstat().st_mode), 0o755)
        self.clean()
        old = self.snapshot(folder)
        other = copy.deepcopy(self.data)
        other["title"] += " B"
        second, changed = self.make(other)
        self.assertNotEqual(changed["hash"], manifest["hash"])
        self.assertNotEqual(second, folder)
        self.assertFalse((second / self.sheet.name).exists())
        self.assertEqual(self.snapshot(folder), old)
        self.assertEqual(self.latest.read_text(), second.name)
        self.clean()
