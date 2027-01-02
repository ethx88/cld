"""check and build: everything a set needs before anyone looks at it."""
import calendar
import datetime as dt
import hashlib
import json
import math
import re
import shutil
import stat
import tempfile
from pathlib import Path

from PIL import Image

from . import ROOT, Problem, dates, moon, preview, promotion, render, setfile

LOW_DPI = 250
YEARS = re.compile(r"\b((?:19|20)\d\d)(?:\s*[-\u2013/]\s*(\d{4}|\d\d)\b)?")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def plan(data):
    """Months of the calendar and the labels on every date."""
    months = [dates.month_of(data["year"], data["start_month"], i) for i in range(12)]
    years = sorted({y for y, _ in months})
    rules = dates.load_holidays(data["holidays"])
    labels = {}
    for source in (dates.holiday_map(rules, years), dates.event_map(data["events"], years)):
        for day, names in source.items():
            if day.year in years:
                have = labels.setdefault((day.year, day.month, day.day), [])
                have += [n for n in names if n not in have]
    return months, rules, labels


def moons(data, months):
    """{(year, month, day): phase} for the months shown, or {} when the set leaves moon phases off."""
    if not data.get("moon_phases", False):
        return {}
    (first_year, first_month), (last_year, last_month) = months[0], months[-1]
    found = moon.phase_map(dt.date(first_year, first_month, 1),
                           dt.date(last_year, last_month, calendar.monthrange(last_year, last_month)[1]),
                           data.get("moon_timezone", moon.DEFAULT_TIMEZONE))
    return {(d.year, d.month, d.day): phase for d, phase in found.items()}


def texts(data):
    yield "cover.title", data["cover"]["title"]
    yield "cover.subtitle", data["cover"].get("subtitle", "")
    for key in ("title", "note"):
        yield f"back.{key}", data["back"].get(key, "")
    for i, month in enumerate(data["months"]):
        yield f"months[{i}].caption", month.get("caption", "")
    for i, event in enumerate(data["events"]):
        yield f"events[{i}].label", event["label"]


def check(data):
    bad = []
    for where, text in texts(data):
        for family in ("Inter", "Fraunces") if where.endswith("title") else ("Inter",):
            missing = render.missing_glyphs(text, family)
            if missing:
                bad.append(f"{where}: the {family} font cannot draw {missing}")
    if bad:
        raise Problem(bad)
    moons(data, plan(data)[0])


def printed_years(text):
    """Years written in printed text; '2027-28' counts as 2027 and 2028."""
    found = set()
    for first, second in YEARS.findall(text):
        found.add(int(first))
        if second:
            found.add(int(second) if len(second) == 4 else int(first[:2] + second))
    return found


def year_gaps(data):
    """Typed years do not follow --year/--start-month, so compare them with the grids."""
    want = {dates.month_of(data["year"], data["start_month"], i)[0] for i in range(12)}
    shown = "-".join(map(str, sorted(want)))
    gaps, cover = [], set()
    for where, text in texts(data):
        if where.startswith("events"):
            continue  # an event such as "Class of 2030" is not the calendar's year
        found = printed_years(text)
        if where.startswith("cover."):
            cover |= found
        elif found - want:
            gaps.append(f"{where}: prints {sorted(found - want)} but the grids are {shown}")
    if cover and cover != want:
        gaps.append(f"cover: prints year {sorted(cover)} but the grids are {shown}")
    return gaps


