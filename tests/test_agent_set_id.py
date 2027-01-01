"""Set identity has the same whole-string rule at the creation/load boundary."""
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pcal
from printcal import ROOT, Problem, art, build, package, review, setfile, status
from printcal.handoff import verify_upload

ERROR = "id: lowercase letters, digits and '-' only"
NEW_ERROR = "new: need an unused id of lowercase letters, digits and '-'"


class AgentSetID(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "sets").mkdir()
        self.path = self.root / "sets/fixture.json"
        self.raw = json.loads((ROOT / "sets/dreamship-desk-2027.json").read_text())
        self.sheet = self.root / "completed.json"
        self.sheet.write_bytes(b"synthetic prior sheet")
        self.record = self.path.with_suffix(".review.json")
        self.record.write_bytes(b"synthetic prior record")

    def save(self, value):
        self.path.write_text(json.dumps(value))
        return self.path.read_bytes()

    def call(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pcal.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_load_set_type_fullmatch_and_existing_diagnostics(self):
        for bad in ("alpha\n", "alpha\n\n", "\nalpha", "al\npha", "alpha\r\n",
                    " alpha", "alpha ", "", "A", "a_b", "-", "a/b", "lịch",
                    None, True, 42, 1.5, ["alpha"], {"id": "alpha"}):
            with self.subTest(bad=repr(bad)):
                before = self.save({**self.raw, "id": bad})
                with mock.patch.object(setfile, "load_template") as template:
                    with self.assertRaises(Problem) as problem:
                        setfile.load_set(self.path)
                    self.assertEqual(problem.exception.items, [ERROR])
                    template.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)
        # Preserve aggregation instead of replacing the existing field collection.
        before = self.save({**self.raw, "id": None, "year": 1800, "start_month": 0})
        with self.assertRaises(Problem) as problem:
            setfile.load_set(self.path)
        self.assertEqual(problem.exception.items, [ERROR, "year: integer 1900..2200",
                                                  "start_month: integer 1..12"])
        self.assertEqual(self.path.read_bytes(), before)

    def test_valid_ids_defaults_override_and_marker_digest(self):
        theme = {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50",
                 "rule": "#8C918C", "holiday": "#8A3B12"}
        marker = {"cover.png": hashlib.sha256(b"opaque QA marker").hexdigest()}
        for name in ("alpha", "9", "7-leading", "tail-", "a--b", "a0"):
            with self.subTest(name=name):
                raw = {**self.raw, "id": name}
                before = self.save(raw)
                data, _, _, base = setfile.load_set(self.path)
                self.assertEqual(data, {**raw, "theme": theme})
                self.assertEqual(base, self.path.parent)
                self.assertEqual(self.path.read_bytes(), before)
                expected = {**raw, "year": 2028, "start_month": 7, "theme": theme}
                actual, _, _, _ = setfile.load_set(self.path, 2028, 7)
                self.assertEqual(actual, expected)
                self.assertEqual(hashlib.sha256(json.dumps([marker, actual], sort_keys=True).encode()).hexdigest(),
                                 hashlib.sha256(json.dumps([marker, expected], sort_keys=True).encode()).hexdigest())
                self.assertEqual(f"{actual['id']}-{actual['year']}-{actual['start_month']:02d}", f"{name}-2028-07")
                self.assertEqual(self.path.read_bytes(), before)
        raw = {k: v for k, v in self.raw.items() if k not in ("year", "start_month")}
        before = self.save({**raw, "id": "default-1"})
        data, _, _, _ = setfile.load_set(self.path)
        self.assertEqual((data["id"], data["year"], data["start_month"]), ("default-1", 2027, 1))
        self.assertEqual(self.path.read_bytes(), before)

    def test_actual_legacy_new_rejects_lf_without_overwrite_and_stdout_unchanged(self):
        existing = self.root / "sets/alpha.json"
        existing.write_bytes(b"synthetic previous file")
        with mock.patch.object(pcal, "ROOT", self.root):
            for name in ("alpha\n", "alpha", " alpha", "", "a/b"):
                rc, out, err = self.call(["new", "--", name])
                self.assertEqual((rc, out, err), (1, "", "ERROR: " + NEW_ERROR + "\n"))
                self.assertEqual(existing.read_bytes(), b"synthetic previous file")
                self.assertEqual(set((self.root / "sets").iterdir()), {existing, self.record})
                self.assertEqual(self.record.read_bytes(), b"synthetic prior record")
            for name in ("7-leading", "tail-"):
                path = self.root / "sets" / (name + ".json")
                self.assertEqual(self.call(["new", "--", name]), (0, str(path) + "\n", ""))
                saved = path.read_bytes()
                self.assertEqual(saved, json.dumps(pcal.starter(name), indent=1).encode())
                self.assertEqual(self.call(["new", "--", name]), (1, "", "ERROR: " + NEW_ERROR + "\n"))
                self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(self.record.read_bytes(), b"synthetic prior record")
            before = {p: p.read_bytes() for p in (self.root / "sets").iterdir()}
            for name, expected in (("alpha\n", 1), ("alpha", 0), ("tail-", 0)):
                rc, out, err = self.call(["new", "--stdout", "--printer", "dreamship",
                                         "--template", "desk-calendar", "--size", "10x5", "--", name])
                self.assertEqual(rc, expected)
                if expected:
                    self.assertEqual((out, err), ("", "ERROR: new: id must use lowercase letters, digits and '-'\n"))
                else:
                    self.assertEqual((json.loads(out)["id"], err), (name, ""))
                self.assertEqual({p: p.read_bytes() for p in (self.root / "sets").iterdir()}, before)
                self.assertEqual(self.record.read_bytes(), b"synthetic prior record")

    def test_parser_actions_and_existing_readers_do_not_use_invalid_id(self):
        actions = [(art, "picture"), (build, "check"), (build, "check_layout"), (build, "build"),
                   (package, "package"), (review, "record"), (pcal, "write_blank_review")]
        for name in ("alpha\n", None, 42, True, ["alpha"], {"id": "alpha"}):
            before = self.save({**self.raw, "id": name})
            for cmd, opts in (("check", []), ("check", ["--date-span"]), ("build", []),
                              ("review", []), ("verdict", [str(self.sheet)]), ("package", []),
                              ("package", ["--draft"])):
                for machine in (False, True):
                    if not machine and opts == ["--date-span"]:
                        continue
                    argv = [cmd, str(self.path), *opts] + (["--json"] if machine else [])
                    with self.subTest(name=repr(name), argv=argv), contextlib.ExitStack() as stack:
                        blocked = [stack.enter_context(mock.patch.object(owner, method,
                                   side_effect=AssertionError("invalid ID must stop before action")))
                                   for owner, method in actions]
                        rc, out, err = self.call(argv)
                        self.assertEqual(rc, 1)
                        for spy in blocked:
                            spy.assert_not_called()
                    if machine:
                        p = json.loads(out)
                        self.assertEqual((p["status"], p["ok"], p["errors"], err), ("error", False, [ERROR], ""))
                        self.assertIsNone(p["project"])
                        self.assertIs(p["review_checked"], False)
                    else:
                        self.assertEqual((out, err), ("", "ERROR: " + ERROR + "\n"))
            with mock.patch.object(status, "ROOT", self.root), mock.patch.object(status, "_manifest") as manifest:
                rc, out, err = self.call(["status", str(self.path), "--json"])
                self.assertEqual((rc, json.loads(out)["errors"], err), (1, [ERROR], ""))
                manifest.assert_not_called()
            receipt = {"schema_version": 1, "command": "package", "status": "ok", "ok": True,
                       "mode": "draft", "approval": "not_checked", "errors": [],
                       "review_checked": False, "package_status": "draft_not_for_sale",
                       "project": {"id": name, "year": 2027, "start_month": 1, "printer": "dreamship",
                                   "template": "desk-calendar", "size": "10x5"}, "package": {}}
            with mock.patch.object(Path, "open", side_effect=AssertionError("no open")) as opened, \
                 mock.patch.object(Path, "iterdir", side_effect=AssertionError("no list")) as listed:
                with self.assertRaises(Problem) as problem:
                    verify_upload(receipt, b"", root=self.root)
                self.assertEqual(problem.exception.items, ["handoff: invalid receipt project"])
                opened.assert_not_called()
                listed.assert_not_called()
            self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.record.read_bytes(), b"synthetic prior record")
        self.assertEqual(self.sheet.read_bytes(), b"synthetic prior sheet")
        self.assertEqual(pcal._safe_package_errors([ERROR, ERROR + " PRIVATE_QA", "id: PRIVATE_QA"], None),
                         [ERROR, "package: local check or gate failed", "package: local check or gate failed"])
