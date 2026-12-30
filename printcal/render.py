"""Draws one print file as two layers: a full-bleed background and a content layer
(text, rules, panels) that must stay inside the safe area."""
from functools import lru_cache

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFont

from . import ROOT, Problem, art, dates

PAD = 6  # view-box units (1/72 in) kept between content and the safe line
MIN_PT = 6.0


@lru_cache(maxsize=None)
def font(family, weight, px):
    face = ImageFont.truetype(str(ROOT / "fonts" / f"{family}.ttf"), px)
    if family == "Inter":
        face.set_variation_by_axes([14, weight])
    else:
        face.set_variation_by_axes([72, weight, 0, 0])
    return face


def missing_glyphs(text, family="Inter"):
    face = font(family, 400, 40)
    blank = face.getmask("\uffff")
    notdef = (blank.size, bytes(blank))
    out = []
    for char in sorted(set(text)):
        mask = face.getmask(char)
        if not char.isspace() and (mask.size, bytes(mask)) == notdef:
            out.append(char)
    return out


def allowed_mask(spec, geometry):
    """White where content may be drawn: inside the safe box, outside every keep-out."""
    size = tuple(spec["canvas_px"])
    k = size[0] / spec["view_box"][0]
    geo = spec["geometries"][geometry]
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    x0, y0, x1, y1 = geo["safe"]
    draw.rectangle([round(x0 * k), round(y0 * k), round(x1 * k) - 1, round(y1 * k) - 1], fill=255)
    for item in geo["keepout"]:
        if item["shape"] == "circle":
            cx, cy, r = item["cx"] * k, item["cy"] * k, item["r"] * k
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=0)
        else:
            draw.rectangle([v * k for v in item["box"]], fill=0)
    return mask


def outside_safe(content, mask):
    """Bounding box of content pixels outside the allowed area, or None."""
    alpha = content.getchannel("A")
    return ImageChops.subtract(alpha, mask).point(lambda v: 255 if v > 8 else 0).getbbox()


