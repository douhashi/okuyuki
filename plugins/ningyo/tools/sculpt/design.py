"""Checks whether the design sheets (turnaround, face, expressions, gestures and the accessory samples) meet the requirements for being measured in the later steps. Runs on standard Python only.

The source of truth for the requirements is docs/character-design.md#requirements-checked-by-the-tools, and this file has the same values. design_test.py checks that they do not differ from the document.
It does not judge how good the images look or whether the figures overlap. `ningyo model:ready` calls it.
"""

import math
import statistics
import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {2: 3, 6: 4}  # of the PNG color types, RGB and RGBA
GRID = ("width", 1900, 1.4, 1.6)  # an image with 3 columns and 2 rows
# For each design sheet: the side whose size is checked, its lower limit (pixels), and the lower and upper limits of the aspect ratio (width ÷ height). Names not listed here are accessory samples
SHAPES = {
    "turnaround.png": ("height", 1900, 1.7, 2.3),
    "face.png": ("height", 1900, 0.9, 1.1),
    "expressions.png": GRID,
    "gestures.png": GRID,
}
# The background color. The range of brightness, the upper limit of the tint (the difference between the largest and smallest of RGB), the upper limit of the distance from the median, and the lowest ratio of pixels within that distance
LIGHT, TINT, SPREAD, EVEN = (215, 250), 16, 8, 0.95
# Where the background is checked: the two top corners, between these ratios from the edge. The very edge may have a thin white line, and the bottom corners may have feet or shadows
CORNER = (0.015, 0.04)


class Unreadable(Exception):
    """Why the file cannot be read as a PNG."""


def png(data):
    """(width, height, bytes per pixel, the unpacked rows). Unreadable if the file is broken or in a format that is not supported."""
    if not data.startswith(SIGNATURE):
        raise Unreadable("not a PNG")
    at, head, packed, ended = len(SIGNATURE), None, [], False
    while at + 12 <= len(data) and not ended:
        size, kind = struct.unpack(">I4s", data[at : at + 8])
        body, crc = data[at + 8 : at + 8 + size], data[at + 8 + size : at + 12 + size]
        if len(crc) < 4 or zlib.crc32(kind + body) != int.from_bytes(crc):
            raise Unreadable("the file is broken")
        if kind == b"IHDR" and size == 13:
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            packed.append(body)
        ended = kind == b"IEND"
        at += 12 + size
    if head is None or not ended:
        raise Unreadable("the file is cut off partway")
    width, height, depth, colour, _, _, interlace = head
    if depth != 8 or colour not in CHANNELS or interlace:
        raise Unreadable("not a PNG in 8-bit RGB or RGBA (without interlacing)")
    step = CHANNELS[colour]
    want = height * (1 + width * step)
    try:
        # Do not unpack more than the declared size
        raw = zlib.decompressobj().decompress(b"".join(packed), want + 1)
    except zlib.error:
        raise Unreadable("the file is broken") from None
    if not want or len(raw) != want:
        raise Unreadable("the file is broken")
    return width, height, step, raw


def lines(raw, stride, step, count):
    """The first count rows from the top, as pixels with the filter undone."""
    before = bytearray(stride)
    for y in range(count):
        start = y * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        if kind > 4:
            raise Unreadable("the file is broken")
        for i in range(stride) if kind else ():
            left = line[i - step] if i >= step else 0
            up = before[i]
            if kind == 1:
                guess = left
            elif kind == 2:
                guess = up
            elif kind == 3:
                guess = (left + up) >> 1
            else:
                corner = before[i - step] if i >= step else 0
                a, b, c = abs(up - corner), abs(left - corner), abs(left + up - 2 * corner)
                guess = left if a <= b and a <= c else up if b <= c else corner
            line[i] = (line[i] + guess) & 255
        yield line
        before = line


def ground(width, height, step, raw):
    """What does not meet the requirements in the background of the two top corners."""
    near, far = (math.ceil(height * k) for k in CORNER)
    x0, x1 = (math.ceil(width * k) for k in CORNER)
    rows = list(lines(raw, width * step, step, far))[near:]
    bad = []
    for name, start, end in (("top left", x0, x1), ("top right", width - x1, width - x0)):
        pixels = [tuple(row[x * step : x * step + 3]) for row in rows for x in range(start, end)]
        middle = [round(statistics.median(p[c] for p in pixels)) for c in range(3)]
        shown = f"the background color in the {name} corner is RGB {', '.join(map(str, middle))}"
        if not all(LIGHT[0] <= v <= LIGHT[1] for v in middle):
            bad.append(f"{shown}. Make each value {LIGHT[0]} to {LIGHT[1]}, a light gray")
        if max(middle) - min(middle) > TINT:
            bad.append(f"{shown}. Keep the difference between the RGB values at {TINT} or less, without a tint")
        even = sum(all(abs(v - m) <= SPREAD for v, m in zip(p, middle)) for p in pixels) / len(pixels)
        if even < EVEN:
            bad.append(f"the background in the {name} corner is not plain (pixels of almost the same color: {even:.0%}. Make it {EVEN:.0%} or more)")
    return bad


def problems(path):
    """What does not meet the requirements in one design sheet. Empty if there is nothing."""
    side, least, low, high = SHAPES.get(path.name, GRID)
    try:
        width, height, step, raw = png(path.read_bytes())
        size = {"width": width, "height": height}[side]
        bad = [f"the {side} is {size} pixels. Make it at least {least} pixels"] if size < least else []
        if not low <= width / height <= high:
            bad.append(f"the aspect ratio (width ÷ height) is {width / height:.2f} ({width}×{height}). Make it {low} to {high}")
        # An image so small that a corner does not have even one pixel has no background to check
        return bad + (ground(width, height, step, raw) if min(width, height) >= 100 else [])
    except Unreadable as e:
        return [str(e)]
