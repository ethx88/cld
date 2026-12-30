"""Full-bleed pictures: self-drawn placeholders, or a supplied file cropped to cover the canvas."""
import colorsys
import math
import random

from PIL import Image, ImageDraw, ImageOps

from . import Problem


def _rgb(h, s, v):
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h % 1, s, v))


def hills(size, seed):
    """Layered hills and a sun, drawn from scratch; the hue moves with the seed."""
    w, h = size[0] // 3, size[1] // 3
    rng = random.Random(seed)
    hue = (0.58 - seed * 0.083) % 1
    column = Image.new("RGB", (1, h))
    for y in range(h):
        column.putpixel((0, y), _rgb(hue, 0.35 * (1 - y / h), 0.96))
    image = column.resize((w, h))
    draw = ImageDraw.Draw(image)
    r, x, y = h * 0.11, w * rng.uniform(0.2, 0.8), h * rng.uniform(0.22, 0.38)
    draw.ellipse([x - r, y - r, x + r, y + r], fill=_rgb(hue + 0.55, 0.45, 1.0))
    for layer in range(3):
        base, phase, waves = h * (0.55 + 0.13 * layer), rng.uniform(0, 6.3), rng.uniform(1.0, 2.6)
        points = [(px, base + h * 0.07 * math.sin(phase + waves * 6.283 * px / w)) for px in range(0, w + 8, 8)]
        draw.polygon(points + [(w + 8, h), (0, h)], fill=_rgb(hue + 0.33 + 0.04 * layer, 0.42, 0.68 - 0.16 * layer))
    return image.resize(size, Image.LANCZOS)


PLACEHOLDERS = {"hills": hills}


def picture(value, base, size, seed, dpi):
    """Returns (RGBA canvas-sized picture, effective dpi of the source or None)."""
    if "placeholder" in value:
        return PLACEHOLDERS[value["placeholder"]](size, seed).convert("RGBA"), None
    path = base / value["file"]
    try:
        with Image.open(path) as source:
            if source.mode.startswith(("I", "F")):
                # Pillow clips these to white on conversion instead of scaling them.
                raise Problem(f"{value['file']}: 16/32-bit image (mode {source.mode}); save it as 8-bit RGB")
            source = ImageOps.exif_transpose(source).convert("RGBA")
    except OSError as error:
        raise Problem(f"{value['file']}: cannot read image ({error})")
    if source.getchannel("A").getextrema()[0] < 255:
        raise Problem(f"{value['file']}: has transparent pixels, so it cannot cover the bleed")
    scale = max(size[0] / source.width, size[1] / source.height)
    focus = tuple(value.get("focus", [0.5, 0.5]))
    return ImageOps.fit(source, size, Image.LANCZOS, centering=focus), dpi / scale