def readiness(data):
    """Reasons a set may not be sold yet; build allows them, package does not."""
    gaps = year_gaps(data)
    research = data.get("research") or {}
    for who in ("buyer", "user"):
        if not str(research.get(who) or "").strip():
            gaps.append(f"research.{who}: who is it")
    evidence = research.get("evidence", [])
    for kind in ("use", "buyer", "counter"):
        if not any(e.get("kind") == kind for e in evidence):
            gaps.append(f"research.evidence: no '{kind}' evidence")
    for i, item in enumerate(evidence):
        if not all(str(item.get(k) or "").strip() for k in ("source", "date", "observation", "limitation")) or not str(item.get("source")).startswith("https://"):
            gaps.append(f"research.evidence[{i}]: needs https source, date, observation, limitation")
    if len({e.get("source") for e in evidence}) < 2:
        gaps.append("research.evidence: need at least two different pages")
    if not (research.get("selection") or {}).get("by") == "owner":
        gaps.append("research.selection: the owner has not chosen this idea")
    for where, value in [("cover.art", data["cover"]["art"])] + [(f"months[{i}].art", m["art"]) for i, m in enumerate(data["months"])]:
        if "placeholder" in value:
            gaps.append(f"{where}: placeholder art")
        elif not str(value.get("rights") or "").strip():
            gaps.append(f"{where}.rights: say who made the picture and why it may be sold")
    return gaps


def verify_files(folder, spec, hashes=None):
    """Reads the finished files back: exact set, pixels, mode, DPI, size."""
    bad = []
    want = {f"{p['position']}.{spec['format']}" for p in spec["pages"]}
    have = {p.name for p in folder.iterdir()}
    if have != want:
        bad.append(f"files: missing {sorted(want - have)}, unexpected {sorted(have - want)}")
    for name in sorted(want & have):
        path = folder / name
        with Image.open(path) as image:
            image.load()
            if image.format != setfile.FORMATS[spec["format"]]:
                bad.append(f"{name}: {image.format} data, expected {setfile.FORMATS[spec['format']]}")
            if list(image.size) != spec["canvas_px"]:
                bad.append(f"{name}: {image.size} px, expected {spec['canvas_px']}")
            if image.mode != "RGB":
                bad.append(f"{name}: mode {image.mode}, expected opaque RGB")
            dpi = image.info.get("dpi")
            # Generated JPEGs carry absolute JFIF density. An EXIF-only
            # readback may report X for both axes, hiding an invalid Y.
            if image.format == "JPEG" and image.info.get("jfif_unit") not in (1, 2):
                bad.append(f"{name}: DPI requires absolute JFIF density (inch or cm)")
            elif not (isinstance(dpi, (tuple, list)) and len(dpi) == 2
                      and all(isinstance(axis, (int, float)) and not isinstance(axis, bool)
                              and math.isfinite(axis) and axis > 0 and round(axis) == spec["dpi"]
                              for axis in dpi)):
                bad.append(f"{name}: DPI {dpi}, expected {spec['dpi']} on both axes (X and Y)")
        if path.stat().st_size > spec["max_bytes"]:
            bad.append(f"{name}: over {spec['max_bytes']} bytes")
        if hashes and sha(path) != hashes[name]:
            bad.append(f"{name}: changed after it was built")
    return bad


def draw_pages(data, spec, base, months, rules, labels, phases, bad, warnings):
    """Draws each page and runs its layout gates; findings are added to `bad` and `warnings`."""
    for entry in spec["pages"]:
        name = entry["position"]
        try:
            page, meta = render.render(entry, data, spec, base, labels, months, phases)
        except Problem as error:
            raise Problem([f"{name}: {item}" for item in error.items])
        where = render.outside_safe(page.content, render.allowed_mask(spec, entry["geometry"]))
        if where:
            bad.append(f"{name}: text or panel outside the safe area / in a keep-out, pixels {where}")
        if page.background.getchannel("A").getextrema()[0] != 255:
            bad.append(f"{name}: background does not cover the whole bleed")
        if "cells" in meta:
            bad += [f"{name}: {m}" for m in dates.check_cells(meta["cells"], meta["year"], meta["month"], data["week_start"], rules, data["events"])]
            want = {d: p for (y, m, d), p in phases.items() if (y, m) == (meta["year"], meta["month"])}
            drawn = {c["day"]: c["moon"] for c in meta["cells"] if c.get("moon")}
            if drawn != want:
                bad.append(f"{name}: moon phases drawn {drawn}, expected {want}")
        if (meta.get("source_dpi") or LOW_DPI) < LOW_DPI:
            warnings.append(f"{name}: art is only {meta['source_dpi']:.0f} dpi at print size")
        yield name, page, meta


