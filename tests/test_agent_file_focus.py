"""Validate explicit file crop coordinates before opening artwork or writing."""
import contextlib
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


class AgentFileFocus(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.raw = json.loads((ROOT / "sets/dreamship-desk-2027.json").read_text())
        self.raw["id"] = "qa-file-focus"
        self.picture = self.root / "source.png"
        Image.frombytes("RGB", (96, 64), bytes(v for y in range(64) for x in range(96)
                        for v in (x * 3 % 256, y * 4 % 256, (x * 5 + y * 3) % 256))).save(self.picture)
        self.file = {"file": "source.png", "rights": "synthetic fixture only"}
        self.sheet = self.root / "completed.json"
        self.sheet.write_bytes(b"synthetic completed sheet")
        self.record = self.path.with_suffix(".review.json")
        self.record.write_bytes(b"synthetic prior record")

    def save(self, value, slot=None):
        data = json.loads(json.dumps(self.raw))
        if slot is None:
            data["cover"]["art"] = value
        else:
            data["months"][slot]["art"] = value
        self.path.write_text(json.dumps(data))
        return self.path.read_bytes()

    def test_file_focus_known_static_problem_before_image_or_template_open(self):
        for value in (None, True, 1, 0.5, "01", {"x": 0, "y": 1}, [], [0], [0, 1, 0],
                      [False, True], [0, "1"], [None, 0], [[0], 1], [{}, 1],
                      [float("nan"), 0], [float("inf"), 0], [0, -float("inf")],
                      [10**400, 0], [-0.01, 1], [0, 1.01]):
            for slot in (None, 0, 11):
                before = self.save({**self.file, "focus": value}, slot)
                field = "cover.art" if slot is None else f"months[{slot}].art"
                with self.subTest(value=repr(value), slot=slot), \
                     mock.patch.object(Image, "open", side_effect=AssertionError("no image open")) as opened, \
                     mock.patch.object(setfile, "load_template") as template:
                    with self.assertRaises(Problem) as result:
                        setfile.load_set(self.path)
                    self.assertEqual(result.exception.items, [f"{field}.focus: two numbers 0..1"])
                    opened.assert_not_called()
                    template.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)

    def test_file_crop_pixels_defaults_endpoints_and_typed_values(self):
        values = [self.file, {**self.file, "focus": [0.5, 0.5]}, {**self.file, "focus": [0, 0]},
                  {**self.file, "focus": [1, 1]}, {**self.file, "focus": [0, 1]},
                  {**self.file, "focus": [0.0, 1.0]}, {**self.file, "focus": [0, 0.75]}]
        before = self.picture.read_bytes()
        pixels, digests = [], []
        for value in values:
            raw = self.save(value)
            data, _, _, base = setfile.load_set(self.path)
            actual = data["cover"]["art"]
            self.assertEqual(json.dumps(actual, sort_keys=True), json.dumps(value, sort_keys=True))
            marker = {"cover.png": hashlib.sha256(b"opaque marker").hexdigest()}
            digests.append(hashlib.sha256(json.dumps([marker, data], sort_keys=True).encode()).hexdigest())
            crops = []
            for size in ((24, 24), (48, 16)):
                picture, dpi = art.picture(actual, base, size, 5, 300)
                self.assertEqual((picture.mode, picture.size), ("RGBA", size))
                self.assertEqual(dpi, 300 / max(size[0] / 96, size[1] / 64))
                self.assertEqual(picture.getchannel("A").getextrema(), (255, 255))
                crops.append(picture.tobytes())
            pixels.append(crops)
            self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(pixels[0], pixels[1])
        self.assertNotEqual(digests[0], digests[1])
        self.assertEqual(pixels[4], pixels[5])
        self.assertNotEqual(digests[4], digests[5])
        for i in (0, 1):
            self.assertNotEqual(pixels[2][i], pixels[3][i])
        self.assertEqual(self.picture.read_bytes(), before)

    def test_machine_and_human_routes_stop_before_layout_or_write(self):
        before = self.save({**self.file, "focus": None}, 11)
        original_picture = self.picture.read_bytes()
        label = "months[11].art.focus: two numbers 0..1"
        actions = [(Image, "open"), (art, "picture"), (build, "check"), (build, "check_layout"),
                   (build, "build"), (package, "package"), (review, "record"), (pcal, "write_blank_review")]
        for command, opts in (("check", []), ("build", []), ("review", []),
                              ("verdict", [str(self.sheet)]), ("package", []), ("package", ["--draft"])):
            for machine in (False, True):
                argv = [command, str(self.path), *opts] + (["--json"] if machine else [])
                out, err = io.StringIO(), io.StringIO()
                with self.subTest(argv=argv), contextlib.ExitStack() as stack:
                    spies = [stack.enter_context(mock.patch.object(module, name,
                              side_effect=AssertionError("invalid focus must stop at loader")))
                             for module, name in actions]
                    stack.enter_context(contextlib.redirect_stdout(out))
                    stack.enter_context(contextlib.redirect_stderr(err))
                    self.assertEqual(pcal.main(argv), 1)
                    for spy in spies:
                        spy.assert_not_called()
                if machine:
                    self.assertTrue(out.getvalue().isascii())
                    self.assertEqual(out.getvalue().count("\n"), 1)
                    data = json.loads(out.getvalue())
                    self.assertEqual((data["status"], data["ok"], data["errors"], err.getvalue()),
                                     ("error", False, [label], ""))
                    self.assertIsNone(data["project"])
                    self.assertIs(data["review_checked"], False)
                    for key in ("artifact", "review_sheet", "verdict", "package", "spec"):
                        if key in data:
                            self.assertIsNone(data[key])
                else:
                    self.assertEqual((out.getvalue(), err.getvalue()), ("", "ERROR: " + label + "\n"))
        self.assertEqual(self.picture.read_bytes(), original_picture)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.sheet.read_bytes(), b"synthetic completed sheet")
        self.assertEqual(self.record.read_bytes(), b"synthetic prior record")
        self.assertEqual(set(self.root.iterdir()), {self.path, self.picture, self.sheet, self.record})

    def test_placeholder_and_other_art_checks_and_static_allowlist(self):
        old = []
        for value in ({"placeholder": "hills"}, {"placeholder": "hills", "focus": None},
                      {"placeholder": "hills", "focus": [False, True]},
                      {"placeholder": "hills", "focus": [0, 1.0]}):
            self.save(value)
            data, _, _, base = setfile.load_set(self.path)
            self.assertEqual(json.dumps(data["cover"]["art"], sort_keys=True), json.dumps(value, sort_keys=True))
            image, dpi = art.picture(data["cover"]["art"], base, (24, 24), 5, 300)
            self.assertIsNone(dpi)
            old.append(image.tobytes())
        self.assertEqual(old, [old[0]] * 4)
        self.save({"placeholder": "hills", "focus": 1})
        with self.assertRaises(TypeError):
            setfile.load_set(self.path)
        cases = [
            ({"placeholder": "hills", "focus": [0]}, ["cover.art.focus: two numbers 0..1"]),
            ({**self.file, "placeholder": "hills"}, ['cover.art: give either {"placeholder": NAME} or {"file": PATH, "rights": TEXT}']),
            ({"file": "missing.png", "focus": [0, 1]}, ["cover.art.file: missing.png not found next to the set file"]),
            ({"file": "missing.png", "focus": None}, ["cover.art.file: missing.png not found next to the set file", "cover.art.focus: two numbers 0..1"]),
        ]
        for value, errors in cases:
            self.save(value)
            with self.assertRaises(Problem) as result:
                setfile.load_set(self.path)
            self.assertEqual(result.exception.items, errors)
        valid = ["cover.art.focus: two numbers 0..1"] + [f"months[{n}].art.focus: two numbers 0..1" for n in range(12)]
        unsafe = [valid[0] + " PRIVATE_QA", "months[12].art.focus: two numbers 0..1",
                  "cover.art.focus: PRIVATE_QA"]
        self.assertEqual(pcal._safe_package_errors(valid + unsafe, None),
                         valid + ["package: local check or gate failed"] * len(unsafe))
