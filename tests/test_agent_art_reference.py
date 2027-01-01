"""Artwork selectors get field-specific type findings without path coercion."""
import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image
import pcal
from printcal import ROOT, Problem, art, build, package, review, setfile

def field(slot):
    return "cover.art" if slot is None else f"months[{slot}].art"

class AgentArtReference(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.raw = json.loads((ROOT / "sets/dreamship-desk-2027.json").read_text())
        self.raw.update(id="qa-art-reference", holidays=[])
        self.picture = self.root / "source.png"
        self.space = self.root / " art sample .png"
        Image.frombytes("RGB", (96, 64), bytes(v for y in range(64) for x in range(96)
                        for v in (x * 3 % 256, y * 4 % 256, (x * 5 + y * 3) % 256))).save(self.picture)
        self.space.write_bytes(self.picture.read_bytes())
        self.record = self.path.with_suffix(".review.json")
        self.record.write_bytes(b"synthetic prior verdict")
        self.sheet = self.root / "sheet.json"
        self.sheet.write_bytes(b"synthetic completed sheet")

    def save(self, value, slot=None, no_title=False):
        data = copy.deepcopy(self.raw)
        (data["cover"] if slot is None else data["months"][slot])["art"] = value
        if no_title:
            data["cover"]["title"] = ""
        self.path.write_text(json.dumps(data, ensure_ascii=True))
        return data, self.path.read_bytes()

    def problem(self, value, expected, slot=None, no_title=False):
        _, before = self.save(value, slot, no_title)
        with self.assertRaises(Problem) as cm:
            setfile.load_set(self.path)
        self.assertEqual(cm.exception.items, expected)
        self.assertEqual(self.path.read_bytes(), before)

    def test_nonstring_file_before_path_stat_and_image_open_with_aggregate(self):
        for slot in (None, 0, 11):
            f = field(slot)
            for value in (None, False, True, 0, 9, 0.5, [], ["source.png"], {}, {"path": "source.png"}):
                with self.subTest(slot=slot, value=value), \
                     mock.patch.object(Path, "is_file", side_effect=AssertionError("no stat")) as stat, \
                     mock.patch.object(Image, "open", side_effect=AssertionError("no image open")) as opened, \
                     mock.patch.object(setfile, "load_template") as template:
                    self.problem({"file": value, "focus": False},
                                 [f + ".file: path text", f + ".focus: two numbers 0..1"], slot)
                    stat.assert_not_called()
                    opened.assert_not_called()
                    template.assert_not_called()
        self.problem({"file": None}, ["cover.art.file: path text", "cover.title: required"], no_title=True)
        self.problem({"file": "missing.png", "focus": False},
                     ["cover.art.file: missing.png not found next to the set file", "cover.art.focus: two numbers 0..1"])
        self.problem({"file": ""}, ["cover.art.file:  not found next to the set file"])

    def test_placeholder_new_and_old_choice_and_shape_findings(self):
        for slot in (None, 0, 11):
            f = field(slot)
            for value in (None, True, 1, 0.5, "", "unknown", [], ["hills"], {}, {"name": "hills"}):
                self.problem({"placeholder": value}, [f + ".placeholder: one of ['hills']"], slot)
            self.problem({"placeholder": "hills", "focus": [-1, 0]}, [f + ".focus: two numbers 0..1"], slot)
        shape = 'cover.art: give either {"placeholder": NAME} or {"file": PATH, "rights": TEXT}'
        for value in (None, [], {}, {"file": "source.png", "placeholder": "hills"}, {"file": "source.png", "extra": 7}):
            self.problem(value, [shape])
        d, before = self.save({"placeholder": "hills", "focus": [True, False]})
        loaded = setfile.load_set(self.path)[0]
        self.assertEqual(loaded["cover"]["art"], d["cover"]["art"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn("cover.art: placeholder art", build.readiness(loaded))

    def test_valid_exact_paths_and_tiny_crop_bytes_default_focus_and_rights(self):
        arrays = []
        digests = []
        marker = {"cover.png": hashlib.sha256(b"opaque face marker").hexdigest()}
        for value in ({"file": "source.png"}, {"file": " art sample .png"},
                      {"file": "./source.png", "focus": [0.5, 0.5]},
                      {"file": "source.png", "rights": ""}):
            d, before = self.save(value)
            data, _, _, base = setfile.load_set(self.path, 2027, 7)
            self.assertEqual(data["cover"]["art"], d["cover"]["art"])
            effective = {**d, "year": 2027, "start_month": 7, "theme": {
                "paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50", "rule": "#8C918C", "holiday": "#8A3B12"}}
            self.assertEqual(data, effective)
            digests.append(hashlib.sha256(json.dumps([marker, data], sort_keys=True).encode()).hexdigest())
            rows = []
            for size in ((24, 24), (48, 16)):
                pic, dpi = art.picture(data["cover"]["art"], base, size, 5, 300)
                self.assertEqual((pic.mode, pic.size, pic.getchannel("A").getextrema()),
                                 ("RGBA", size, (255, 255)))
                self.assertEqual(dpi, 300 / max(size[0] / 96, size[1] / 64))
                rows.append(pic.tobytes())
            arrays.append(rows)
            self.assertIn("cover.art.rights: say who made the picture and why it may be sold", build.readiness(data))
            self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(all(x == arrays[0] for x in arrays))
        self.assertEqual(len(set(digests)), 4)
        self.assertEqual(self.picture.read_bytes(), self.space.read_bytes())

    def test_real_parser_boundaries_and_finite_safe_package_labels(self):
        actions = [(Image, "open"), (art, "picture"), (build, "check"), (build, "check_layout"),
                   (build, "build"), (package, "package"), (review, "record"), (pcal, "write_blank_review")]
        for slot, value, label in ((None, {"file": None}, "cover.art.file: path text"),
            (11, {"file": []}, "months[11].art.file: path text"),
            (0, {"placeholder": []}, "months[0].art.placeholder: one of ['hills']")):
            _, before = self.save(value, slot)
            for cmd, opts in (("check", []), ("check", ["--date-span"]), ("build", []),
                              ("review", []), ("verdict", [str(self.sheet)]),
                              ("package", []), ("package", ["--draft"])):
                for machine in (False, True):
                    if not machine and opts == ["--date-span"]:
                        continue
                    argv = [cmd, str(self.path), *opts] + (["--json"] if machine else [])
                    out, err = io.StringIO(), io.StringIO()
                    with self.subTest(label=label, argv=argv), contextlib.ExitStack() as stack:
                        spies = [stack.enter_context(mock.patch.object(owner, method,
                                 side_effect=AssertionError("stop before action")))
                                 for owner, method in actions]
                        stack.enter_context(contextlib.redirect_stdout(out))
                        stack.enter_context(contextlib.redirect_stderr(err))
                        self.assertEqual(pcal.main(argv), 1)
                        for spy in spies:
                            spy.assert_not_called()
                    if machine:
                        r = json.loads(out.getvalue())
                        safe = "package: local check or gate failed" if cmd == "package" and ".placeholder:" in label else label
                        self.assertEqual((r["status"], r["ok"], r["errors"], err.getvalue()),
                                         ("error", False, [safe], ""))
                        self.assertIsNone(r["project"])
                        self.assertIs(r["review_checked"], False)
                        for key in ("artifact", "package", "review_sheet", "verdict", "date_span"):
                            if key in r:
                                self.assertIsNone(r[key])
                    else:
                        self.assertEqual((out.getvalue(), err.getvalue()), ("", "ERROR: " + label + "\n"))
            self.assertEqual(self.path.read_bytes(), before)
        safe = ["cover.art.file: path text", *(f"months[{i}].art.file: path text" for i in range(12))]
        unsafe = ["cover.art.file: path text SECRET_QA", "months[12].art.file: path text",
                  "months[00].art.file: path text", "months[١].art.file: path text",
                  "months[0].art.file: path text\n", "cover.art.file: SECRET_QA not found next to the set file",
                  "cover.art.placeholder: one of ['hills']"]
        self.assertEqual(pcal._safe_package_errors(safe + unsafe, None),
                         safe + ["package: local check or gate failed"] * len(unsafe))
        self.assertEqual(self.record.read_bytes(), b"synthetic prior verdict")
        self.assertEqual(self.sheet.read_bytes(), b"synthetic completed sheet")
        self.assertEqual(set(self.root.iterdir()), {self.path, self.record, self.sheet, self.picture, self.space})
