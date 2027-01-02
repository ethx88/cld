"""Historical manifest ambiguity stops before any face or review read."""
import contextlib
import copy
import hashlib
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pcal
from printcal import art, build, dates, package, review, setfile, status

FINDING = "manifest: duplicate JSON field"

def sha(b):
    return hashlib.sha256(b).hexdigest()

def add_member(doc, encoded_key, value):
    return "{" + encoded_key + ":" + json.dumps(value) + "," + doc[1:]

class AgentManifestDuplicates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.raw = {"id": "qa-manifest-duplicate", "written_by": "synthetic"}
        self.path.write_text(json.dumps(self.raw))
        self.record = self.path.with_suffix(".review.json")
        effective = {**self.raw, "year": 2027, "start_month": 1, "week_start": "sunday",
                     "holidays": ["us"], "events": [], "back": {}, "theme": {
                         "paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                         "rule": "#8C918C", "holiday": "#8A3B12"}}
        parent = self.root / "build/qa-manifest-duplicate-2027-01"
        self.versions = {}
        for variant in ("A", "B"):
            faces = {"cover.png": b"opaque synthetic cover " + variant.encode(),
                     "january.png": b"opaque synthetic month"}
            hashes = {name: sha(data) for name, data in faces.items()}
            digest = sha(json.dumps([hashes, effective], sort_keys=True).encode())
            folder = parent / digest[:12]
            (folder / "files").mkdir(parents=True)
            for name, content in faces.items():
                (folder / "files" / name).write_bytes(content)
            manifest = {"id": self.raw["id"], "year": 2027, "start_month": 1, "hash": digest, "files": hashes,
                        "pages": {"cover": {"role": "cover"}, "january": {"role": "month"}}}
            (folder / "manifest.json").write_text(json.dumps(manifest))
            self.versions[variant] = digest, folder, manifest
        self.digest, self.a, self.manifest = self.versions["A"]
        self.other, self.b, _ = self.versions["B"]
        self.manifest_path = self.a / "manifest.json"
        self.doc = json.dumps(self.manifest)
        self.latest = parent / "latest"
        self.latest.write_text(self.digest[:12])
        self.record.write_text(json.dumps({"hash": self.digest, "note": "synthetic record"}))

    def snapshot(self):
        out = {}
        for path in self.root.rglob("*"):
            mode = path.lstat().st_mode
            out[path.relative_to(self.root).as_posix()] = (mode, path.read_bytes() if stat.S_ISREG(mode) else None)
        return out

    def run_status(self, digest=None):
        args = ["status", str(self.path), "--json"]
        if digest is not None:
            args += ["--digest", digest]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(status, "ROOT", self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pcal.main(args)
        text = out.getvalue()
        self.assertTrue(text.isascii() and text.count("\n") == 1)
        self.assertEqual(err.getvalue(), "")
        return rc, json.loads(text), text

    def invalid(self, digest, finding):
        allowed = {self.path, self.manifest_path}
        if digest is None:
            allowed.add(self.latest)
        old_open = Path.open
        opened = []
        def open_read(path, *args, **kwargs):
            self.assertIn(path, allowed)
            mode = kwargs.get("mode", args[0] if args else "r")
            self.assertFalse(any(c in mode for c in "wax+"))
            opened.append(path)
            return old_open(path, *args, **kwargs)
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(Path, "open", open_read))
            stack.enter_context(mock.patch.object(Path, "iterdir", side_effect=AssertionError("no scan")))
            blocked = [stack.enter_context(mock.patch.object(owner, method, side_effect=AssertionError("no action")))
                       for owner, method in ((status, "_verify_faces"), (status, "_review_hash"),
                            (setfile, "load_set"), (setfile, "load_template"), (dates, "load_holidays"),
                            (art, "picture"), (build, "build"), (review, "stored"), (package, "package"))]
            rc, report, text = self.run_status(digest)
            for spy in blocked:
                spy.assert_not_called()
        self.assertEqual((rc, report["status"], report["ok"]), (1, "error", False))
        self.assertEqual(report["artifact"], {"state": "invalid", "folder": self.a.relative_to(self.root).as_posix(),
                         "digest": None, "declared_files": None, "matched_files": None, "errors": [finding]})
        self.assertEqual(report["metadata_match"], "not_checked")
        self.assertEqual(report["review_hash"], {"state": "not_checked", "digest": None, "errors": []})
        self.assertEqual([report[k] for k in ("input_freshness", "approval", "package_status")], ["not_checked"] * 3)
        self.assertNotIn("PRIVATE_QA_MEMBER", text)
        self.assertNotIn("PRIVATE_QA_VALUE", text)
        expected = [self.path] + ([self.latest] if digest is None else [])
        if self.manifest_path.exists():
            expected.append(self.manifest_path)
        self.assertEqual(opened, expected)

    def test_root_nested_escaped_conflicts_and_ignored_fields_both_routes(self):
        hashes = self.manifest["files"]
        samples = (
            add_member(self.doc, '"hash"', self.digest),
            add_member(self.doc, r'"\u0068ash"', "0" * 64),
            add_member(self.doc, '"id"', self.raw["id"]),
            self.doc.replace(json.dumps(hashes), add_member(json.dumps(hashes), '"cover.png"', hashes["cover.png"])),
            self.doc.replace(json.dumps(hashes), add_member(json.dumps(hashes), '"cover.png"', "0" * 64)),
            self.doc[:-1] + ',"qa":[{"PRIVATE_QA_MEMBER":"PRIVATE_QA_VALUE","PRIVATE_QA_MEMBER":"PRIVATE_QA_VALUE"}]}',
        )
        for data in samples:
            self.manifest_path.write_text(data)
            before = self.snapshot()
            for digest in (None, self.digest):
                with self.subTest(data=data, digest=digest):
                    self.invalid(digest, FINDING)
                    self.assertEqual(self.snapshot(), before)

    def test_malformed_read_and_nonobject_priority_preserved(self):
        dup = add_member(self.doc, '"hash"', self.digest)
        cases = ((b"{ bad json", "read"), ((dup + " trailing").encode(), "read"),
                 (b"\xff", "read"), (b"[]", "manifest: must be an object"),
                 (("[" + dup + "]").encode(), "manifest: must be an object"))
        for content, finding in cases:
            self.manifest_path.write_bytes(content)
            before = self.snapshot()
            if finding == "read":
                finding = "status: cannot read JSON from " + self.manifest_path.relative_to(self.root).as_posix()
            for digest in (None, self.digest):
                self.invalid(digest, finding)
                self.assertEqual(self.snapshot(), before)
        self.manifest_path.unlink()
        before = self.snapshot()
        self.invalid(None, "artifact: latest build manifest is missing")
        self.invalid(self.digest, "artifact: selected build manifest is missing")
        self.assertEqual(self.snapshot(), before)

    def test_unique_reordered_legacy_constants_and_other_json_readers_unchanged(self):
        baseline = self.run_status(None)[1]
        self.assertTrue(baseline["ok"])
        unique = (json.dumps(self.manifest, indent=4, sort_keys=True),
                  json.dumps(dict(reversed(list(self.manifest.items())))),
                  json.dumps({**self.manifest, "Hash": "distinct"}),
                  self.doc[:-1] + ',"ignored":NaN}')
        for text in unique:
            self.manifest_path.write_text(text)
            before = self.snapshot()
            for digest in (None, self.digest):
                self.assertEqual(self.run_status(digest)[:2], (0, baseline))
                self.assertEqual(self.snapshot(), before)
        self.path.write_text(add_member(json.dumps(self.raw), '"written_by"', "earlier ignored"))
        self.record.write_text(add_member(json.dumps({"hash": self.digest, "note": "synthetic record"}), '"hash"', "short ignored"))
        before = self.snapshot()
        self.assertEqual(self.run_status(None)[:2], (0, baseline))
        self.assertEqual(self.run_status(self.digest)[:2], (0, baseline))
        self.assertEqual(self.snapshot(), before)

    def test_selected_duplicate_never_falls_back_to_valid_latest(self):
        self.manifest_path.write_text(add_member(self.doc, '"files"', self.manifest["files"]))
        self.latest.write_text(self.other[:12])
        before = self.snapshot()
        self.invalid(self.digest, FINDING)
        rc, report, _ = self.run_status(None)
        self.assertEqual((rc, report["artifact"]["digest"], report["review_hash"]["state"]),
                         (0, self.other, "mismatch"))
        self.assertEqual(self.snapshot(), before)
