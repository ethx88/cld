"""Read-only submitted-sheet structure, not an independent review or approval."""
import contextlib
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pcal
from printcal import Problem, review

DIGEST = "123456789abc" + "d" * 52
OTHER = DIGEST[:12] + "a" * 52
FIELDS = {"schema_version", "command", "scope", "status", "ok", "sheet",
          "expected_digest", "sheet_digest", "digest_match", "unfilled_fields",
          "review_checked", "approval", "package_status", "errors"}


class AgentReviewCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "local"
        self.root.mkdir()
        self.sheet = self.root / "submitted.json"
        self.sheet.write_text(json.dumps(review.blank({"hash": DIGEST})))
        self.sheet.chmod(0o640)

    def capture(self, sheet=None, digest=DIGEST):
        args = SimpleNamespace(sheet=sheet or self.sheet, digest=digest)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(review, "ROOT", self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pcal.review_check_json(args)
        raw = out.getvalue()
        self.assertTrue(raw.isascii() and raw.endswith("\n"))
        self.assertEqual(raw.count("\n"), 1)
        payload = json.loads(raw)
        self.assertEqual(set(payload), FIELDS)
        self.assertEqual((payload["schema_version"], payload["command"], payload["scope"]),
                         (1, "review-check", "submitted_sheet"))
        self.assertIs(payload["review_checked"], False)
        self.assertEqual((payload["approval"], payload["package_status"]), ("not_checked", "not_checked"))
        return code, payload, err.getvalue()

    def blank_fields(self):
        return ["reviewer", "date"] + [f"answers.{key}.{field}"
                                      for key in review.QUESTIONS for field in ("ok", "note")]

    def test_presence_only_blank_negative_and_noncanonical_no_echo(self):
        before = self.sheet.read_bytes(), stat.S_IMODE(self.sheet.stat().st_mode)
        code, got, err = self.capture()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(got, {
            "schema_version": 1, "command": "review-check", "scope": "submitted_sheet",
            "status": "ok", "ok": True, "sheet": "submitted.json", "expected_digest": DIGEST,
            "sheet_digest": DIGEST, "digest_match": "matches", "unfilled_fields": self.blank_fields(),
            "review_checked": False, "approval": "not_checked", "package_status": "not_checked", "errors": []})
        self.assertEqual((self.sheet.read_bytes(), stat.S_IMODE(self.sheet.stat().st_mode)), before)
        value = review.blank({"hash": DIGEST})
        value.update(reviewer="SYNTHETIC_PERSON_QA", date="2099-01-01")
        for answer in value["answers"].values():
            answer.update(ok=False, note="SYNTHETIC_NOTE_QA\u2028\ud800")
        codepoints = json.dumps(value, ensure_ascii=True)
        self.sheet.write_text(codepoints)
        code, got, err = self.capture()
        self.assertEqual((code, got["unfilled_fields"], err), (0, [], ""))
        self.assertNotIn("SYNTHETIC_PERSON_QA", json.dumps(got))
        self.assertNotIn("SYNTHETIC_NOTE_QA", json.dumps(got))
        value["date"] = "2027-1-1"  # noncanonical remains a verdict concern, not structural.
        value["answers"]["grid"]["ok"] = 1
        value["answers"]["grid"]["note"] = " "
        del value["answers"]["rights"]
        value["answers"]["ignored"] = None
        self.sheet.write_text(json.dumps(value))
        code, got, err = self.capture()
        self.assertEqual((code, got["unfilled_fields"], err),
                         (0, ["answers.rights.ok", "answers.rights.note", "answers.grid.ok", "answers.grid.note"], ""))
        self.assertEqual(json.loads(self.sheet.read_text()), value)

    def test_full_digest_and_shared_structural_errors_no_partial_success(self):
        code, got, err = self.capture(digest=OTHER)
        self.assertEqual((code, got["digest_match"], got["sheet_digest"], got["expected_digest"],
                          got["unfilled_fields"], got["errors"], err),
                         (1, "mismatch", DIGEST, OTHER, self.blank_fields(),
                          ["review: sheet hash differs from expected digest"], ""))
        for value, errors in (
            (None, ["review: sheet must be an object"]),
            ({"answers": [], "date": "2027-02-29"},
             ["review.answers: must be an object", "review: date must be a real calendar date"]),
            ({"answers": {"grid": []}}, ["review.grid: answer must be an object"]),
            ({"hash": DIGEST.upper()}, ["review: hash must be a full lowercase SHA-256 digest"]),
        ):
            self.sheet.write_text(json.dumps(value))
            with self.subTest(errors=errors), mock.patch.object(review, "structural_problems",
                                                               wraps=review.structural_problems) as structure:
                code, got, err = self.capture()
                structure.assert_called_once_with(value)
                self.assertEqual((code, got["status"], got["errors"], err), (1, "error", errors, ""))
                self.assertIs(got["ok"], False)
                for key in ("sheet", "expected_digest", "sheet_digest", "unfilled_fields"):
                    self.assertIsNone(got[key])
                self.assertEqual(got["digest_match"], "not_checked")
        self.sheet.write_bytes(b"{bad")
        code, got, err = self.capture()
        self.assertEqual((code, got["errors"], err),
                         (1, ["review-check: cannot read JSON from submitted.json"], ""))

    def test_only_selected_read_no_build_or_judgment(self):
        original = Path.read_text
        calls = []
        def selected(path, *args, **kwargs):
            calls.append(path)
            self.assertEqual(path, self.sheet)
            return original(path, *args, **kwargs)
        before = self.sheet.read_bytes()
        with mock.patch.object(Path, "read_text", selected), \
             mock.patch.object(Path, "write_text", side_effect=AssertionError("no write")), \
             mock.patch.object(pcal.setfile, "load_set", side_effect=AssertionError("no set")), \
             mock.patch.object(pcal.build, "build", side_effect=AssertionError("no build")), \
             mock.patch.object(pcal.build, "check", side_effect=AssertionError("no check")), \
             mock.patch.object(pcal.status, "inspect", side_effect=AssertionError("no status")), \
             mock.patch.object(review, "blank", side_effect=AssertionError("no reset")), \
             mock.patch.object(review, "problems", side_effect=AssertionError("no judgment")), \
             mock.patch.object(review, "record", side_effect=AssertionError("no verdict")), \
             mock.patch.object(review, "stored", side_effect=AssertionError("no stored judgment")), \
             mock.patch.object(pcal.package, "package", side_effect=AssertionError("no package")):
            code, got, err = self.capture()
        self.assertEqual((code, got["ok"], err, calls), (0, True, "", [self.sheet]))
        self.assertEqual(self.sheet.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [self.sheet])

    def test_unsafe_missing_invalid_digest_guard_before_read(self):
        outside = self.root.parent / "outside.json"
        outside.write_bytes(b"outside sentinel")
        (self.root / "alias.json").symlink_to(outside)
        (self.root / "linked").symlink_to(self.root.parent, target_is_directory=True)
        (self.root / "directory.json").mkdir()
        fifo = self.root / "fifo.json"
        # The pinned Linux gate supports mkfifo; remain portable elsewhere.
        if hasattr(os, "mkfifo"):
            os.mkfifo(fifo, 0o600)
        checks = [
            (outside, DIGEST), (self.root / ".." / "outside.json", DIGEST),
            (self.root / "alias.json", DIGEST), (self.root / "linked" / "outside.json", DIGEST),
            (self.root / "directory.json", DIGEST), (self.root / "missing.json", DIGEST),
            (self.sheet, DIGEST[:12]), (self.sheet, DIGEST.upper()),
        ]
        if hasattr(os, "mkfifo"):
            checks.append((fifo, DIGEST))
        with mock.patch.object(Path, "read_text", side_effect=AssertionError("unsafe read")) as read:
            for path, digest in checks:
                with self.subTest(path=path, digest=digest):
                    code, got, err = self.capture(path, digest)
                    self.assertEqual((code, got["status"], err), (1, "error", ""))
                    self.assertIsNone(got["sheet"])
                    self.assertEqual(got["digest_match"], "not_checked")
            read.assert_not_called()
        self.assertEqual(outside.read_bytes(), b"outside sentinel")

    def test_parser_and_internal_error_no_partial_report(self):
        with mock.patch.object(pcal, "review_check_json", return_value=7) as dispatch:
            self.assertEqual(pcal.main(["review-check", str(self.sheet), "--digest", DIGEST, "--json"]), 7)
            got = dispatch.call_args.args[0]
            self.assertEqual((got.sheet, got.digest, got.json), (self.sheet, DIGEST, True))
            for argv in (["review-check", str(self.sheet), "--json"],
                         ["review-check", str(self.sheet), "--digest", DIGEST]):
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as result:
                        pcal.main(argv)
                    self.assertEqual(result.exception.code, 2)
                self.assertEqual(out.getvalue(), "")
            self.assertEqual(dispatch.call_count, 1)
        with mock.patch.object(Path, "read_text", side_effect=RuntimeError("SYNTHETIC_PRIVATE_STACK")):
            code, got, err = self.capture()
        self.assertEqual((code, got["status"], got["errors"]), (1, "internal_error",
                          ["Unexpected review-check failure; see stderr."]))
        self.assertIn("SYNTHETIC_PRIVATE_STACK", err)
        self.assertNotIn("SYNTHETIC_PRIVATE_STACK", json.dumps(got))
        for key in ("sheet", "expected_digest", "sheet_digest", "unfilled_fields"):
            self.assertIsNone(got[key])


if __name__ == "__main__":
    unittest.main()