class Page:
    def __init__(self, spec, geometry, theme):
        self.spec, self.theme = spec, theme
        self.size = tuple(spec["canvas_px"])
        self.k = self.size[0] / spec["view_box"][0]
        self.geo = spec["geometries"][geometry]
        self.background = Image.new("RGBA", self.size, theme["paper"])
        self.content = Image.new("RGBA", self.size, (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.content)

    def box(self):
        """Usable rectangle in view-box units: safe minus padding, pulled back from keep-outs."""
        x0, y0, x1, y1 = self.geo["safe"]
        middle = (y0 + y1) / 2
        for item in self.geo["keepout"]:
            top, bottom = (item["cy"] - item["r"], item["cy"] + item["r"]) if item["shape"] == "circle" else item["box"][1::2]
            if (top + bottom) / 2 > middle:
                y1 = min(y1, top)
            else:
                y0 = max(y0, bottom)
        return [x0 + PAD, y0 + PAD, x1 - PAD, y1 - PAD]

    def px(self, value):
        return round(value * self.k)

    def rect(self, box, **style):
        self.draw.rectangle([self.px(v) for v in box], **style)

    def line(self, a, b, width, fill):
        self.draw.line([self.px(a[0]), self.px(a[1]), self.px(b[0]), self.px(b[1])], fill=fill, width=max(1, self.px(width)))

    def face(self, pt, weight=400, family="Inter"):
        if pt < MIN_PT:
            raise Problem(f"text would be {pt:.1f} pt, below the {MIN_PT} pt minimum")
        return font(family, weight, self.px(pt))

    def width(self, text, pt, weight=400, family="Inter"):
        return self.face(pt, weight, family).getlength(text) / self.k

    def text(self, x, y, text, pt, weight=400, fill=None, anchor="ls", family="Inter"):
        self.draw.text((self.px(x), self.px(y)), text, font=self.face(pt, weight, family),
                       fill=fill or self.theme["ink"], anchor=anchor)

    def fit(self, text, width, pt, weight=400, family="Inter", floor=MIN_PT):
        """Largest size <= pt at which one line fits; never truncates."""
        while pt >= floor:
            if self.width(text, pt, weight, family) <= width:
                return pt
            pt -= 0.5
        raise Problem(f"'{text}' does not fit in {width / 72:.1f} in at {floor} pt")

    def wrap(self, text, width, pt, max_lines):
        lines = []
        for word in text.split():
            joined = f"{lines[-1]} {word}" if lines else word
            if lines and self.width(joined, pt) <= width:
                lines[-1] = joined
            else:
                lines.append(word)
        if len(lines) > max_lines or any(self.width(l, pt) > width for l in lines):
            return None
        return lines

    def flatten(self):
        return Image.alpha_composite(self.background, self.content).convert("RGB")


def title_panel(page, title, subtitle):
    x0, y0, x1, y1 = page.box()
    width = (x1 - x0) * 0.82
    pt = page.fit(title, width - 40, 46, 600, "Fraunces", floor=18)
    sub = page.fit(subtitle, width - 40, 15, 500) if subtitle else 0
    height = pt * 1.25 + (sub * 2 if subtitle else 0) + 28
    mid = (x0 + x1) / 2
    top = y1 - height - 12
    page.rect([mid - width / 2, top, mid + width / 2, top + height], fill=page.theme["paper"])
    page.text(mid, top + 14 + pt * 0.95, title, pt, 600, anchor="ms", family="Fraunces")
    if subtitle:
        page.text(mid, top + 14 + pt * 1.25 + sub * 1.4, subtitle, sub, 500, page.theme["accent"], "ms")


def tag(page, text, corner_top):
    """Small label in a panel at the left edge of the usable box."""
    x0, y0, x1, y1 = page.box()
    pt = page.fit(text, x1 - x0 - 24, 11, 500)
    width, height = page.width(text, pt, 500) + 16, pt * 2
    top = y0 if corner_top else y1 - height
    page.rect([x0, top, x0 + width, top + height], fill=page.theme["paper"])
    page.text(x0 + 8, top + height / 2, text, pt, 500, anchor="lm")


def moon_symbol(page, cx, cy, phase, radius=4.5):
    """Northern-hemisphere symbols: the dark part of the disc is inked. Drawn 4x and scaled for smooth edges."""
    r, edge = page.px(radius), max(1, page.px(0.7))
    size, big = 2 * r + 2, 4
    tile = Image.new("RGBA", (size * big, size * big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    box = [big, big, (size - 1) * big, (size - 1) * big]
    ink = page.theme["ink"]
    draw.ellipse(box, fill=page.theme["paper"])
    if phase == "New Moon":
        draw.ellipse(box, fill=ink)
    elif phase == "First Quarter":  # right half lit
        draw.pieslice(box, 90, 270, fill=ink)
    elif phase == "Last Quarter":  # left half lit
        draw.pieslice(box, 270, 90, fill=ink)
    draw.ellipse(box, outline=ink, width=edge * big)
    page.content.alpha_composite(tile.resize((size, size), Image.LANCZOS), (page.px(cx) - size // 2, page.px(cy) - size // 2))


def grid(page, box, year, month, data, labels, moons=None, compact=False):
    """Month grid inside `box`. Returns the cells exactly as drawn."""
    x0, y0, x1, y1 = box
    theme = page.theme
    weeks = dates.month_weeks(year, month, data["week_start"])
    # Header sizes; compact leaves the rows of a short page room for their labels.
    title_pt, year_pt, gap, name_dy, head = (18, 13, 4, 9, 13) if compact else (30, 20, 14, 10, 17)
    page.text(x0, y0 + title_pt, dates.MONTH_NAMES[month - 1], title_pt, 600, theme["accent"], family="Fraunces")
    page.text(x1, y0 + title_pt, str(year), year_pt, 400, theme["ink"], "rs", "Fraunces")
    head_top = y0 + title_pt + gap
    names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    if data["week_start"] == "monday":
        names = names[1:] + names[:1]
    cw = (x1 - x0) / 7
    for col, name in enumerate(names):
        page.text(x0 + col * cw + cw / 2, head_top + name_dy, name.upper(), 9, 600, anchor="ms")
    top = head_top + head
    rh = (y1 - top) / len(weeks)
    cells = []
    for row, week in enumerate(weeks):
        for col, day in enumerate(week):
            if not day:
                continue
            left, upper = x0 + col * cw, top + row * rh
            found = labels.get((year, month, day), [])
            page.text(left + 5, upper + 16, str(day), 13, 600, theme["holiday"] if found else theme["ink"])
            _labels(page, found, left + 4, upper + 20, cw - 8, rh - 22)
            phase = (moons or {}).get((year, month, day))
            if phase:  # top right corner, level with the day number; labels start below it
                moon_symbol(page, left + cw - 9.5, upper + 11, phase)
            cells.append({"row": row, "col": col, "day": day, "labels": list(found), "moon": phase})
    for row in range(len(weeks) + 1):
        page.line((x0, top + row * rh), (x1, top + row * rh), 0.7, theme["rule"])
    for col in range(8):
        page.line((x0 + col * cw, top), (x0 + col * cw, y1), 0.7, theme["rule"])
    return cells


def _labels(page, labels, x, y, width, height):
    """Holiday text under the day number; shrinks, then fails. Never drops a label."""
    if not labels:
        return
    for pt in (8, 7.5, 7, 6.5, 6):
        lines = []
        for label in labels:
            wrapped = page.wrap(label, width, pt, 3)
            if wrapped is None:
                break
            lines += wrapped
        else:
            if len(lines) * pt * 1.2 <= height * 0.7:
                for i, line in enumerate(lines):
                    page.text(x, y + (i + 1) * pt * 1.2, line, pt, 500, page.theme["holiday"])
                return
    raise Problem(f"labels {labels} do not fit in one day cell")


def back(page, data, months):
    """Title, note and a twelve-month overview, all above the label area."""
    x0, y0, x1, y1 = page.box()
    theme = page.theme
    title = data["back"].get("title") or data["cover"]["title"]
    pt = page.fit(title, x1 - x0, 26, 600, "Fraunces", floor=14)
    page.text((x0 + x1) / 2, y0 + pt, title, pt, 600, theme["accent"], "ms", "Fraunces")
    note = data["back"].get("note", "")
    top = y0 + pt + 12
    if note:
        page.text((x0 + x1) / 2, top + 10, note, page.fit(note, x1 - x0, 11), anchor="ms")
        top += 24
    cw, rh = (x1 - x0) / 4, (y1 - top) / 3
    initials = ["S", "M", "T", "W", "T", "F", "S"]
    if data["week_start"] == "monday":
        initials = initials[1:] + initials[:1]
    for i, (year, month) in enumerate(months):
        left, upper = x0 + (i % 4) * cw + 8, top + (i // 4) * rh + 6
        step = (cw - 16) / 7
        line = min(17, (rh - 34) / 6)
        page.text(left, upper + 12, f"{dates.MONTH_NAMES[month - 1]} {year}", 11, 600, theme["accent"])
        for col, letter in enumerate(initials):
            page.text(left + col * step + step / 2, upper + 25, letter, 7, 600, anchor="ms")
        for row, week in enumerate(dates.month_weeks(year, month, data["week_start"])):
            for col, day in enumerate(week):
                if day:
                    page.text(left + col * step + step / 2, upper + 25 + (row + 1) * line, str(day), 8, anchor="ms")


def render(entry, data, spec, base, labels, months, moons=None):
    """Returns (Page, info) for one template page entry."""
    page = Page(spec, entry["geometry"], data["theme"])
    role = entry["role"]
    info = {"position": entry["position"], "role": role, "geometry": entry["geometry"]}
    # A month page is picture above grid, or, on short wide pages, picture left of grid.
    side = entry.get("layout") == "side"
    if role in ("cover", "art", "month"):
        value = data["cover"]["art"] if role == "cover" else data["months"][entry["month"]]["art"]
        seed = 12 if role == "cover" else entry["month"]
        size = page.size
        if role == "month":
            split = entry.get("split", 0.45)
            size = (round(size[0] * split), size[1]) if side else (size[0], round(size[1] * split))
        picture, info["source_dpi"] = art.picture(value, base, size, seed, spec["dpi"])
        page.background.paste(picture, (0, 0))
        info["placeholder"] = "placeholder" in value
    if role == "cover":
        title_panel(page, data["cover"]["title"], data["cover"].get("subtitle", ""))
    if role == "art":
        year, month = months[entry["month"]]
        caption = data["months"][entry["month"]].get("caption", "")
        if caption:
            tag(page, caption, corner_top=False)
    if info.get("placeholder"):
        # Keeps a preview from being mistaken for finished art.
        tag(page, "Placeholder art - not for sale", corner_top=True)
    if role in ("grid", "month"):
        year, month = months[entry["month"]]
        box = page.box()
        if role == "month":
            edge = 0 if side else 1
            box[edge] = max(box[edge], spec["view_box"][edge] * entry.get("split", 0.45) + PAD)
        info.update(year=year, month=month, cells=grid(page, box, year, month, data, labels, moons,
                                                       compact=side))
    if role == "back":
        back(page, data, months)
    return page, info
