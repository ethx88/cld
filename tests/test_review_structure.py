"""Malformed input must not overwrite a verdict; valid negative ones still do."""
import copy
import json
import stat
import tempfile
import unittest
from pathlib import Path

from printcal import Problem, review


DIGEST = "a" * 64
DATA = {"written_by": "fixture-writer"}


class ReviewStructure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "set.json"
        self.target = self.path.with_suffix(".review.json")
        self.input = self.path.with_name("submitted.json")
        self.valid = review.blank({"hash": DIGEST})
        self.valid.update(reviewer="independent-fixture", date="2024-02-29")
        for i, (key, answer) in enumerate(self.valid["answers"].items(), 1):
            answer.update(ok=True, note=f"Distinct synthetic note {i} {key}.")
        self.target.write_text(json.dumps(self.valid, indent=2, ensure_ascii=False) + "\n")
        self.target.chmod(0o640)

    def snapshot(self):
        return (self.target.read_bytes(), stat.S_IMODE(self.target.stat().st_mode))

    def submit(self, value):
        self.input.write_text(json.dumps(value, ensure_ascii=False))
        return review.record(self.path, self.input, DATA, {"hash": DIGEST})

    def change(self, **values):
        return dict(copy.deepcopy(self.valid), **values)

    def test_wrong_mapping_shapes_do_not_replace_or_create_record(self):
        before = self.snapshot()
        bad_item = copy.deepcopy(self.valid)
        bad_item["answers"]["grid"] = []
        values = [
            ([], "review: sheet must be an object"),
            (None, "review: sheet must be an object"),
            (self.change(answers=[]), "review.answers: must be an object"),
            (self.change(answers=None), "review.answers: must be an object"),
            (bad_item, "review.grid: answer must be an object"),
        ]
        for value, message in values:
            with self.subTest(message=message, value_type=type(value).__name__):
                with self.assertRaises(Problem) as caught:
                    self.submit(value)
                self.assertIn(message, caught.exception.items)
                self.assertEqual(self.snapshot(), before)
        self.input.write_text("{ broken JSON")
        with self.assertRaises(Problem):
            review.record(self.path, self.input, DATA, {"hash": DIGEST})
        self.assertEqual(self.snapshot(), before)
        self.target.unlink()
        with self.assertRaises(Problem):
            self.submit(self.change(answers=[]))
        self.assertFalse(self.target.exists())

    def test_real_calendar_date_only_for_canonical_shape(self):
        before = self.snapshot()
        for value in ("2025-02-30", "2025-02-29", "2024-13-01", "0000-01-01"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(Problem, "date must be a real calendar date"):
                    self.submit(self.change(date=value))
                self.assertEqual(self.snapshot(), before)
        target, findings = self.submit(self.change(date="2024-02-29"))
        self.assertEqual(target, self.target)
        self.assertEqual(findings, [])
        self.assertEqual(json.loads(self.target.read_text())["date"], "2024-02-29")
        for value in ("", "2025-2-30", "2099-01-01", None):
            with self.subTest(value=value):
                sheet = self.change(date=value)
                target, findings = self.submit(sheet)
                self.assertIn("review: date must be YYYY-MM-DD, not in the future", findings)
                self.assertEqual(json.loads(target.read_text()), sheet)
        sheet = self.change()
        del sheet["date"]
        target, findings = self.submit(sheet)
        self.assertIn("review: date must be YYYY-MM-DD, not in the future", findings)
        self.assertEqual(json.loads(target.read_text()), sheet)

    def test_semantic_negative_and_valid_replacement_still_recorded(self):
        negative = self.change()
        negative["answers"]["grid"].update(ok=False, note="Deliberate negative fixture.")
        missing = self.change()
        del missing["answers"]["grid"]
        absent = self.change()
        del absent["answers"]
        for sheet, expected in [
            (negative, "review.grid: not passed (Deliberate negative fixture.)"),
            (missing, "review.grid: write what you saw"),
            (absent, "review.grid: write what you saw"),
            (self.change(hash="b" * 64), "review: it was written for a different build; review the current one"),
            (self.change(reviewer=DATA["written_by"]), "review: reviewer must be named and differ from written_by"),
        ]:
            with self.subTest(expected=expected):
                target, findings = self.submit(sheet)
                self.assertIn(expected, findings)
                self.assertEqual(json.loads(target.read_text()), sheet)
        replacement = self.change()
        replacement["answers"]["text"]["note"] = "A new distinct fixture note."
        # Unknown question keys were not part of the existing verdict policy.
        replacement["answers"]["unrelated"] = []
        target, findings = self.submit(replacement)
        self.assertEqual(findings, [])
        self.assertEqual(json.loads(target.read_text()), replacement)

    def test_historical_malformed_json_shapes_block_without_rewriting(self):
        bad_item = self.change()
        bad_item["answers"]["grid"] = None
        for sheet, expected in [
            ([], "review: sheet must be an object"),
            (self.change(answers=[]), "review.answers: must be an object"),
            (bad_item, "review.grid: answer must be an object"),
            (self.change(date="2025-02-30"), "review: date must be a real calendar date"),
        ]:
            with self.subTest(expected=expected):
                self.target.write_text(json.dumps(sheet))
                before = self.snapshot()
                self.assertIn(expected, review.stored(self.path, DATA, DIGEST))
                self.assertIn(expected, review.problems(sheet, DATA, DIGEST))
                self.assertEqual(self.snapshot(), before)
