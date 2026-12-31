"""Explicit local stdout starter, with unchanged legacy writing and approval gates."""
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
from unittest import mock

import pcal
from printcal import ROOT, Problem, build, package, review, setfile


class AgentStarter(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(ROOT / "pcal.py"), *args],
                              cwd=ROOT, capture_output=True, timeout=120)

    def stdout_args(self, set_id, printer="dreamship", template="desk-calendar", size="10x5", provider=None):
        args = ["new", set_id, "--stdout", "--printer", printer, "--template", template, "--size", size]
        if provider is not None:
            args += ["--provider", provider]
        return args

    def main(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = pcal.main(args)
            except SystemExit as exit:
                rc = exit.code
        return rc, out.getvalue(), err.getvalue()

    def test_legacy_new_exact_bytes_and_existing_file_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sets").mkdir()
            path = root / "sets/qa-legacy-starter.json"
            with mock.patch.object(pcal, "ROOT", root):
                rc, out, err = self.main(["new", "qa-legacy-starter"])
                self.assertEqual((rc, out, err), (0, str(path) + "\n", ""))
                original = path.read_bytes()
                self.assertEqual(len(original), 1313)
                self.assertEqual(hashlib.sha256(original).hexdigest(),
                                 "dc32f8ae2a46b4f48f4e819ebbb2a2508ab357acaa08f3e6a0b5082640a62c55")
                self.assertFalse(original.endswith(b"\n"))
                for set_id in ("qa-legacy-starter", "bad id"):
                    rc, out, err = self.main(["new", set_id])
                    self.assertEqual((rc, out, err),
                                     (1, "", "ERROR: new: need an unused id of lowercase letters, digits and '-'\n"))
                    self.assertEqual(path.read_bytes(), original)
                self.assertEqual(list((root / "sets").iterdir()), [path])

    def test_stdout_exact_local_tuple_and_no_implicit_provider_or_write(self):
        existing = ROOT / "sets/dreamship-desk-2027.json"
        existing_bytes = existing.read_bytes()
        names = sorted(p.name for p in (ROOT / "sets").iterdir())
        cases = [
            ("dreamship-desk-2027", "dreamship", "desk-calendar", "10x5", None),
            ("qa-new-printify-provider", "printify", "1368", "11x8.5", "28"),
            ("qa-new-printify-omitted", "printify", "1368", "11x8.5", None),
        ]
        for set_id, printer, template, size, provider in cases:
            with self.subTest(printer=printer, provider=provider):
                result = self.cli(*self.stdout_args(set_id, printer, template, size, provider))
                self.assertEqual((result.returncode, result.stderr), (0, b""))
                self.assertTrue(result.stdout.isascii() and result.stdout.endswith(b"\n"))
                self.assertEqual(result.stdout.count(b"\n"), 1)
                data = json.loads(result.stdout)
                expected = pcal.starter(set_id)
                expected.update(printer=printer, template=template, size=size)
                if provider is None:
                    del expected["provider"]
                else:
                    expected["provider"] = provider
                self.assertEqual(data, expected)
                self.assertEqual(result.stdout, (json.dumps(expected, ensure_ascii=True) + "\n").encode())
                self.assertEqual(result.stdout, self.cli(*self.stdout_args(set_id, printer, template, size, provider)).stdout)
                self.assertEqual(existing.read_bytes(), existing_bytes)
                self.assertEqual(sorted(p.name for p in (ROOT / "sets").iterdir()), names)

    def test_parser_and_selected_validation_never_fall_back(self):
        failures = [
            (self.stdout_args("bad id"), 1, "new: id must use lowercase letters, digits and '-'"),
            (self.stdout_args("qa", printer="dreamship\n"), 1, "printer: no data/printers/"),
            (self.stdout_args("qa", printer="../outside"), 1, "printer: no data/printers/../outside/printer.json"),
            (self.stdout_args("qa", template="printer"), 1, "template: no data/printers/dreamship/printer.json"),
            (self.stdout_args("qa", template="../outside"), 1, "template: no data/printers/dreamship/../outside.json"),
            (self.stdout_args("qa", size="99x99"), 1, "size: template desk-calendar"),
            (self.stdout_args("qa", provider="99"), 1, "provider: '99' does not offer 10x5"),
            (self.stdout_args("qa", "printify", "1368", "11x8.5", ""), 1, "provider: '' does not offer 11x8.5"),
            (["new", "qa", "--stdout", "--printer", "dreamship"], 2, "--stdout requires --printer, --template and --size"),
            (["new", "qa", "--provider", "28"], 2, "require --stdout"),
            (["new", "qa", "--printer", "dreamship", "--template", "desk-calendar", "--size", "10x5"], 2, "require --stdout"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sets").mkdir()
            with mock.patch.object(pcal, "ROOT", root):
                for args, code, message in failures:
                    with self.subTest(args=args):
                        rc, out, err = self.main(args)
                        self.assertEqual((rc, out), (code, ""))
                        self.assertIn(message, err)
                        self.assertEqual(list((root / "sets").iterdir()), [])

    def test_selected_only_safe_paths_and_no_hidden_checks_or_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            printer = root / "data/printers/dreamship"
            standard = root / "data/standards/dreamship"
            printer.mkdir(parents=True)
            standard.mkdir(parents=True)
            (root / "sets").mkdir()
            for name in ("printer.json", "desk-calendar.json"):
                (printer / name).write_bytes((ROOT / "data/printers/dreamship" / name).read_bytes())
            standard_file = standard / "desk-calendar.json"
            standard_file.write_bytes((ROOT / "data/standards/dreamship/desk-calendar.json").read_bytes())
            sentinel = root / "outside"
            sentinel.mkdir()
            private = sentinel / "never-open.json"
            private.write_bytes(b"synthetic sentinel")
            unrelated = root / "data/printers/qa-unrelated"
            try:
                unrelated.symlink_to(sentinel, target_is_directory=True)
            except (OSError, NotImplementedError):
                unrelated = None
            with mock.patch.object(pcal, "ROOT", root), mock.patch.object(setfile, "ROOT", root):
                with contextlib.ExitStack() as stack:
                    blocked = [stack.enter_context(mock.patch.object(module, method,
                               side_effect=AssertionError("unexpected hidden work")))
                               for module, method in ((setfile, "catalog_entries"), (setfile, "load_set"),
                                                      (build, "check"), (build, "check_layout"), (build, "build"),
                                                      (review, "problems"), (review, "stored"), (package, "package"))]
                    with mock.patch.object(setfile, "_read", wraps=setfile._read) as reader:
                        rc, out, err = self.main(self.stdout_args("qa"))
                    self.assertEqual((rc, err), (0, ""))
                    self.assertNotIn("provider", json.loads(out))
                    self.assertEqual({call.args[0] for call in reader.call_args_list},
                                     {printer / "printer.json", printer / "desk-calendar.json", standard_file})
                    for call in blocked:
                        call.assert_not_called()
                self.assertEqual(list((root / "sets").iterdir()), [])

                # Explicit blank/whitespace provider is not a choice, even
                # when such a key is present in a local synthetic config.
                selected_template = printer / "desk-calendar.json"
                original_template = selected_template.read_bytes()
                local = json.loads(original_template)
                local["providers"] = {
                    "": {"name": "Synthetic empty key", "sizes": ["10x5"]},
                    " ": {"name": "Synthetic space key", "sizes": ["10x5"]},
                    " qa-chosen ": {"name": "Synthetic literal nonblank key", "sizes": ["10x5"]},
                }
                selected_template.write_text(json.dumps(local))
                try:
                    for blank in ("", " "):
                        rc, out, err = self.main(self.stdout_args("qa", provider=blank))
                        self.assertEqual((rc, out, err), (1, "",
                                         f"ERROR: provider: '{blank}' does not offer 10x5; see data/printers/dreamship/desk-calendar.json\n"))
                    rc, out, err = self.main(self.stdout_args("qa"))
                    self.assertEqual((rc, err), (0, ""))
                    self.assertNotIn("provider", json.loads(out))
                    rc, out, err = self.main(self.stdout_args("qa", provider=" qa-chosen "))
                    self.assertEqual((rc, err, json.loads(out)["provider"]), (0, "", " qa-chosen "))
                    # Shared legacy membership semantics remain unmodified.
                    template, _ = setfile.load_template("dreamship", "desk-calendar", "10x5")
                    setfile.check_provider(template, "dreamship", "desk-calendar", "10x5", " ")
                finally:
                    selected_template.write_bytes(original_template)
                self.assertEqual(list((root / "sets").iterdir()), [])

                # Valid identifier checks happen before even the lstat preflight.
                with mock.patch.object(setfile, "_catalog_path", side_effect=AssertionError("unsafe ID path lookup")) as guard:
                    for args in (self.stdout_args("qa", printer="../outside"),
                                 self.stdout_args("qa", template="../outside"),
                                 self.stdout_args("qa", template="printer")):
                        rc, out, err = self.main(args)
                        self.assertEqual((rc, out), (1, ""))
                    guard.assert_not_called()

                if unrelated is not None:
                    # Selected unsafe paths must be rejected without opening them.
                    for target, is_dir in ((printer / "desk-calendar.json", False),
                                           (printer / "printer.json", False),
                                           (standard_file, False),
                                           (standard, True),
                                           (printer, True),
                                           (printer.parent, True),
                                           (root / "data", True)):
                        with self.subTest(path=target.relative_to(root)):
                            saved = target.with_name(target.name + "-saved")
                            target.rename(saved)
                            target.symlink_to(saved if is_dir else private, target_is_directory=is_dir)
                            try:
                                with mock.patch.object(setfile, "_read", side_effect=AssertionError("unsafe selected path opened")) as reader:
                                    rc, out, err = self.main(self.stdout_args("qa"))
                                self.assertEqual((rc, out), (1, ""))
                                self.assertIn("unsafe local path " + target.relative_to(root).as_posix(), err)
                                reader.assert_not_called()
                            finally:
                                target.unlink()
                                saved.rename(target)
                if hasattr(os, "mkfifo"):
                    target = printer / "desk-calendar.json"
                    original = target.read_bytes()
                    target.unlink()
                    os.mkfifo(target)
                    try:
                        with mock.patch.object(setfile, "_read", side_effect=AssertionError("FIFO opened")) as reader:
                            rc, out, err = self.main(self.stdout_args("qa"))
                        self.assertEqual((rc, out), (1, ""))
                        self.assertIn("expected regular file (no symlinks)", err)
                        reader.assert_not_called()
                    finally:
                        target.unlink()
                        target.write_bytes(original)
                self.assertEqual(private.read_bytes(), b"synthetic sentinel")
                self.assertEqual(list((root / "sets").iterdir()), [])

    def test_emitted_set_is_checkable_but_not_approved(self):
        result = self.cli(*self.stdout_args("qa-check-starter"))
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "emitted.json"
            path.write_bytes(result.stdout)
            before = path.read_bytes()
            check = self.cli("check", str(path), "--json")
            self.assertEqual((check.returncode, check.stderr), (0, b""))
            report = json.loads(check.stdout)
            self.assertEqual(report["project"]["printer"], "dreamship")
            self.assertEqual(report["project"]["template"], "desk-calendar")
            self.assertEqual(report["spec"]["file_count"], 14)
            self.assertEqual(report["next_action"], "resolve_readiness")
            self.assertIs(report["review_checked"], False)
            self.assertEqual(report["package_status"], "not_checked")
            self.assertEqual(sum(x.endswith(": placeholder art") for x in report["readiness_gaps"]), 13)
            self.assertIn("research.selection: the owner has not chosen this idea", report["readiness_gaps"])
            self.assertEqual(path.read_bytes(), before)
