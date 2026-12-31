"""Read-only local catalog, separate from project check/readiness and write commands."""
import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pcal
from printcal import ROOT, Problem, setfile


FIELDS = {"schema_version", "command", "scope", "status", "ok", "entries", "errors"}


class AgentCatalog(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(ROOT / "pcal.py"), *args],
                              cwd=ROOT, capture_output=True, timeout=90)

    def report(self, output, status, ok):
        self.assertEqual(output.count("\n"), 1)
        self.assertTrue(output.endswith("\n") and output.isascii())
        report = json.loads(output)
        self.assertEqual(set(report), FIELDS)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["command"], "catalog")
        self.assertEqual(report["scope"], "local_config")
        self.assertEqual(report["status"], status)
        self.assertIs(report["ok"], ok)
        return report

    def run_local(self, root):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(setfile, "ROOT", root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pcal.catalog_json()
        return rc, out.getvalue(), err.getvalue()

    def test_real_local_catalog_and_parser(self):
        first, second = self.cli("catalog", "--json"), self.cli("catalog", "--json")
        self.assertEqual((first.returncode, second.returncode, first.stderr, second.stderr), (0, 0, b"", b""))
        self.assertEqual(first.stdout, second.stdout)
        report = self.report(first.stdout.decode("ascii"), "ok", True)
        rows = report["entries"]
        self.assertEqual(report["errors"], [])
        self.assertEqual([(r["printer"], r["template"], r["size"], r["spec"]["canvas_px"], r["spec"]["file_count"])
                          for r in rows], [
            ("dreamship", "desk-calendar", "10x5", [3075, 1575], 14),
            ("dreamship", "wall-calendar", "11x8.5", [3375, 2625], 26),
            ("dreamship", "wall-calendar", "12x12", [3675, 3675], 26),
            ("dreamship", "wall-calendar", "14x11.5", [4275, 3525], 26),
            ("dreamship", "wall-calendar-11x17", "11x17", [3375, 5175], 14),
            ("printify", "1368", "11x8.5", [3375, 2625], 26),
        ])
        self.assertTrue(all(r["status"] == "valid" and r["errors"] == [] for r in rows))
        self.assertEqual([p["id"] for p in rows[-1]["spec"]["providers"]], ["28", "440", "94", "99"])
        for args in (("catalog",), ("catalog", "--json", "extra")):
            result = self.cli(*args)
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertIn(b"usage:", result.stderr)

    def test_local_mixed_errors_and_no_recursive_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            printer = root / "data/printers/dreamship"
            standard = root / "data/standards/dreamship"
            printer.mkdir(parents=True)
            standard.mkdir(parents=True)
            source = ROOT / "data/printers/dreamship"
            base = json.loads((source / "desk-calendar.json").read_text())
            std = (ROOT / "data/standards/dreamship/desk-calendar.json").read_bytes()
            (printer / "printer.json").write_bytes((source / "printer.json").read_bytes())
            valid = copy.deepcopy(base)
            valid["sizes"]["10x5"].update(format="jpg", max_bytes=1234)
            valid["providers"] = {"z": {"name": "Other", "sizes": ["other"]},
                                  "a": {"name": "Match", "sizes": ["10x5"]}}
            (printer / "valid.json").write_text(json.dumps(valid))
            (standard / "valid.json").write_bytes(std)
            (printer / "missing-standard.json").write_text(json.dumps(base))
            (printer / "bad.json").write_text("[]")
            (printer / "nested").mkdir()
            (printer / "nested/ignored.json").write_text("not a direct template")
            before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
            rc, out, err = self.run_local(root)
            self.assertEqual((rc, err), (1, ""))
            report = self.report(out, "error", False)
            rows = report["entries"]
            self.assertEqual([(r["template"], r["size"], r["status"]) for r in rows],
                             [("bad", None, "blocked"), ("missing-standard", "10x5", "blocked"),
                              ("valid", "10x5", "valid")])
            self.assertEqual(report["errors"], [])
            self.assertIsNone(rows[0]["spec"])
            self.assertEqual(rows[0]["errors"], ["data/printers/dreamship/bad.json: must be a JSON object"])
            self.assertIsNone(rows[1]["spec"])
            self.assertEqual(rows[1]["errors"], ["standard: no data/standards/dreamship/missing-standard.json; record the printer's measured template there first"])
            self.assertEqual(rows[2]["spec"]["format"], "jpg")
            self.assertEqual(rows[2]["spec"]["max_bytes"], 1234)
            self.assertEqual(rows[2]["spec"]["providers"], [{"id": "a", "name": "Match"}])
            self.assertEqual({str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}, before)

            # Catalog discovery must never open a directory, FIFO or symlink
            # just because the discovered pathname ends in .json.
            unsafe = [printer / "directory.json"]
            unsafe[0].mkdir()
            if hasattr(os, "mkfifo"):
                fifo = printer / "fifo.json"
                os.mkfifo(fifo)
                unsafe.append(fifo)
            outside = root / "outside-sentinel.json"
            sentinel = b"outside sentinel: never load or alter"
            outside.write_bytes(sentinel)
            alias = printer / "alias.json"
            try:
                alias.symlink_to(outside)
            except (OSError, NotImplementedError):
                alias = None
            if alias is not None:
                unsafe.append(alias)
            with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                rc, out, err = self.run_local(root)
            self.assertEqual((rc, err), (1, ""))
            rows = {r["template"]: r for r in self.report(out, "error", False)["entries"]}
            for path in unsafe:
                self.assertEqual(rows[path.stem], {"printer": "dreamship", "template": path.stem,
                                 "size": None, "status": "blocked", "spec": None,
                                 "errors": [f"catalog: unsafe local path {path.relative_to(root).as_posix()}; expected regular file (no symlinks)"]})
            opened = {call.args[0] for call in reader.call_args_list}
            self.assertTrue(opened.isdisjoint(unsafe + [outside]))
            self.assertEqual(outside.read_bytes(), sentinel)
            self.assertEqual(rows["valid"]["status"], "valid")

            # A safe template is not permission to follow its printer or
            # standard dependency outside the local snapshot.
            if alias is not None:
                record = printer / "printer.json"
                record_bytes = record.read_bytes()
                record.unlink()
                record.symlink_to(outside)
                with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                    rc, out, err = self.run_local(root)
                self.assertEqual((rc, err), (1, ""))
                rows = {r["template"]: r for r in self.report(out, "error", False)["entries"]}
                self.assertIn("catalog: unsafe local path data/printers/dreamship/printer.json", rows["valid"]["errors"][0])
                self.assertNotIn(record, {call.args[0] for call in reader.call_args_list})
                record.unlink()
                record.write_bytes(record_bytes)

                standard_file = standard / "valid.json"
                standard_file.unlink()
                standard_file.symlink_to(outside)
                with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                    rc, out, err = self.run_local(root)
                self.assertEqual((rc, err), (1, ""))
                rows = {r["template"]: r for r in self.report(out, "error", False)["entries"]}
                self.assertIn("catalog: unsafe local path data/standards/dreamship/valid.json", rows["valid"]["errors"][0])
                self.assertNotIn(standard_file, {call.args[0] for call in reader.call_args_list})
                standard_file.unlink()
                standard_file.write_bytes(std)
                # Ancestor symlinks are blocked before checking/reading a child.
                real_standard = standard.with_name("real-dreamship")
                standard.rename(real_standard)
                standard.symlink_to(real_standard, target_is_directory=True)
                with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                    rc, out, err = self.run_local(root)
                self.assertEqual((rc, err), (1, ""))
                rows = {r["template"]: r for r in self.report(out, "error", False)["entries"]}
                self.assertEqual(rows["valid"]["errors"],
                                 ["catalog: unsafe local path data/standards/dreamship; expected directory (no symlinks)"])
                self.assertFalse(any(call.args[0].is_relative_to(standard) for call in reader.call_args_list))
                standard.unlink()
                real_standard.rename(standard)
                standards = standard.parent
                real_standards = standards.with_name("real-standards")
                standards.rename(real_standards)
                standards.symlink_to(real_standards, target_is_directory=True)
                with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                    rc, out, err = self.run_local(root)
                self.assertEqual((rc, err), (1, ""))
                rows = {r["template"]: r for r in self.report(out, "error", False)["entries"]}
                self.assertEqual(rows["valid"]["errors"],
                                 ["catalog: unsafe local path data/standards; expected directory (no symlinks)"])
                self.assertFalse(any(call.args[0].is_relative_to(standards) for call in reader.call_args_list))
                standards.unlink()
                real_standards.rename(standards)
                self.assertEqual(outside.read_bytes(), sentinel)
                self.assertTrue(alias.is_symlink())

    def test_empty_missing_catalog_and_ascii_known_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for exists in (False, True):
                if exists:
                    (root / "data/printers").mkdir(parents=True)
                rc, out, err = self.run_local(root)
                self.assertEqual((rc, err), (1, ""))
                report = self.report(out, "error", False)
                self.assertEqual(report["entries"], [])
                self.assertEqual(report["errors"], ["catalog: no local template files found under data/printers"])

            # The catalog root or an immediate printer folder must not be
            # traversed if it is a symlink; no outside JSON even enumerated.
            catalog_root = root / "data/printers"
            outside = root / "outside-folder"
            outside.mkdir()
            sentinel = outside / "do-not-read.json"
            sentinel.write_bytes(b"not a local template")
            catalog_root.rmdir()
            try:
                catalog_root.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                catalog_root.mkdir()
            else:
                with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                    rc, out, err = self.run_local(root)
                self.assertEqual((rc, err), (1, ""))
                self.assertEqual(self.report(out, "error", False)["errors"],
                                 ["catalog: unsafe local path data/printers; expected directory (no symlinks)"])
                reader.assert_not_called()
                catalog_root.unlink()
                catalog_root.mkdir()
                printer_dir = catalog_root / "linked"
                printer_dir.symlink_to(outside, target_is_directory=True)
                with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                    rc, out, err = self.run_local(root)
                self.assertEqual((rc, err), (1, ""))
                self.assertEqual(self.report(out, "error", False)["errors"],
                                 ["catalog: unsafe local path data/printers/linked; expected directory (no symlinks)"])
                reader.assert_not_called()
                printer_dir.unlink()
                catalog_root.rmdir()
                data = catalog_root.parent
                data.rmdir()
                data.symlink_to(outside, target_is_directory=True)
                with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                    rc, out, err = self.run_local(root)
                self.assertEqual((rc, err), (1, ""))
                self.assertEqual(self.report(out, "error", False)["errors"],
                                 ["catalog: unsafe local path data; expected directory (no symlinks)"])
                reader.assert_not_called()
                self.assertEqual(sentinel.read_bytes(), b"not a local template")
        message = "Lỗi thử\u2028\ud800"
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(setfile, "catalog_entries", side_effect=Problem(message)), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(pcal.catalog_json(), 1)
        self.assertEqual(self.report(out.getvalue(), "error", False)["errors"], [message])
        self.assertEqual(err.getvalue(), "")

    def test_unexpected_late_error_has_no_partial_success(self):
        first = setfile.load_template("dreamship", "desk-calendar", "10x5")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(setfile, "load_template", side_effect=[first, RuntimeError("synthetic-private-detail")]) as load, \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(pcal.catalog_json(), 1)
        self.assertEqual(load.call_count, 2)
        report = self.report(out.getvalue(), "internal_error", False)
        self.assertIsNone(report["entries"])
        self.assertEqual(report["errors"], ["Unexpected catalog failure; see stderr."])
        self.assertNotIn("synthetic-private-detail", out.getvalue())
        self.assertIn("synthetic-private-detail", err.getvalue())
        self.assertIn("Traceback", err.getvalue())
