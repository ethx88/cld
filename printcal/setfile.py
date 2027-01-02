"""Printer and template data, and calendar-set JSON: load and validate."""
import json
import math
import re
import stat
from pathlib import Path

from . import ROOT, Problem, art, dates, moon

ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ID_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*\Z")
KEYS = {"id", "title", "printer", "template", "size", "provider", "year", "start_month", "week_start", "holidays", "events",
        "theme", "cover", "months", "back", "written_by", "research", "moon_phases", "moon_timezone"}
ART_KEYS = {"placeholder", "file", "focus", "rights"}
DEFAULT_PRINTER = "printify"  # sets written before there was a second printer
FORMATS = {"png": "PNG", "jpg": "JPEG"}
ROLES = {"cover", "art", "grid", "month", "back"}
THEME = {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50", "rule": "#8C918C", "holiday": "#8A3B12"}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _positive(value):
    return _number(value) and value > 0


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _list(check, length=None):
    return lambda v: isinstance(v, list) and bool(v) and (length is None or len(v) == length) and all(map(check, v))


def _object(value):
    return isinstance(value, dict) and bool(value)


# field: (check, what the message asks for)
TEXT = (_text, "non-empty text")
PAIR = (_list(_positive, 2), "two positive numbers")
FORMAT = (lambda v: isinstance(v, str) and v in FORMATS, f"one of {sorted(FORMATS)}")
PRINTER = {"name": TEXT, "format": FORMAT, "max_bytes": (_count, "a positive integer")}
TEMPLATE = {"name": TEXT, "product": TEXT, "sizes": (_object, "a non-empty object")}
VARIANTS = {"variant_ids": (_list(_count), "a list of positive integers")}
SIZE = {"dpi": (_count, "a positive integer"), "canvas_px": (_list(_count, 2), "two positive integers"),
        "canvas_mm": PAIR, "trim_in": PAIR, "bleed_in": (lambda v: _number(v) and v >= 0, "a number, 0 or more"),
        "view_box": PAIR, "geometries": (_object, "a non-empty object"),
        "pages": (_list(_object), "a non-empty list of objects")}
PAGE = {"position": (lambda v: isinstance(v, str) and bool(ID_FILE.match(v)), "a file name (letters, digits, '_', '-')"),
        "role": (lambda v: isinstance(v, str) and v in ROLES, f"one of {sorted(ROLES)}"), "geometry": TEXT}
GEOMETRY = {"safe": (_list(_number, 4), "four numbers"),
            "keepout": (lambda v: isinstance(v, list) and all(map(_object, v)), "a list of objects")}
SHAPES = {"circle": {"cx": (_number, "a number"), "cy": (_number, "a number"), "r": (_positive, "a positive number")},
          "rect": {"box": (_list(_number, 4), "four numbers")}}


def _fields(where, value, fields):
    """Findings for the required `fields` of one JSON object."""
    if not isinstance(value, dict):
        return [f"{where}: must be an object"]
    return [f"{where}: missing '{key}'" if key not in value else f"{where}: '{key}' must be {wanted}"
            for key, (check, wanted) in fields.items() if key not in value or not check(value[key])]


def _stop(bad):
    if bad:
        raise Problem(bad)


def _read(path):
    name = path.relative_to(ROOT).as_posix()
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Problem(f"{name}: {error}")
    if not isinstance(value, dict):
        raise Problem(f"{name}: must be a JSON object")
    return name, value


def _check_size(where, spec):
    _stop(_fields(where, spec, SIZE))
    bad = []
    for name, geometry in spec["geometries"].items():
        at = f"{where}.geometries.{name}"
        found = _fields(at, geometry, GEOMETRY)
        bad += found
        for i, item in enumerate([] if found else geometry["keepout"]):
            shape = item.get("shape")
            if not (isinstance(shape, str) and shape in SHAPES):
                bad.append(f"{at}.keepout[{i}]: 'shape' must be one of {sorted(SHAPES)}")
            else:
                bad += _fields(f"{at}.keepout[{i}]", item, SHAPES[shape])
    for i, page in enumerate(spec["pages"]):
        at = f"{where}.pages[{i}]"
        bad += _fields(at, page, PAGE)
        if _text(page.get("geometry")) and page["geometry"] not in spec["geometries"]:
            bad.append(f"{at}: unknown geometry '{page['geometry']}'")
        month = page.get("month")
        if page.get("role") in ("art", "grid", "month") and not (type(month) is int and month in range(12)):
            bad.append(f"{at}: needs month 0..11")
        if "split" in page and not (_positive(page["split"]) and page["split"] < 1):
            bad.append(f"{at}: 'split' must be a number between 0 and 1")
        if "layout" in page and not (page["layout"] == "side" and page.get("role") == "month"):
            bad.append(f"{at}: 'layout' can only be 'side', on a month page")
    _stop(bad)
    positions = [p["position"] for p in spec["pages"]]
    if len(set(positions)) != len(positions):
        bad.append(f"{where}: repeated position names")
    want_px = [round(mm / 25.4 * spec["dpi"]) for mm in spec["canvas_mm"]]
    from_trim = [round((t + 2 * spec["bleed_in"]) * spec["dpi"]) for t in spec["trim_in"]]
    if not spec["canvas_px"] == want_px == from_trim:
        bad.append(f"{where}: canvas_px {spec['canvas_px']} disagrees with mm {want_px} / trim+bleed {from_trim}")
    _stop(bad)


TOLERANCE_PX = 1.0  # rounding of view-box units; a real change is larger


def _same(got, want):
    return len(got) == len(want) and all(abs(a - b) <= TOLERANCE_PX for a, b in zip(got, want))


def _values(shape, scale=1.0):
    values = shape["box"] if shape["shape"] == "rect" else [shape["cx"], shape["cy"], shape["r"]]
    return [v * scale for v in values]


def _face_findings(where, geometry, face, scale):
    """One config geometry against the standard's face, in print pixels."""
    bad = []
    safe = [round(v * scale, 2) for v in geometry["safe"]]
    if not _same(safe, face["safe"]):
        bad.append(f"{where}: safe is {safe} px, the standard says {face['safe']}")
    left = list(geometry["keepout"])
    for want in face["keepout"]:
        for item in left:
            if item["shape"] == want["shape"] and _same(_values(item, scale), _values(want)):
                left.remove(item)
                break
        else:
            bad.append(f"{where}: missing keep-out {want['shape']} {_values(want)} px")
    bad += [f"{where}: keep-out {item['shape']} {_values(item, scale)} px is not in the standard" for item in left]
    return bad


def _check_standard(where, spec, printer_id, template_id, size):
    """The printer's measured rules live apart from the config they check, in data/standards/."""
    path = ROOT / "data" / "standards" / printer_id / f"{template_id}.json"
    short = path.relative_to(ROOT).as_posix()
    if not path.is_file():
        raise Problem(f"standard: no {short}; record the printer's measured template there first")
    name, standard = _read(path)
    try:
        if not _text(standard["source"]):
            raise ValueError("'source' must say where the numbers come from")
        want = standard["sizes"][size]
        bad = [f"{where}: '{key}' is {spec[key]}, the standard says {want[key]}"
               for key in ("dpi", "canvas_px", "trim_in", "bleed_in") if spec[key] != want[key]]
        view_box = [v * 72 / want["dpi"] for v in want["canvas_px"]]
        if any(abs(a - b) > 0.01 for a, b in zip(spec["view_box"], view_box)):
            bad.append(f"{where}: 'view_box' is {spec['view_box']}, must be canvas_px * 72 / dpi = {view_box}")
        got = [(p["position"], p["role"], p.get("month") if p["role"] in ("art", "grid", "month") else None)
               for p in spec["pages"]]
        pages = [(key, role, month) for key, role, month, _ in want["pages"]]
        if got != pages:
            keys, wanted = [p[0] for p in got], [p[0] for p in pages]
            first = next((i for i, (a, b) in enumerate(zip(got, pages)) if a != b), min(len(got), len(pages)))
            bad.append(f"{where}.pages: {len(got)} pages, the standard says {len(pages)}; "
                       f"missing {sorted(set(wanted) - set(keys))}, unknown {sorted(set(keys) - set(wanted))}; "
                       f"first difference at pages[{first}]: {got[first:first + 1]} instead of {pages[first:first + 1]}")
        if not bad:
            pairs = dict.fromkeys((page["geometry"], entry[3]) for page, entry in zip(spec["pages"], want["pages"]))
            for geometry, face in pairs:
                bad += _face_findings(f"{where}.geometries.{geometry} (face '{face}')",
                                      spec["geometries"][geometry], want["faces"][face], want["dpi"] / 72)
    except (KeyError, TypeError, ValueError) as error:
        raise Problem(f"{name}: unusable for size {size}: {type(error).__name__} {error}")
    _stop(bad)


def load_template(printer_id, template_id, size):
    """Returns (template, spec) from data/printers/<printer>/; template["printer"] is that printer's record."""
    folder = ROOT / "data" / "printers"
    if not (ID.match(printer_id) and (folder / printer_id / "printer.json").is_file()):
        raise Problem(f"printer: no data/printers/{printer_id}/printer.json")
    path = folder / printer_id / f"{template_id}.json"
    if not (ID.match(template_id) and template_id != "printer" and path.is_file()):
        raise Problem(f"template: no data/printers/{printer_id}/{template_id}.json")
    printer_name, printer = _read(folder / printer_id / "printer.json")
    _stop(_fields(printer_name, printer, PRINTER))
    name, template = _read(path)
    _stop(_fields(name, template, TEMPLATE))
    providers = template.get("providers", {})
    if not isinstance(providers, dict):
        raise Problem(f"{name}: 'providers' must be an object")
    for key, provider in providers.items():
        _stop(_fields(f"{name}: providers.{key}", provider,
                      {"name": TEXT, "sizes": (_list(_text), "a list of size names")}))
    if "assumptions" in template and not (isinstance(template["assumptions"], list)
                                          and all(map(_text, template["assumptions"]))):
        raise Problem(f"{name}: 'assumptions' must be a list of texts")
    if not isinstance(size, str):
        raise Problem("size: use an exact text key from the local catalog")
    if size not in template["sizes"]:
        raise Problem(f"size: template {template_id} has {sorted(template['sizes'])}, not '{size}'")
    template["printer"] = {"id": printer_id, **printer}
    where = f"{name}: sizes.{size}"
    spec = template["sizes"][size]
    _stop(_fields(where, spec, VARIANTS))
    if "unverified" in spec:
        missing = spec["unverified"]
        if not _list(_text)(missing):
            raise Problem(f"{where}: 'unverified' must be a non-empty list of texts")
        raise Problem(f"template: {printer['name']} {template_id} {size} cannot be built, "
                      f"not verified yet: {', '.join(missing)}")
    # A size may override the printer's format and size limit; report those against the template file.
    _stop(_fields(where, spec, {key: PRINTER[key] for key in ("format", "max_bytes") if key in spec}))
    spec = {"format": printer["format"], "max_bytes": printer["max_bytes"], **spec}
    _check_size(where, spec)
    _check_standard(where, spec, printer_id, template_id, size)
    return template, spec


def _catalog_path(path, directory=False):
    """Catalog-only lstat preflight: never open/traverse an unsafe discovered path."""
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(mode):
        kind = "directory" if directory else "regular file"
        raise Problem(f"catalog: unsafe local path {path.relative_to(ROOT).as_posix()}; "
                      f"expected {kind} (no symlinks)")
    return True


def _catalog_dependencies(path):
    # load_template remains the validator; avoid automatic reads of unsafe
    # printer/standard paths. Missing files still get its normal diagnostics.
    _catalog_path(path.parent / "printer.json")
    standards = ROOT / "data" / "standards"
    if _catalog_path(standards, directory=True):
        printer_standard = standards / path.parent.name
        if _catalog_path(printer_standard, directory=True):
            _catalog_path(printer_standard / path.name)


def starter_template(printer_id, template_id, size):
    """Resolve only the explicit local tuple, with the same safe catalog preflight."""
    # Validate identifiers before constructing or inspecting any selected paths.
    if ID.fullmatch(printer_id) is None:
        raise Problem(f"printer: no data/printers/{printer_id}/printer.json")
    if ID.fullmatch(template_id) is None or template_id == "printer":
        raise Problem(f"template: no data/printers/{printer_id}/{template_id}.json")
    folder = ROOT / "data" / "printers"
    selected = folder / printer_id
    path = selected / f"{template_id}.json"
    if (_catalog_path(folder.parent, directory=True) and _catalog_path(folder, directory=True)
            and _catalog_path(selected, directory=True) and _catalog_path(selected / "printer.json")
            and _catalog_path(path)):
        _catalog_dependencies(path)
    # Missing regular paths still get the resolver's existing diagnostics.
    return load_template(printer_id, template_id, size)


def check_provider(template, printer_id, template_id, size, provider):
    """Check the selected provider's membership and size, without choosing one."""
    providers = template.get("providers", {})
    if provider not in providers or size not in providers[provider]["sizes"]:
        raise Problem(f"provider: '{provider}' does not offer {size}; see data/printers/{printer_id}/{template_id}.json")


def catalog_entries():
    """Discover direct local template/size records and validate each with load_template."""
    folder = ROOT / "data" / "printers"
    paths = []
    if _catalog_path(folder.parent, directory=True) and _catalog_path(folder, directory=True):
        for directory in sorted(folder.iterdir()):
            if stat.S_ISREG(directory.lstat().st_mode):
                continue  # ordinary non-directory files are not printer folders
            _catalog_path(directory, directory=True)
            paths.extend(p for p in directory.iterdir() if p.suffix == ".json" and p.name != "printer.json")
    if not paths:
        raise Problem("catalog: no local template files found under data/printers")
    entries = []
    for path in sorted(paths, key=lambda p: (p.parent.name, p.stem)):
        printer_id, template_id = path.parent.name, path.stem
        try:
            _catalog_path(path)
        except Problem as problem:
            # A nonregular .json or symlink must never be opened to find sizes.
            entries.append({"printer": printer_id, "template": template_id, "size": None,
                            "status": "blocked", "spec": None, "errors": problem.items})
            continue
        # Enumeration is not validation. Even a file whose sizes cannot be read
        # gets a row; load_template supplies the same diagnostic as a real set.
        sizes = None
        try:
            _, raw = _read(path)
            sizes = raw.get("sizes")
        except Problem:
            pass
        for size in sorted(sizes) if isinstance(sizes, dict) and sizes else [None]:
            entry = {"printer": printer_id, "template": template_id, "size": size,
                     "status": "blocked", "spec": None, "errors": []}
            try:
                _catalog_dependencies(path)
                template, spec = load_template(printer_id, template_id, size)
                entry.update(
                    status="valid",
                    spec={"printer_name": template["printer"]["name"], "template_name": template["name"],
                          "product": template["product"], "format": spec["format"],
                          "max_bytes": spec["max_bytes"], "dpi": spec["dpi"], "canvas_px": spec["canvas_px"],
                          "canvas_mm": spec["canvas_mm"], "trim_in": spec["trim_in"],
                          "bleed_in": spec["bleed_in"], "file_count": len(spec["pages"]),
                          "variant_ids": spec["variant_ids"],
                          "providers": [{"id": key, "name": provider["name"]}
                                        for key, provider in sorted(template.get("providers", {}).items())
                                        if size in provider["sizes"]]},
                )
            except Problem as problem:
                entry["errors"] = problem.items
            entries.append(entry)
    return entries


def _art(where, value, base, bad):
    if not isinstance(value, dict) or set(value) - ART_KEYS or ("file" in value) == ("placeholder" in value):
        bad.append(f"{where}: give either {{\"placeholder\": NAME}} or {{\"file\": PATH, \"rights\": TEXT}}")
    elif "placeholder" in value:
        if not isinstance(value["placeholder"], str) or value["placeholder"] not in art.PLACEHOLDERS:
            bad.append(f"{where}.placeholder: one of {sorted(art.PLACEHOLDERS)}")
    else:
        if not isinstance(value["file"], str):
            bad.append(f"{where}.file: path text")
        elif not (base / value["file"]).is_file():
            bad.append(f"{where}.file: {value['file']} not found next to the set file")
        # Only file-backed artwork consumes focus. Keep absence distinct from
        # null, and do not coerce values (including booleans or large integers).
        if "focus" in value:
            focus = value["focus"]
            if not (isinstance(focus, list) and len(focus) == 2
                    and all(type(v) in (int, float) and 0 <= v <= 1 for v in focus)):
                bad.append(f"{where}.focus: two numbers 0..1")
        return
    focus = value.get("focus") if isinstance(value, dict) else None
    if focus is not None and not (len(focus) == 2 and all(0 <= v <= 1 for v in focus)):
        bad.append(f"{where}.focus: two numbers 0..1")


def _check_set_shapes(data):
    """Report the container shapes used directly by load_set before dereferencing."""
    bad = []
    if not isinstance(data["cover"], dict):
        bad.append("cover: must be an object")
    months = data["months"]
    if not isinstance(months, list):
        bad.append("months: must be an array")
    else:
        bad += [f"months[{i}]: must be an object" for i, month in enumerate(months)
                if not isinstance(month, dict)]
    if "theme" in data and not isinstance(data["theme"], dict):
        bad.append("theme: must be an object")
    events = data.get("events", [])
    if isinstance(events, list):
        bad += [f"events[{i}]: must be an object" for i, event in enumerate(events)
                if not isinstance(event, dict)]
    elif not (isinstance(events, (dict, str)) and not events):
        # Empty {} and "" have historically meant no events. Preserve the
        # accepted raw values rather than normalizing content covered by hashes.
        bad.append("events: must be an array")
    _stop(bad)


def effective_set(data, year=None, start_month=None):
    """Exact effective set defaults used in the build digest; no validation or file reads."""
    data = dict(data)
    data["year"] = year if year is not None else data.get("year", 2027)
    data["start_month"] = start_month if start_month is not None else data.get("start_month", 1)
    data.setdefault("week_start", "sunday")
    data.setdefault("holidays", ["us"])
    data.setdefault("events", [])
    data.setdefault("back", {})
    data["theme"] = {**THEME, **data.get("theme", {})}
    return data


def load_set(path, year=None, start_month=None):
    path = Path(path)
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        raise Problem(f"{path}: {error}")
    if not isinstance(data, dict):
        raise Problem("set: must be a JSON object")
    bad = [f"unknown key '{k}'" for k in set(data) - KEYS]
    bad += [f"missing key '{k}'" for k in ("id", "title", "template", "size", "cover", "months", "written_by") if k not in data]
    if bad:
        raise Problem(bad)
    _check_set_shapes(data)
    data = effective_set(data, year, start_month)
    if not isinstance(data["id"], str) or ID.fullmatch(data["id"]) is None:
        bad.append("id: lowercase letters, digits and '-' only")
    if not (isinstance(data["year"], int) and 1900 <= data["year"] <= 2200):
        bad.append("year: integer 1900..2200")
    if type(data["start_month"]) is not int or not 1 <= data["start_month"] <= 12:
        # The effective month must have the same integer type as status and
        # handoff expect. Do not coerce JSON values or proceed to art checks.
        raise Problem(bad + ["start_month: integer 1..12"])
    if data["week_start"] not in ("sunday", "monday"):
        bad.append("week_start: 'sunday' or 'monday'")
    # No setdefault: the build hash covers the set data, so sets without the option stay unchanged.
    if not isinstance(data.get("moon_phases", False), bool):
        bad.append("moon_phases: true or false")
    if "moon_timezone" in data:
        try:
            moon.zone(data["moon_timezone"])
        except Problem as problem:
            bad += problem.items
    for key, value in data["theme"].items():
        if key not in THEME or not re.match(r"^#[0-9A-Fa-f]{6}$", str(value)):
            bad.append(f"theme.{key}: known keys {sorted(THEME)} with #RRGGBB values")
    if len(data["months"]) != 12:
        bad.append(f"months: need 12 entries in calendar order, got {len(data['months'])}")
    base = path.parent
    _art("cover.art", data["cover"].get("art"), base, bad)
    if not data["cover"].get("title"):
        bad.append("cover.title: required")
    for i, month in enumerate(data["months"]):
        _art(f"months[{i}].art", month.get("art"), base, bad)
    for i, event in enumerate(data["events"]):
        if not (re.match(r"^(\d{4}-)?\d\d-\d\d$", str(event.get("date"))) and event.get("label")):
            bad.append(f"events[{i}]: needs date (MM-DD or YYYY-MM-DD) and label")
    if bad:
        raise Problem(bad)
    printer = str(data.get("printer", DEFAULT_PRINTER))
    template, spec = load_template(printer, str(data["template"]), data["size"])
    provider = str(data.get("provider", ""))
    if provider:
        check_provider(template, printer, str(data["template"]), data["size"], provider)
    if data["holidays"] is None or isinstance(data["holidays"], (bool, int, float)):
        raise Problem("holidays: use a list of local holiday IDs, or [] for no holidays")
    dates.load_holidays(data["holidays"])
    dates.event_map(data["events"], [data["year"], data["year"] + 1])
    # Keep existing date/shape diagnostics first. The renderer requires
    # non-blank text, but accepted labels must stay byte-for-byte unchanged.
    _stop([f"events[{i}].label: non-empty text" for i, event in enumerate(data["events"])
           if not _text(event["label"])])
    # The glyph and printed-year checks consume strings. Keep all existing
    # validation precedence, the required title gate and authored values.
    text_bad = [f"cover.{key}: text" for key in ("title", "subtitle")
                if not isinstance(data["cover"].get(key, ""), str)]
    if isinstance(data["back"], dict):
        text_bad += [f"back.{key}: text" for key in ("title", "note")
                     if not isinstance(data["back"].get(key, ""), str)]
    else:
        text_bad.append("back: must be an object")
    text_bad += [f"months[{i}].caption: text" for i, month in enumerate(data["months"])
                 if not isinstance(month.get("caption", ""), str)]
    _stop(text_bad)
    # Preserve earlier validation and existing empty iterable spellings. This
    # guard is only for the evidence shape consumed by readiness, not its
    # contents, research selection, or approval.
    research = data.get("research")
    if isinstance(research, dict) and "evidence" in research:
        evidence = research["evidence"]
        if isinstance(evidence, list):
            _stop([f"research.evidence[{i}]: must be an object" for i, item in enumerate(evidence)
                   if not isinstance(item, dict)])
        elif not (isinstance(evidence, (str, dict)) and not evidence):
            raise Problem("research.evidence: must be an array")
    return data, template, spec, base
