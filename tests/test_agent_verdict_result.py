"""One explicit existing verdict action, without leaking submitted review text."""
import contextlib
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pcal
from printcal import Problem, review

DIGEST = "123456789abc" + "d" * 52
FIELDS = {"schema_version", "command", "status", "ok", "project", "artifact", "verdict",
          "warnings", "readiness_gaps", "findings", "errors", "review_checked",
          "approval", "package_status"}


class AgentVerdictResult(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.file = self.root / "set.json"
        self.sheet = self.root / "submitted.json"
        self.target = self.file.with_suffix(".review.json")
        self.folder = self.root / "build" / "fixture" / DIGEST[:12]
        self.folder.mkdir(parents=True)
        self.data = {"written_by": "fixture-writer"}
        self.manifest = {
            "id": "fixture", "year": 2027, "start_month": 7, "printer": "dreamship",
            "template": "desk-calendar", "size": "10x5", "hash": DIGEST,
            "files": {"cover.png": "x"}, "warnings": ["synthetic warning"],
            "not_ready": ["owner has not chosen", "art rights unfinished"],
        }
        self.args = SimpleNamespace(file=self.file, sheet=self.sheet, year=2027, start_month=7)

    def capture(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(pcal, "ROOT", self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pcal.verdict_json(self.args)
        raw = out.getvalue()
        self.assertTrue(raw.isascii() and raw.endswith("\n"))
        self.assertEqual(raw.count("\n"), 1)
        result = json.loads(raw)
        self.assertEqual(set(result), FIELDS)
        self.assertEqual((result["schema_version"], result["command"]), (1, "verdict"))
        self.assertEqual((result["approval"], result["package_status"]), ("not_checked", "not_checked"))
        return code, result, err.getvalue()

    def assert_incomplete(self, report):
        self.assertIs(report["review_checked"], False)
        self.assertIs(report["ok"], False)
        for key in ("project", "artifact", "verdict", "warnings", "readiness_gaps", "findings"):
            self.assertIsNone(report[key])

    def valid_sheet(self):
        value = review.blank({"hash": DIGEST})
        value.update(reviewer="SYNTHETIC_PERSON_QA", date="2024-02-29")
        for i, (key, answer) in enumerate(value["answers"].items(), 1):
            answer.update(ok=True, note=f"SYNTHETIC_NOTE_QA_{i}_{key}; not real review")
        return value

    def test_one_existing_call_chain_accepted_and_redacted_rejected_findings(self):
        messages = [
            "review: it was written for a different build; review the current one",
            "review.grid: not passed (PRIVATE_NOTE_QA\n\u2028\ud800)",
            "review.text: write what you saw",
            "UNRECOGNIZED_PRIVATE_FINDING_QA",
        ]
        for bad in ([], messages):
            with self.subTest(bad=bool(bad)), \
                 mock.patch.object(pcal.setfile, "load_set", return_value=(self.data, {}, {}, self.root)) as load, \
                 mock.patch.object(pcal.build, "build", return_value=(self.folder, self.manifest)) as build, \
                 mock.patch.object(review, "record", return_value=(self.target, bad)) as record, \
                 mock.patch.object(review, "problems", side_effect=AssertionError("no second judgment")), \
                 mock.patch.object(review, "stored", side_effect=AssertionError("no extra review")), \
                 mock.patch.object(pcal.package, "package", side_effect=AssertionError("no package")):
                code, got, err = self.capture()
                load.assert_called_once_with(self.file, 2027, 7)
                build.assert_called_once_with(self.data, {}, {}, self.root)
                record.assert_called_once_with(self.file, self.sheet, self.data, self.manifest)
                self.assertEqual((code, got["status"], err), (int(bool(bad)), "rejected" if bad else "ok", ""))
                self.assertIs(got["review_checked"], True)
                self.assertEqual(got["verdict"], {"record_path": str(self.target),
                    "state": "rejected" if bad else "accepted", "checked_build_digest": DIGEST})
                self.assertEqual(got["artifact"]["digest"], DIGEST)
                self.assertEqual(got["artifact"]["folder"], self.folder.relative_to(self.root).as_posix())
                self.assertEqual(got["warnings"], self.manifest["warnings"])
                self.assertEqual(got["readiness_gaps"], self.manifest["not_ready"])
                self.assertEqual(got["errors"], [])
                self.assertEqual(got["findings"], [
                    messages[0], "review.grid: not passed", messages[2], "review: unclassified finding"
                ] if bad else [])
                self.assertNotIn("PRIVATE", json.dumps(got))

    def test_actual_negative_record_stale_hash_preserved_and_private_note_not_reported(self):
        value = self.valid_sheet()
        stale = DIGEST[:12] + "a" * 52
        value["hash"] = stale
        value["answers"]["rights"].update(ok=False, note="PRIVATE_NOTE_QA\nNội dung thử")
        self.sheet.write_text(json.dumps(value))
        self.target.write_text("prior exact bytes")
        self.target.chmod(0o640)
        with mock.patch.object(pcal.setfile, "load_set", return_value=(self.data, {}, {}, self.root)), \
             mock.patch.object(pcal.build, "build", return_value=(self.folder, self.manifest)), \
             mock.patch.object(review, "problems", wraps=review.problems) as check:
            code, got, err = self.capture()
            check.assert_called_once_with(value, self.data, DIGEST)
        self.assertEqual((code, got["status"], err), (1, "rejected", ""))
        self.assertEqual(got["findings"], [
            "review: it was written for a different build; review the current one",
            "review.rights: not passed"])
        self.assertEqual(got["verdict"]["checked_build_digest"], DIGEST)
        self.assertEqual(self.target.read_bytes(), json.dumps(value, indent=1, ensure_ascii=False).encode())
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o640)
        self.assertNotIn("PRIVATE_NOTE_QA", json.dumps(got))
        self.assertNotIn("SYNTHETIC_PERSON_QA", json.dumps(got))
        self.assertNotIn(stale, json.dumps(got))

    def test_known_errors_preserve_safe_structural_only_and_no_partial_report(self):
        for phase in ("load", "build", "record"):
            with self.subTest(phase=phase), \
                 mock.patch.object(pcal.setfile, "load_set", return_value=(self.data, {}, {}, self.root)) as load, \
                 mock.patch.object(pcal.build, "build", return_value=(self.folder, self.manifest)) as build, \
                 mock.patch.object(review, "record") as record:
                if phase == "record":
                    messages = ["review.answers: must be an object",
                                "PRIVATE_READ_PATH_QA\u2028\ud800"]
                    record.side_effect = Problem(messages)
                    expected = [messages[0], "review: cannot read submitted sheet"]
                else:
                    messages = ["Synthetic technical error\u2028\ud800"]
                    (load if phase == "load" else build).side_effect = Problem(messages)
                    expected = messages
                code, got, err = self.capture()
                self.assertEqual((code, got["status"], got["errors"], err), (1, "error", expected, ""))
                self.assert_incomplete(got)
                self.assertEqual(build.call_count, int(phase != "load"))
                self.assertEqual(record.call_count, int(phase == "record"))
        self.sheet.write_text(json.dumps({"answers": []}))
        self.target.write_text("prior intact")
        with mock.patch.object(pcal.setfile, "load_set", return_value=(self.data, {}, {}, self.root)), \
             mock.patch.object(pcal.build, "build", return_value=(self.folder, self.manifest)):
            code, got, err = self.capture()
        self.assertEqual((code, got["errors"], err), (1, ["review.answers: must be an object"], ""))
        self.assertEqual(self.target.read_text(), "prior intact")

    def test_actual_post_write_fault_and_late_report_error_no_private_diagnostics(self):
        value = self.valid_sheet()
        self.sheet.write_text(json.dumps(value))
        self.target.write_text("prior exact")
        with mock.patch.object(pcal.setfile, "load_set", return_value=(self.data, {}, {}, self.root)), \
             mock.patch.object(pcal.build, "build", return_value=(self.folder, self.manifest)), \
             mock.patch.object(review, "problems", side_effect=RuntimeError("PRIVATE_EXCEPTION_QA")):
            code, got, err = self.capture()
        self.assertEqual((code, got["status"], got["errors"], err),
                         (1, "internal_error", ["Unexpected verdict failure; see stderr."],
                          "Unexpected verdict failure during record; no complete result.\n"))
        self.assert_incomplete(got)
        self.assertEqual(self.target.read_bytes(), json.dumps(value, indent=1, ensure_ascii=False).encode())
        # Reporting cannot imply a rollback of the already completed record.
        partial = dict(self.manifest)
        del partial["files"]
        with mock.patch.object(pcal.setfile, "load_set", return_value=(self.data, {}, {}, self.root)), \
             mock.patch.object(pcal.build, "build", return_value=(self.folder, partial)), \
             mock.patch.object(review, "record", wraps=review.record) as record:
            code, got, err = self.capture()
            record.assert_called_once()
        self.assertEqual((code, got["status"], err),
                         (1, "internal_error", "Unexpected verdict failure during report; no complete result.\n"))
        self.assert_incomplete(got)
        self.assertEqual(json.loads(self.target.read_text()), value)
        self.assertNotIn("PRIVATE_EXCEPTION_QA", json.dumps(got) + err)

    def test_parser_opt_in_and_legacy_human_note_output_unchanged(self):
        with mock.patch.object(pcal, "verdict_json", return_value=7) as machine, \
             mock.patch.object(pcal.setfile, "load_set", return_value=(self.data, {}, {}, self.root)) as load, \
             mock.patch.object(pcal.build, "build", return_value=(self.folder, self.manifest)), \
             mock.patch.object(review, "record", return_value=(self.target, ["review.grid: not passed (legacy QA note)"])) as record:
            self.assertEqual(pcal.main(["verdict", str(self.file), str(self.sheet), "--year", "2027",
                                       "--start-month", "7", "--json"]), 7)
            got = machine.call_args.args[0]
            self.assertEqual((got.file, got.sheet, got.year, got.start_month),
                             (self.file, self.sheet, 2027, 7))
            load.assert_not_called()
            record.assert_not_called()
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(pcal.main(["verdict", str(self.file), str(self.sheet)]), 1)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(err.getvalue(), "ERROR: review.grid: not passed (legacy QA note)\n"
                             f"ERROR: (verdict saved to {self.target})\n")
            self.assertEqual(machine.call_count, 1)
            self.assertEqual(record.call_count, 1)
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as result:
                    pcal.main(["verdict", str(self.file), str(self.sheet), "--date-span"])
            self.assertEqual(result.exception.code, 2)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("unrecognized arguments: --date-span", err.getvalue())
            self.assertEqual(load.call_count, 1)


if __name__ == "__main__":
    unittest.main()
