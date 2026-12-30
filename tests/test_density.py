"""Read back physical density from actual generated-format raster files."""
import io
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from PIL import Image, TiffImagePlugin

from printcal import build


def raster(fmt, exif=None):
    buf = io.BytesIO()
    options = {"dpi": (300, 300)}
    if exif is not None:
        options["exif"] = exif
    Image.new("RGB", (32, 24), (53, 92, 137)).save(buf, fmt, **options)
    return buf.getvalue()


def png_density(raw, density):
    # Change or remove just the pHYs chunk; retain pixel data unchanged.
    result = bytearray(raw[:8])
    pos = 8
    found = 0
    while pos < len(raw):
        size = int.from_bytes(raw[pos:pos + 4], "big")
        end = pos + size + 12
        if raw[pos + 4:pos + 8] == b"pHYs":
            found += 1
            if density is not None:
                chunk = b"pHYs" + struct.pack(">IIB", *density)
                result.extend(struct.pack(">I", len(chunk) - 4) + chunk
                              + struct.pack(">I", zlib.crc32(chunk) & 0xffffffff))
        else:
            result.extend(raw[pos:end])
        pos = end
    assert found == 1 and pos == len(raw)
    return bytes(result)


def jpeg_density(raw, density):
    # Pillow emits JFIF as its first APP0 segment in these fixtures.
    assert raw[:4] == b"\xff\xd8\xff\xe0"
    end = 4 + int.from_bytes(raw[4:6], "big")
    assert raw[6:11] == b"JFIF\0" and end >= 18
    if density is None:
        return raw[:2] + raw[end:]
    return raw[:13] + struct.pack(">BHH", *density) + raw[18:]


class PhysicalDensity(unittest.TestCase):
    def check_file(self, fmt, raw, expected, original=None):
        name = f"face.{fmt}"
        spec = {"format": fmt, "pages": [{"position": "face"}],
                "canvas_px": [32, 24], "dpi": 300, "max_bytes": 100_000}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / name
            path.write_bytes(raw)
            findings = build.verify_files(folder, spec)
            if expected:
                self.assertEqual(findings, [])
            else:
                self.assertEqual(len(findings), 1, findings)
                self.assertTrue(findings[0].startswith(f"{name}: DPI"), findings)
            if original is not None:
                # Correct physical metadata must not bypass the existing
                # content digest, even when dimensions and pixels agree.
                with Image.open(io.BytesIO(raw)) as actual, Image.open(io.BytesIO(original)) as before:
                    self.assertEqual(actual.tobytes(), before.tobytes())
                path.write_bytes(original)
                old_hash = build.sha(path)
                path.write_bytes(raw)
                hash_findings = build.verify_files(folder, spec, {name: old_hash})
                self.assertEqual(hash_findings, findings + (
                    [] if raw == original else [f"{name}: changed after it was built"]))

    def test_png_absolute_density_and_rounding_on_each_axis(self):
        original = raster("PNG")
        for density, expected in [
            ((11811, 11811, 1), True),
            ((11811, 5906, 1), False),
            ((5906, 11811, 1), False),
            ((5906, 5906, 1), False),
            (None, False),
            ((11811, 11811, 0), False),
            ((11811, 0, 1), False),
            ((11792, 11830, 1), True),
            ((11811, 11791, 1), False),
            ((11811, 11831, 1), False),
        ]:
            with self.subTest(density=density):
                self.check_file("png", png_density(original, density), expected, original)

    def test_jpeg_absolute_jfif_density_in_inches_and_centimeters(self):
        original = raster("JPEG")
        for density, expected in [
            ((1, 300, 300), True),
            ((1, 300, 150), False),
            ((1, 150, 300), False),
            ((1, 150, 150), False),
            (None, False),
            ((0, 300, 300), False),
            ((1, 300, 0), False),
            ((2, 118, 118), True),
            ((2, 118, 59), False),
        ]:
            with self.subTest(density=density):
                self.check_file("jpg", jpeg_density(original, density), expected, original)

    def test_exif_only_is_not_generated_jpeg_density(self):
        for x, y in [(300, 150), (150, 300), (300, 300)]:
            with self.subTest(x=x, y=y):
                exif = Image.Exif()
                exif[0x011a] = TiffImagePlugin.IFDRational(x)
                exif[0x011b] = TiffImagePlugin.IFDRational(y)
                exif[0x0128] = 2  # inch
                original = raster("JPEG", exif)
                raw = jpeg_density(original, None)
                with Image.open(io.BytesIO(raw)) as image:
                    self.assertNotIn("jfif_unit", image.info)
                    self.assertEqual((image.getexif()[0x011a], image.getexif()[0x011b]), (x, y))
                # Even physically valid isotropic EXIF-only output does not
                # satisfy the generated JPEG format contract.
                self.check_file("jpg", raw, False, original)
