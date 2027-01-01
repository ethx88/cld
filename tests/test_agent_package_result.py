"""Explicit package result: current invocation only, no review text in JSON mode."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pcal
from printcal import Problem

DIGEST = "123456789abc" + "d" * 52
FIELDS = {"schema_version", "command", "mode", "status", "ok", "project", "package",
          "warnings", "readiness_gaps", "errors", "review_checked", "approval", "package_status"}


class AgentPackageResult(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.file = self.root / "set.json"
        self.data = {"id": "fixture"}
        self.template = {}
        self.spec = {"pages": [{"position": "cover_10"}]}
        self.manifest = {
            "id": "fixture", "year": 2027, "start_month": 7, "printer": "dreamship",
            "template": "desk-calendar", "size": "10x5", "hash": DIGEST,
            "files": {"cover_10.png": "x"}, "warnings": [], "not_ready": [],
        }
        self.args = SimpleNamespace(file=self.file, year=2027, start_month=7, draft=False)

    def capture(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(pcal, "ROOT", self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pcal.package_json(self.args)
        raw = out.getvalue()
        self.assertTrue(raw.isascii() and raw.endswith("\n"))
        self.assertEqual(raw.count("\n"), 1)
        report = json.loads(raw)
        self.assertEqual(set(report), FIELDS)
        self.assertEqual((report["schema_version"], report["command"], report["mode"]),
                         (1, "package", "draft" if self.args.draft else "normal"))
        self.assertEqual(report["approval"], "not_checked")
        return code, report, err.getvalue()

    def incomplete(self, report):
        self.assertIs(report["ok"], False)
        self.assertIs(report["review_checked"], False)
        self.assertEqual(report["package_status"], "not_completed")
        for field in ("project", "package", "warnings", "readiness_gaps"):
            self.assertIsNone(report[field])

    def fresh_load(self):
        return mock.patch.object(pcal.setfile, "load_set",
                                 return_value=(self.data, self.template, self.spec, self.root))

    def test_one_existing_package_call_actual_returned_paths_normal_and_draft(self):
        for draft in (False, True):
            self.args.draft = draft
            returned = self.root / "out" / ("actual returned draft" if draft else "actual returned normal")
            manifest = dict(self.manifest)
            if draft:
                manifest.update(warnings=["synthetic quality warning"], not_ready=["synthetic owner gap"])
            with self.subTest(draft=draft), self.fresh_load() as load, \
                 mock.patch.object(pcal.package, "package", return_value=(returned, manifest)) as package, \
                 mock.patch.object(pcal.build, "build", side_effect=AssertionError("no extra build")), \
                 mock.patch.object(pcal.review, "stored", side_effect=AssertionError("no extra judgment")), \
                 mock.patch.object(Path, "read_text", side_effect=AssertionError("no fallback read")), \
                 mock.patch.object(Path, "exists", side_effect=AssertionError("no fallback path")):
                code, report, err = self.capture()
                load.assert_called_once_with(self.file, 2027, 7)
                package.assert_called_once_with(self.file, self.data, self.template, self.spec, self.root, draft)
            self.assertEqual((code, report["status"], err), (0, "ok", ""))
            self.assertIs(report["review_checked"], not draft)
            self.assertEqual(report["package_status"], "draft_not_for_sale" if draft else "ready_for_owner_approval")
            rel = returned.relative_to(self.root).as_posix()
            self.assertEqual(report["package"], {"folder": rel, "manifest": rel + "/manifest.json",
                "upload_dir": rel + "/upload", "contact": rel + "/preview/contact.png",
                "contact_guides": rel + "/preview/contact-guides.png", "open": rel + "/OPEN.txt",
                "digest": DIGEST, "file_count": 1})
            self.assertEqual(report["warnings"], manifest["warnings"])
            self.assertEqual(report["readiness_gaps"], manifest["not_ready"])
            self.assertEqual(report["errors"], [])

    def test_known_labels_redacted_unknown_and_private_problem_never_echo(self):
        messages = [
            "research.selection: the owner has not chosen this idea",
            "cover.art.rights: say who made the picture and why it may be sold",
            "review: it was written for a different build; review the current one",
            "review.grid: not passed (PRIVATE_NOTE_QA\n\u2028\ud800)",
            "review: reviewer must be named and differ from written_by",
            "review.answers: must be an object",
            "review: SECRET_UNRECOGNIZED_REVIEW_QA",
            "cover_10: art is only 2 dpi at print size",
            "PRIVATE_PAGE_QA: art is only 1 dpi at print size",
            "events: 'PRIVATE_DATE_QA' is not a date (MM-DD or YYYY-MM-DD)",
            "PRIVATE_ARBITRARY_PROBLEM_QA",
            "(use --draft for a package that is clearly marked not for sale)",
        ]
        with self.fresh_load(), mock.patch.object(pcal.package, "package", side_effect=Problem(messages)) as call:
            code, report, err = self.capture()
            call.assert_called_once()
        self.assertEqual((code, report["status"], err), (1, "error", ""))
        self.incomplete(report)
        self.assertEqual(report["errors"], [
            messages[0], messages[1], messages[2], "review.grid: not passed", messages[4], messages[5],
            "review: unclassified finding", "cover_10: source artwork DPI below threshold",
            "package: local check or gate failed", "events: invalid date (MM-DD or YYYY-MM-DD)",
            "package: local check or gate failed", messages[-1],
        ])
        self.assertNotIn("PRIVATE_", json.dumps(report) + err)
        self.assertNotIn("SECRET_", json.dumps(report) + err)
        with mock.patch.object(pcal.setfile, "load_set", side_effect=Problem("PRIVATE_LOAD_PATH_QA")), \
             mock.patch.object(pcal.package, "package") as package:
            code, report, err = self.capture()
            package.assert_not_called()
        self.assertEqual((code, report["errors"], err), (1, ["package: local check or gate failed"], ""))
        self.incomplete(report)

    def test_failed_new_build_cannot_report_old_same_key_package_or_latest(self):
        old = self.root / "out" / "fixture-2027-07"
        old.mkdir(parents=True)
        (old / "manifest.json").write_text(json.dumps({"hash": "a" * 64}))
        (old / "OPEN.txt").write_text("prior complete output")
        pointer = self.root / "latest"
        def fail(*args):
            pointer.write_text("b" * 12)
            raise Problem("review: it was written for a different build; review the current one")
        with self.fresh_load(), mock.patch.object(pcal.package, "package", side_effect=fail) as package, \
             mock.patch.object(Path, "read_text", side_effect=AssertionError("no fallback read")), \
             mock.patch.object(Path, "exists", side_effect=AssertionError("no fallback probe")), \
             mock.patch.object(pcal.build, "build", side_effect=AssertionError("no hidden retry")):
            code, report, err = self.capture()
            package.assert_called_once()
        self.assertEqual((code, report["status"], err), (1, "error", ""))
        self.incomplete(report)
        self.assertEqual(json.loads((old / "manifest.json").read_text()), {"hash": "a" * 64})
        self.assertEqual((old / "OPEN.txt").read_text(), "prior complete output")
        self.assertEqual(pointer.read_text(), "b" * 12)

    def test_unexpected_phase_only_and_late_report_no_rollback(self):
        returned = self.root / "out" / "already-promoted"
        returned.mkdir(parents=True)
        (returned / "OPEN.txt").write_text("completed prior action")
        for phase in ("load", "package", "report"):
            with self.subTest(phase=phase), self.fresh_load() as load, \
                 mock.patch.object(pcal.package, "package") as package:
                if phase == "load":
                    load.side_effect = RuntimeError("PRIVATE_LOAD_QA")
                elif phase == "package":
                    package.side_effect = OSError("PRIVATE_COPY_QA")
                else:
                    partial = dict(self.manifest)
                    del partial["files"]
                    package.return_value = (returned, partial)
                code, report, err = self.capture()
                self.assertEqual((code, report["status"], report["errors"], err),
                    (1, "internal_error", ["Unexpected package failure; see stderr."],
                     f"Unexpected package failure during {phase}; no complete result.\n"))
                self.incomplete(report)
                self.assertNotIn("PRIVATE_", json.dumps(report) + err)
                self.assertEqual(package.call_count, int(phase != "load"))
        unserializable = dict(self.manifest, warnings=[object()])
        with self.fresh_load(), mock.patch.object(pcal.package, "package", return_value=(returned, unserializable)):
            code, report, err = self.capture()
        self.assertEqual((code, report["status"], err),
                         (1, "internal_error", "Unexpected package failure during report; no complete result.\n"))
        self.incomplete(report)
        self.assertEqual((returned / "OPEN.txt").read_text(), "completed prior action")

    def test_opt_in_dispatch_and_old_human_output_and_parser(self):
        returned = self.root / "out" / "fixture"
        with mock.patch.object(pcal, "package_json", return_value=7) as machine, self.fresh_load() as load, \
             mock.patch.object(pcal.package, "package", return_value=(returned, self.manifest)) as package:
            self.assertEqual(pcal.main(["package", str(self.file), "--year", "2027",
                                       "--start-month", "7", "--draft", "--json"]), 7)
            args = machine.call_args.args[0]
            self.assertEqual((args.file, args.year, args.start_month, args.draft), (self.file, 2027, 7, True))
            load.assert_not_called()
            package.assert_not_called()
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(pcal.main(["package", str(self.file)]), 0)
            self.assertEqual((out.getvalue(), err.getvalue()), (f"Packaged 1 files: {returned}\n", ""))
            self.assertEqual(machine.call_count, 1)
            package.assert_called_once()
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as result:
                    pcal.main(["package", str(self.file), "--date-span"])
            self.assertEqual(result.exception.code, 2)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("unrecognized arguments: --date-span", err.getvalue())
            self.assertEqual(load.call_count, 1)


if __name__ == "__main__":
    unittest.main()
