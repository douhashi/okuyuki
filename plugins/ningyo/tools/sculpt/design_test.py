"""Checks the design sheet requirements (design.py) with generated PNGs and with real files, where available. Runs on standard Python only."""

import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from design import CORNER, EVEN, GRID, LIGHT, SHAPES, SPREAD, TINT, lines, problems
from places import ROOT

GREY = (236, 237, 242)


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def picture(width, height, colour=GREY, row=None, head=(8, 2, 0, 0, 0)):
    """A plain PNG. If row(y) is given, it replaces that row, including the filter number."""
    plain = b"\0" + bytes(colour) * width
    raw = b"".join((row and row(y)) or plain for y in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, *head)) + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b"")


class Originals(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name)

    def look(self, name, data):
        (self.at / name).write_bytes(data)
        return problems(self.at / name)

    def test_accepts_images_that_meet_the_requirements(self):
        for name, size in (("turnaround.png", (4000, 2000)), ("face.png", (2000, 2000)), ("expressions.png", (2100, 1400)), ("gestures.png", (2048, 1360)), ("accessory-ring.png", (2100, 1400))):
            self.assertEqual(self.look(name, picture(*size)), [], name)
        self.assertEqual(self.look("face.png", picture(1900, 1900, (*GREY, 255), head=(8, 6, 0, 0, 0))), [])

    def test_size_and_ratio(self):
        self.assertRegex(" ".join(self.look("turnaround.png", picture(3000, 1500))), "^the height is 1500 pixels. Make it at least 1900 pixels")
        self.assertRegex(" ".join(self.look("turnaround.png", picture(2000, 2000))), r"^the aspect ratio \(width ÷ height\) is 1.00.*1.7 to 2.3")
        self.assertRegex(" ".join(self.look("face.png", picture(1899, 1899))), "^the height is 1899 pixels")
        self.assertRegex(" ".join(self.look("gestures.png", picture(1200, 800))), "^the width is 1200 pixels")
        self.assertRegex(" ".join(self.look("accessory-ring.png", picture(2000, 2000))), "^the aspect ratio.*1.4 to 1.6")
        self.assertEqual(len(self.look("face.png", picture(1, 2))), 2)

    def test_background(self):
        dark, tinted = picture(2000, 2000, (90, 90, 90)), picture(2000, 2000, (220, 240, 238))
        self.assertRegex(" ".join(self.look("face.png", dark)), "the background color in the top left corner is RGB 90, 90, 90. .*light gray.*top right")
        self.assertRegex(" ".join(self.look("face.png", tinted)), "the difference between the RGB values at 16 or less")
        self.assertRegex(" ".join(self.look("face.png", picture(2000, 2000, (255, 255, 255)))), "light gray")
        # A pattern or a figure reaches only the top right corner
        half = b"\0" + bytes(GREY) * 1955 + bytes((40, 30, 30)) * 45
        self.assertRegex(" ".join(self.look("face.png", picture(2000, 2000, row=lambda y: half))), "^the background in the top right corner is not plain")
        # A thin white line at the edge and a shadow in the bottom corners are not checked
        edge = b"\0" + bytes((254,) * 3) * 2000
        self.assertEqual(self.look("face.png", picture(2000, 2000, row=lambda y: edge if y < 9 or y > 1500 else None)), [])

    def test_unreadable_images(self):
        good = picture(2000, 2000)
        flipped = bytearray(good)
        flipped[len(good) // 2] ^= 1
        short = picture(2000, 2000).replace(struct.pack(">II", 2000, 2000), struct.pack(">II", 2000, 2001))
        for data, reason in ((b"", "not a PNG"), (b"RIFF....WEBP", "not a PNG"), (good[:-20], "cut off partway|broken"), (bytes(flipped), "broken"), (short, "broken")):
            self.assertRegex(" ".join(self.look("face.png", data)), reason)
        for head in ((16, 2, 0, 0, 0), (8, 3, 0, 0, 0), (8, 0, 0, 0, 0), (8, 2, 0, 0, 1)):
            self.assertRegex(" ".join(self.look("face.png", picture(8, 8, head=head))), "^not a PNG in 8-bit RGB or RGBA")
        # The declared size and the length of the content differ
        lying = good[:16] + struct.pack(">II", 2000, 1950) + good[24:29] + struct.pack(">I", zlib.crc32(b"IHDR" + struct.pack(">II", 2000, 1950) + good[24:29])) + good[33:]
        self.assertEqual(self.look("face.png", lying), ["the file is broken"])

    def test_undoes_the_filters(self):
        import random

        want = [[random.Random(y).randrange(256) for _ in range(12)] for y in range(5)]
        raw, up = b"", [0] * 12
        for kind, line in enumerate(want):
            left, corner = [0] * 3 + line[:-3], [0] * 3 + up[:-3]
            near = lambda a, b, c: min((a, b, c), key=lambda v: abs(a + b - c - v))  # when equally near, the order is left, up, upper left
            guess = [[0] * 12, left, up, [(a + b) // 2 for a, b in zip(left, up)], [near(*v) for v in zip(left, up, corner)]][kind]
            raw += bytes([kind, *((v - g) % 256 for v, g in zip(line, guess))])
            up = line
        self.assertEqual([list(v) for v in lines(raw, 12, 3, 5)], want)

    def test_has_the_same_requirements_as_the_document(self):
        text = (ROOT / "docs/character-design.md").read_text(encoding="utf-8")
        part = text.split("### Requirements checked by the tools\n")[1].split("\n### ")[0]
        shape = lambda names, rule: f"| {names} | {rule[0].capitalize()} of {rule[1]:,} pixels or more | {rule[2]} to {rule[3]} |"
        for line in (
            shape("`turnaround.png`", SHAPES["turnaround.png"]),
            shape("`face.png`", SHAPES["face.png"]),
            shape("`expressions.png`, `gestures.png`, `accessory-<accessory>.png`", GRID),
            f"All of R, G and B are between {LIGHT[0]} and {LIGHT[1]}",
            f"the difference between the largest and the smallest is {TINT} or less",
            f"{EVEN:.0%} or more of the pixels are within {SPREAD} of the median color",
            f"{CORNER[0]:.1%} to {CORNER[1]:.0%} from the edges",
        ):
            self.assertIn(line, part)


if __name__ == "__main__":
    unittest.main()