def check_layout(data, spec, base):
    """The layout gates of build without writing files; returns the warnings."""
    months, rules, labels = plan(data)
    bad, warnings = [], []
    for _ in draw_pages(data, spec, base, months, rules, labels, moons(data, months), bad, warnings):
        pass
    if bad:
        raise Problem(bad)
    return warnings


def preserve_review_sheet(final, work, digest):
    """Keep the editable sheet in a freshly rendered, identical-digest build."""
    if final.is_symlink():
        raise Problem("build: cannot preserve review in a symlinked build directory")
    sheet = final / "review-blank.json"
    try:
        mode = sheet.lstat().st_mode
    except FileNotFoundError:
        return
    except OSError as error:
        raise Problem(f"build: cannot inspect review sheet: {error}")
    if not stat.S_ISREG(mode):
        raise Problem(f"build: review sheet is not a regular file: {sheet}")

    manifest_path = final / "manifest.json"
    try:
        if not stat.S_ISREG(manifest_path.lstat().st_mode):
            raise Problem("build: cannot preserve review without a regular previous manifest")
        previous = json.loads(manifest_path.read_text())
    except (OSError, ValueError) as error:
        raise Problem(f"build: cannot read previous manifest to preserve review: {error}")
    if not isinstance(previous, dict) or previous.get("hash") != digest:
        raise Problem("build: cannot preserve review for a different full build digest")

    # Carry the user's editable file, not a parsed/rewritten verdict, into
    # the validated staging directory before removing the old build.
    target = work / sheet.name
    try:
        shutil.copy2(sheet, target, follow_symlinks=False)
        if not stat.S_ISREG(target.lstat().st_mode):
            raise Problem("build: staged review sheet is not a regular file")
    except OSError as error:
        raise Problem(f"build: cannot preserve review sheet: {error}")


def build(data, template, spec, base, root=ROOT, log=lambda text: None):
    check(data)
    months, rules, labels = plan(data)
    phases = moons(data, months)
    parent = root / "build" / f"{data['id']}-{data['year']}-{data['start_month']:02d}"
    parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".work-", dir=parent))
    try:
        files = work / "files"
        files.mkdir()
        bad, warnings, info, thumbs = [], [], {}, {}
        for name, page, meta in draw_pages(data, spec, base, months, rules, labels, phases, bad, warnings):
            flat = page.flatten()
            options = {"quality": 95, "subsampling": 0} if spec["format"] == "jpg" else {}
            flat.save(files / f"{name}.{spec['format']}", dpi=(spec["dpi"], spec["dpi"]), **options)
            thumbs[name] = flat.resize((flat.width // 5, flat.height // 5), Image.LANCZOS)
            info[name] = {k: v for k, v in meta.items() if k not in ("cells", "position")}
            log(name)
        bad += verify_files(files, spec)
        if bad:
            raise Problem(bad)
        hashes = {p.name: sha(p) for p in sorted(files.iterdir())}
        # The verdict is bound to this: the print files and the whole set file (research, rights, author...).
        digest = hashlib.sha256(json.dumps([hashes, data], sort_keys=True).encode()).hexdigest()
        preview.write(work / "preview", spec, info, thumbs)
        manifest = {"id": data["id"], "title": data["title"], "printer": template["printer"]["id"], "template": data["template"], "size": data["size"],
                    "provider": data.get("provider"), "variant_ids": spec["variant_ids"], "year": data["year"],
                    "start_month": data["start_month"], "hash": digest, "files": hashes, "pages": info,
                    "warnings": warnings, "not_ready": readiness(data), "assumptions": template.get("assumptions", [])}
        (work / "manifest.json").write_text(json.dumps(manifest, indent=1))
        final = parent / digest[:12]
        if final.exists() or final.is_symlink():
            preserve_review_sheet(final, work, digest)
        # Prepare the final mode before moving any prior verified artifact.
        work.chmod(0o755)
        promotion.promote(work, final, kind="build")
        (parent / "latest").write_text(final.name)
        return final, manifest
    finally:
        if work.exists():
            shutil.rmtree(work)
