"""Contact sheets: the calendar as it hangs (picture above grid), plain and with print guides."""
from PIL import Image, ImageDraw

from .render import font

CELL = 640


def _guides(thumb, spec, geometry):
    image = thumb.convert("RGB")
    draw = ImageDraw.Draw(image)
    k = image.width / spec["view_box"][0]
    bleed = spec["bleed_in"] * 72 * k
    draw.rectangle([bleed, bleed, image.width - bleed, image.height - bleed], outline="#000000", width=2)
    geo = spec["geometries"][geometry]
    draw.rectangle([v * k for v in geo["safe"]], outline="#1565C0", width=2)
    for item in geo["keepout"]:
        if item["shape"] == "circle":
            box = [item["cx"] - item["r"], item["cy"] - item["r"], item["cx"] + item["r"], item["cy"] + item["r"]]
            draw.ellipse([v * k for v in box], outline="#D50000", width=3)
        else:
            draw.rectangle([v * k for v in item["box"]], outline="#D50000", width=3)
    return image


def _coil(draw, x, y, width):
    for i in range(30):
        cx = x + (i + 0.5) * width / 30
        draw.rounded_rectangle([cx - 3, y - 11, cx + 3, y + 11], 3, outline="#444444", width=2)


def _sheet(spec, info, thumbs, guides):
    pages = spec["pages"]
    units, by_month = [], {}
    for entry in pages:
        if entry["role"] in ("art", "grid"):
            if entry["month"] not in by_month:
                by_month[entry["month"]] = []
                units.append(by_month[entry["month"]])
            by_month[entry["month"]].append(entry)
        else:
            units.append([entry])
    units = [sorted(u, key=lambda e: e["role"] == "grid") for u in units]
    h = round(CELL * spec["canvas_px"][1] / spec["canvas_px"][0])
    cell_h = max(len(u) for u in units) * (h + 6) + 44
    cols = 4
    sheet = Image.new("RGB", (cols * (CELL + 24) + 24, -(-len(units) // cols) * cell_h + 24), "#9A9A9A")
    draw = ImageDraw.Draw(sheet)
    label = font("Inter", 600, 20)
    for n, unit in enumerate(units):
        x, y = 24 + (n % cols) * (CELL + 24), 24 + (n // cols) * cell_h
        draw.text((x, y), " + ".join(e["position"] for e in unit), font=label, fill="#111111")
        for i, entry in enumerate(unit):
            thumb = thumbs[entry["position"]]
            if guides:
                thumb = _guides(thumb, spec, entry["geometry"])
            sheet.paste(thumb.resize((CELL, h), Image.LANCZOS), (x, y + 30 + i * (h + 6)))
        if len(unit) > 1:
            _coil(draw, x, y + 30 + h + 3, CELL)
    return sheet


def write(folder, spec, info, thumbs):
    folder.mkdir()
    _sheet(spec, info, thumbs, False).save(folder / "contact.png")
    _sheet(spec, info, thumbs, True).save(folder / "contact-guides.png")
