import contextlib
import copy
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageChops, ImageColor

import pcal

from printcal import ROOT, Problem, art, build, moon, package, render, review, setfile

SAMPLE = ROOT / "sets" / "sample-2027.json"


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.path = cls.tmp / "sample-2027.json"
        shutil.copy(SAMPLE, cls.path)
        cls.data, cls.template, cls.spec, cls.base = setfile.load_set(cls.path)
        cls.folder, cls.manifest = build.build(cls.data, cls.template, cls.spec, cls.base, cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_moon_symbols_stay_clear_of_text_and_inside_safe_area(self):
        months, _, labels = build.plan(self.data)
        entry = next(p for p in self.spec["pages"] if p["role"] == "grid")
        year, month = months[entry["month"]]
        labels = {**labels, **{(year, month, d): ["Teacher Appreciation Week"] for d in range(1, 29)}}
        phases = {(year, month, d): render_phase for d, render_phase in zip(range(1, 29), moon.PHASES * 7)}
        plain, _ = render.render(entry, self.data, self.spec, self.base, labels, months)
        drawn, _ = render.render(entry, self.data, self.spec, self.base, labels, months, phases)
        before, after = plain.content.getchannel("A"), drawn.content.getchannel("A")
        changed = ImageChops.difference(plain.content.convert("RGB"), drawn.content.convert("RGB")).convert("L")
        changed = ImageChops.lighter(changed, ImageChops.difference(before, after)).point(lambda v: 255 if v else 0)
        self.assertIsNotNone(changed.getbbox())
        self.assertIsNone(ImageChops.multiply(changed, before).getbbox())  # nothing was under a symbol
        self.assertIsNone(render.outside_safe(drawn.content, render.allowed_mask(self.spec, entry["geometry"])))

    def test_moon_option_is_off_by_default_and_needs_stored_years(self):
        months = build.plan(self.data)[0]
        self.assertEqual(build.moons(self.data, months), {})
        self.assertTrue(build.moons(dict(self.data, moon_phases=True), months))
        with self.assertRaises(Problem) as caught:
            build.check(dict(self.data, moon_phases=True, year=2040))
        self.assertIn("data/moon/2040.json", str(caught.exception))

    def test_26_files_at_exact_pixels(self):
        files = sorted((self.folder / "files").glob("*.png"))
        self.assertEqual(len(files), 26)
        for path in files:
            with Image.open(path) as image:
                self.assertEqual((image.size, image.mode), ((3375, 2625), "RGB"), path.name)
        self.assertTrue((self.folder / "preview" / "contact.png").is_file())

    def test_package_refuses_the_sample_but_draft_works(self):
        args = (self.path, self.data, self.template, self.spec, self.base)
        with self.assertRaises(Problem) as caught:
            package.package(*args, root=self.tmp)
        self.assertIn("placeholder art", str(caught.exception))
        out, _ = package.package(*args, draft=True, root=self.tmp)
        self.assertEqual(len(list((out / "upload").glob("*.png"))), 26)
        self.assertTrue((out / "OPEN.txt").read_text().startswith("DRAFT"))

    def test_verify_files_catches_missing_and_resized(self):
        copy_dir = self.tmp / "tampered"
        shutil.copytree(self.folder / "files", copy_dir)
        (copy_dir / "may.png").unlink()
        Image.new("RGB", (10, 10)).save(copy_dir / "june.png", dpi=(300, 300))
        bad = " ".join(build.verify_files(copy_dir, self.spec, self.manifest["files"]))
        self.assertIn("may.png", bad)
        self.assertIn("june.png", bad)

    def test_content_in_hole_coil_or_label_is_detected(self):
        for geometry, spot in [("spiral_top", (405, 604)), ("spiral_top", (400, 20)),
                               ("spiral_bottom", (405, 26)), ("back", (760, 580))]:
            page = render.Page(self.spec, geometry, self.data["theme"])
            page.rect([spot[0] - 2, spot[1] - 2, spot[0] + 2, spot[1] + 2], fill="#000000")
            self.assertIsNotNone(render.outside_safe(page.content, render.allowed_mask(self.spec, geometry)), spot)

    def test_review_is_bound_to_build_and_to_another_person(self):
        sheet = review.blank(self.manifest)
        sheet.update(reviewer="someone else 123", date="2026-01-01")
        for i, answer in enumerate(sheet["answers"].values()):
            answer.update(ok=True, note=f"looked at item {i}")
        digest = self.manifest["hash"]
        self.assertEqual(review.problems(sheet, self.data, digest), [])
        self.assertTrue(review.problems(sheet, self.data, "other"))
        self.assertTrue(review.problems(dict(sheet, reviewer=self.data["written_by"]), self.data, digest))

    def test_editing_the_set_file_voids_the_verdict(self):
        for change in (lambda d: d.update(written_by="another"),
                       lambda d: d.update(research={"buyer": "new"}),
                       lambda d: d["cover"]["art"].update(rights="new")):
            data = copy.deepcopy(self.data)
            change(data)
            with tempfile.TemporaryDirectory() as tmp:
                _, manifest = build.build(data, self.template, self.spec, self.base, Path(tmp))
            self.assertEqual(manifest["files"], self.manifest["files"])  # same pixels
            self.assertNotEqual(manifest["hash"], self.manifest["hash"])


class Gates(unittest.TestCase):
    def test_printed_year_must_match_the_grids(self):
        def gaps(subtitle, **kw):
            data = setfile.load_set(SAMPLE, **kw)[0]
            data["cover"]["subtitle"] = subtitle
            return build.year_gaps(data)

        self.assertEqual(gaps("2027 Wall Calendar"), [])
        self.assertEqual(gaps("Wall Calendar"), [])
        self.assertTrue(gaps("2027 Wall Calendar", year=2028))
        self.assertTrue(gaps("2027 Wall Calendar", start_month=7))
        for text in ("July 2027 - June 2028", "2027-28 School Year", "2027\u20132028"):
            self.assertEqual(gaps(text, start_month=7), [], text)
        self.assertIn("cover", " ".join(build.readiness(setfile.load_set(SAMPLE, year=2028)[0])))

    def test_blank_rights_do_not_count(self):
        data = setfile.load_set(SAMPLE)[0]
        data["cover"]["art"] = {"file": "a.png", "rights": "   "}
        self.assertTrue(any(g.startswith("cover.art.rights") for g in build.readiness(data)))

    def test_high_bit_depth_art_is_refused_not_turned_white(self):
        with tempfile.TemporaryDirectory() as tmp:
            for mode, name in (("I;16", "a.png"), ("I", "b.tif"), ("F", "c.tif")):
                Image.new(mode, (40, 40), 30000).save(Path(tmp) / name)
                with self.assertRaises(Problem, msg=mode):
                    art.picture({"file": name}, Path(tmp), (30, 30), 0, 300)


class DataOnlyTemplate(unittest.TestCase):
    """A different size and a combined picture-plus-grid page need data only."""

    def test_desk_style_template_and_academic_year(self):
        data, template, spec, base = setfile.load_set(SAMPLE, start_month=7)
        desk = copy.deepcopy(spec)
        desk.update(canvas_px=[3000, 2400], canvas_mm=[254, 203.2], view_box=[720, 576])
        desk["geometries"] = {"plain": {"safe": [15, 30, 705, 560], "keepout": []}}
        desk["pages"] = [{"position": "july", "role": "month", "month": 0, "split": 0.4, "geometry": "plain"},
                         {"position": "january", "role": "month", "month": 6, "split": 0.4, "geometry": "plain"}]
        with tempfile.TemporaryDirectory() as tmp:
            folder, manifest = build.build(data, template, desk, base, Path(tmp))
            self.assertEqual(sorted(manifest["files"]), ["january.png", "july.png"])
            self.assertEqual((manifest["pages"]["january"]["year"], manifest["pages"]["january"]["month"]), (2028, 1))


class Printers(unittest.TestCase):
    def test_second_printer_is_data_only_from_load_to_package(self):
        """Made-up printer: other file names, order, format and size limit than Printify."""
        _, template, spec, _ = setfile.load_set(SAMPLE)
        pages = [dict(p, position=f"pg{n}") for n, p in enumerate(spec["pages"][1:3], 1)]
        size = {k: v for k, v in spec.items() if k not in ("format", "max_bytes")}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            folder = tmp / "data" / "printers" / "acme"
            folder.mkdir(parents=True)
            (folder / "printer.json").write_text(json.dumps({"name": "Acme", "format": "jpg", "max_bytes": 100000000}))
            (folder / "wall.json").write_text(json.dumps({"name": "Wall", "product": "item 7", "sizes": {"11x8.5": dict(size, pages=pages)}}))
            standard = json.loads((ROOT / "data" / "standards" / "printify" / "1368.json").read_text())
            rules = standard["sizes"]["11x8.5"]
            rules["pages"] = [[f"pg{n}", *p[1:]] for n, p in enumerate(rules["pages"][1:3], 1)]
            (tmp / "data" / "standards" / "acme").mkdir(parents=True)
            (tmp / "data" / "standards" / "acme" / "wall.json").write_text(json.dumps(standard))
            data = json.loads(SAMPLE.read_text())
            data.update(printer="acme", template="wall")
            del data["provider"]
            path = tmp / "x.json"
            path.write_text(json.dumps(data))
            with mock.patch.object(setfile, "ROOT", tmp):
                loaded = setfile.load_set(path)
            out, manifest = package.package(path, *loaded, draft=True, root=tmp)
            self.assertEqual(sorted(p.name for p in (out / "upload").iterdir()), ["pg1.jpg", "pg2.jpg"])
            self.assertEqual(manifest["printer"], "acme")
            text = (out / "OPEN.txt").read_text()
            self.assertIn("Acme item 7, 11x8.5, variant ids", text)
            self.assertNotIn("Printify", text)
            self.assertIn("over 10 bytes", " ".join(build.verify_files(out / "upload", dict(loaded[2], max_bytes=10))))

    def test_dreamship_file_keys_and_desk_build(self):
        wall = lambda n: [f"cover_{n}"] + [f"pg{i}_{n}" for i in range(1, 25)] + [f"back_{n}"]
        single = lambda n: [f"cover{n}"] + [f"pg{i}{n}" for i in range(1, 13)] + [f"back{n}"]
        for template_id, size, want in (("wall-calendar", "11x8.5", wall("11")), ("wall-calendar", "12x12", wall("12")),
                                        ("wall-calendar", "14x11.5", wall("14")),
                                        ("desk-calendar", "10x5", single("_10")),
                                        ("wall-calendar-11x17", "11x17", single(""))):
            _, spec = setfile.load_template("dreamship", template_id, size)
            self.assertEqual([p["position"] for p in spec["pages"]], want)
        with tempfile.TemporaryDirectory() as tmp:
            loaded = setfile.load_set(ROOT / "sets" / "dreamship-desk-2027.json")
            out, manifest = build.build(*loaded, root=Path(tmp))
            self.assertEqual(manifest["printer"], "dreamship")
            self.assertEqual(sorted(manifest["files"]), sorted(f"{n}.png" for n in single("_10")))
            # Side layout: picture on the left, paper and grid on the right.
            with Image.open(out / "files" / "pg1_10.png") as image:
                paper = ImageColor.getrgb(loaded[0]["theme"]["paper"])
                self.assertNotEqual(image.getpixel((10, 800)), paper)
                self.assertEqual(image.getpixel((image.width - 10, 800)), paper)


class PrinterData(unittest.TestCase):
    """A broken data/printers file is reported by name when the set loads, before any rendering."""

    def findings(self, printer_change=None, template_change=None, printer_text=None, template_text=None):
        source = ROOT / "data" / "printers" / "printify"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "data" / "printers" / "printify"
            folder.mkdir(parents=True)
            shutil.copytree(ROOT / "data" / "standards", Path(tmp) / "data" / "standards")
            for name, change, text in (("printer.json", printer_change, printer_text),
                                       ("1368.json", template_change, template_text)):
                value = json.loads((source / name).read_text())
                if change:
                    change(value)
                (folder / name).write_text(json.dumps(value) if text is None else text)
            with mock.patch.object(setfile, "ROOT", Path(tmp)), self.assertRaises(Problem) as caught:
                setfile.load_template("printify", "1368", "11x8.5")
            return "\n".join(caught.exception.items)

    def test_printer_file(self):
        where = "data/printers/printify/printer.json: "
        for key in ("name", "format", "max_bytes"):
            self.assertIn(where + f"missing '{key}'", self.findings(lambda p: p.pop(key)))
        for key, value in (("name", ""), ("format", "gif"), ("format", []), ("max_bytes", "100"), ("max_bytes", True)):
            self.assertIn(where + f"'{key}' must be", self.findings(lambda p: p.update({key: value})))
        for text in ("{", "[]"):
            self.assertIn(where, self.findings(printer_text=text))

    def test_unverified_size_and_unknown_layout_are_refused(self):
        size = lambda t: t["sizes"]["11x8.5"]
        self.assertIn("not verified yet: safe area",
                      self.findings(template_change=lambda t: size(t).update(unverified=["safe area"])))
        for change in (lambda t: size(t)["pages"][1].update(layout="side"),  # not a month page
                       lambda t: size(t)["pages"][1].update(role="month", layout="up")):
            self.assertIn("'layout' can only be", self.findings(template_change=change))

    def test_template_file(self):
        name = "data/printers/printify/1368.json: "
        size = lambda t: t["sizes"]["11x8.5"]
        for key in ("name", "product", "sizes"):
            self.assertIn(name + f"missing '{key}'", self.findings(template_change=lambda t: t.pop(key)))
        for key in ("variant_ids", "dpi", "canvas_px", "geometries", "pages"):
            self.assertIn(name + f"sizes.11x8.5: missing '{key}'",
                          self.findings(template_change=lambda t: size(t).pop(key)))
        for change in (lambda t: t.update(sizes=[]), lambda t: t.update(providers=[]),
                       lambda t: size(t).update(dpi="300"), lambda t: size(t).update(canvas_mm=[1]),
                       lambda t: size(t).update(format="gif"), lambda t: size(t).update(variant_ids=[]),
                       lambda t: size(t)["pages"][0].pop("position"), lambda t: size(t)["pages"][1].update(month=1.0),
                       lambda t: size(t)["pages"][0].update(role=[]),
                       lambda t: size(t)["geometries"]["back"].pop("safe"),
                       lambda t: size(t)["geometries"]["back"]["keepout"][0].pop("r")):
            self.assertIn(name, self.findings(template_change=change))
        for text in ("{", "null"):
            self.assertIn(name, self.findings(template_text=text))


DREAMSHIP = (("wall-calendar", "11x8.5"), ("wall-calendar", "12x12"), ("wall-calendar", "14x11.5"),
             ("desk-calendar", "10x5"), ("wall-calendar-11x17", "11x17"))


def dreamship_set(template_id, size):
    sample = "desk" if size in ("10x5", "11x17") else "wall"
    data = json.loads((ROOT / "sets" / f"dreamship-{sample}-2027.json").read_text())
    data.update(template=template_id, size=size)
    return data


def resize(spec, width, height, dpi=None):
    """A self-consistent change of canvas: pixels, mm, trim and view box all move together."""
    spec["dpi"] = dpi or spec["dpi"]
    spec["canvas_px"] = [width, height]
    spec["canvas_mm"] = [round(v / spec["dpi"] * 25.4, 3) for v in (width, height)]
    spec["trim_in"] = [round(v / spec["dpi"] - 2 * spec["bleed_in"], 4) for v in (width, height)]
    spec["view_box"] = [round(v * 72 / spec["dpi"], 4) for v in (width, height)]


class Standards(unittest.TestCase):
    """data/standards pins each printer template; a config that drifts from it is refused by check and build."""

    def test_every_standard_has_a_source_and_twelve_months(self):
        for path in sorted((ROOT / "data" / "standards").glob("*/*.json")):
            standard = json.loads(path.read_text())
            self.assertTrue(standard["source"], path)
            for size, rules in standard["sizes"].items():
                for role in ("art", "grid", "month"):
                    months = [month for _, r, month, _ in rules["pages"] if r == role]
                    self.assertIn(months, ([], list(range(12))), (path.name, size, role))
                self.assertEqual([p[2] for p in rules["pages"] if p[1] in ("grid", "month")], list(range(12)))

    def test_all_five_dreamship_sizes_build_clear_of_the_binding(self):
        for template_id, size in DREAMSHIP:
            with self.subTest(size=size), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "x.json"
                data = dreamship_set(template_id, size)
                for month in data["months"]:
                    month["caption"] = "A caption near the binding"
                path.write_text(json.dumps(data))
                data, template, spec, base = setfile.load_set(path)
                _, manifest = build.build(data, template, spec, base, Path(tmp))
                self.assertEqual(sorted(manifest["files"]), sorted(f"{p['position']}.png" for p in spec["pages"]))
                months, _, labels = build.plan(data)
                height = spec["canvas_px"][1]
                for entry in spec["pages"]:
                    # Rows of the content layer that a 105 px binding strip covers must stay empty.
                    ink = render.render(entry, data, spec, base, labels, months)[0].content.getchannel("A")
                    role = entry["role"]
                    if size != "10x5" and (role in ("art", "back") or size == "11x17"):
                        self.assertIsNone(ink.crop((0, height - 105, ink.width, height)).getbbox(), entry["position"])
                    if role in ("cover", "grid", "month", "back"):
                        self.assertIsNone(ink.crop((0, 0, ink.width, 105)).getbbox(), entry["position"])

    def refusals(self, template_id, size, change):
        """Breaks a copy of the config, then runs the real check and build commands."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            shutil.copytree(ROOT / "data", tmp / "data")
            config = tmp / "data" / "printers" / "dreamship" / f"{template_id}.json"
            value = json.loads(config.read_text())
            change(value["sizes"][size])
            config.write_text(json.dumps(value))
            path = tmp / "x.json"
            path.write_text(json.dumps(dreamship_set(template_id, size)))
            said = []
            for command in ("check", "build"):
                errors = io.StringIO()
                with mock.patch.object(setfile, "ROOT", tmp), mock.patch.object(build, "build") as built, \
                        contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(pcal.main([command, str(path)]), 1, command)
                    built.assert_not_called()
                said.append(errors.getvalue())
            self.assertEqual(said[0], said[1])
            return said[0]

    def test_broken_config_is_refused_for_every_size(self):
        def swap(s):
            s["pages"][1], s["pages"][2] = s["pages"][2], s["pages"][1]

        def face(s, role="grid"):
            name = next((p["geometry"] for p in s["pages"] if p["role"] == role), "month")
            return s["geometries"][name]

        def month_pages(s):
            return [p for p in s["pages"] if p["role"] in ("grid", "month")]

        def extra_face(s):
            s["pages"].insert(3, dict(s["pages"][1], position="extra"))

        def drop_hole(s):  # hole, coil or binding strip: the first keep-out of a month face
            del face(s)["keepout"][0]

        def full_safe(s):
            face(s)["safe"] = [0, 0, *s["view_box"]]

        cases = {
            "missing face": (lambda s: s["pages"].pop(5), ".pages: "),
            "missing back": (lambda s: s["pages"].pop(), ".pages: "),
            "extra face": (extra_face, ".pages: "),
            "wrong order": (swap, "first difference at pages[1]"),
            "wrong key": (lambda s: s["pages"][1].update(position="pg99_11"), "unknown ['pg99_11']"),
            "duplicate month": (lambda s: month_pages(s)[3].update(month=0), "first difference"),
            "wrong role": (lambda s: s["pages"][0].update(role="back"), "first difference"),
            "canvas": (lambda s: resize(s, s["canvas_px"][0] + 300, s["canvas_px"][1]), "'canvas_px' is"),
            "bleed": (lambda s: (s.update(bleed_in=0.25),
                                 s.update(trim_in=[round(v - 0.25, 4) for v in s["trim_in"]])), "'bleed_in' is"),
            "dpi": (lambda s: resize(s, s["canvas_px"][0] // 2, s["canvas_px"][1] // 2, 150), "'dpi' is"),
            "view box": (lambda s: s.update(view_box=[s["view_box"][0], s["view_box"][1] + 20]), "'view_box' is"),
            "keep-out removed": (drop_hole, "missing keep-out"),
            "safe is the canvas": (full_safe, "safe is"),
            "other face's geometry": (lambda s: month_pages(s)[0].update(geometry=s["pages"][0]["geometry"]),
                                      None),
        }
        for template_id, size in DREAMSHIP:
            for name, (change, message) in cases.items():
                if message is None:
                    faces = json.loads((ROOT / "data" / "standards" / "dreamship" / f"{template_id}.json").read_text())
                    faces = faces["sizes"][size]["faces"]
                    if faces["cover"] == faces.get("grid", faces.get("month")):
                        continue  # identical faces on this template, so the mix-up changes nothing
                    message = "missing keep-out"
                with self.subTest(size=size, case=name):
                    self.assertIn(message, self.refusals(template_id, size, change))

    def test_a_template_without_a_standard_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(ROOT / "data" / "printers", Path(tmp) / "data" / "printers")
            with mock.patch.object(setfile, "ROOT", Path(tmp)), self.assertRaises(Problem) as caught:
                setfile.load_template("printify", "1368", "11x8.5")
        self.assertIn("standard: no data/standards/printify/1368.json", str(caught.exception))

    def test_check_finds_layout_errors_without_building(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            data = json.loads(SAMPLE.read_text())
            data["months"][2]["caption"] = "too long " * 60
            path.write_text(json.dumps(data))
            errors = io.StringIO()
            with mock.patch.object(build, "build") as built, contextlib.redirect_stderr(errors):
                self.assertEqual(pcal.main(["check", str(path)]), 1)
            built.assert_not_called()
            self.assertIn("march: ", errors.getvalue())
            self.assertIn("does not fit", errors.getvalue())


class SetFile(unittest.TestCase):
    def load(self, change):
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(SAMPLE.read_text())
            change(data, Path(tmp))
            path = Path(tmp) / "x.json"
            path.write_text(json.dumps(data))
            return setfile.load_set(path)

    def test_bad_input_is_rejected(self):
        for change in (lambda d, t: d.update(months=d["months"][:11]),
                       lambda d, t: d.update(start_month=13),
                       lambda d, t: d.update(size="12x12"),
                       lambda d, t: d.update(provider="1"),
                       lambda d, t: d.update(printer="nobody"),
                       lambda d, t: d.update(template="printer"),
                       lambda d, t: d["months"][0].update(art={"file": "nope.png"})):
            with self.assertRaises(Problem):
                self.load(change)

    def test_transparent_art_cannot_cover_the_bleed(self):
        def change(d, tmp):
            Image.new("RGBA", (100, 100), (0, 0, 0, 0)).save(tmp / "a.png")
            d["cover"]["art"] = {"file": "a.png", "rights": "test"}

        with tempfile.TemporaryDirectory() as out:
            data = json.loads(SAMPLE.read_text())
            change(data, Path(out))
            path = Path(out) / "x.json"
            path.write_text(json.dumps(data))
            loaded = setfile.load_set(path)
            with self.assertRaises(Problem) as caught:
                build.build(*loaded, root=Path(out))
            self.assertIn("transparent", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
