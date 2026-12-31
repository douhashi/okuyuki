# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Puts captured images into one image, with one row for each folder. Use it to compare before and after a fix, one above the other.

Usage: ningyo run tools/contact_sheet.py <output.png> <folder> ... [--frames <name pattern>] [--crop <x>,<y>,<width>] ... [--width <width of one image>]
The columns are the images with the same name in all folders. Use --frames to narrow them down, like 'happy-clasp/*'.
--crop cuts out a square part of the image and enlarges it. x and y are the center position and width is the size of the square, all as ratios to the width and height of the image (0 to 1).
If you pass one, it is used for all columns. If you pass as many as there are columns, each column uses its own.
"""

import argparse
import sys
from fnmatch import fnmatch
from pathlib import Path

from PIL import Image, ImageDraw

BAR = 22


def cut(im, crop, width):
    if crop:
        x, y, w = crop
        half = w * im.width / 2
        im = im.crop([round(v) for v in (x * im.width - half, y * im.height - half, x * im.width + half, y * im.height + half)])
    return im.resize((width, round(width * im.height / im.width)), Image.Resampling.LANCZOS)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("folders", nargs="+", type=Path)
    p.add_argument("--frames", default="*")
    p.add_argument("--crop", action="append", default=[], type=lambda s: tuple(map(float, s.split(","))))
    p.add_argument("--width", type=int, default=360)
    a = p.parse_args()
    found = [{str(f.relative_to(d)) for f in d.rglob("*.png")} for d in a.folders]
    names = sorted(n for n in set.intersection(*found) if fnmatch(n, a.frames))
    if not names:
        sys.exit("no image is in all of the folders")
    if len(a.crop) not in (0, 1, len(names)):
        sys.exit(f"pass --crop once, or as many times as there are columns ({len(names)})")
    crops = a.crop * len(names) if len(a.crop) == 1 else a.crop or [None] * len(names)
    rows = [[cut(Image.open(d / n).convert("RGB"), c, a.width) for n, c in zip(names, crops)] for d in a.folders]
    tall = [max(im.height for im in r) + BAR for r in rows]
    sheet = Image.new("RGB", (a.width * len(names), sum(tall)), "white")
    draw = ImageDraw.Draw(sheet)
    top = 0
    for d, r, h in zip(a.folders, rows, tall):
        for i, (n, im) in enumerate(zip(names, r)):
            draw.text((a.width * i + 4, top + 4), f"{d.name}: {n}", fill="black", font_size=13)
            sheet.paste(im, (a.width * i, top + BAR))
        top += h
    sheet.save(a.out)
    print(a.out, f"rows: {len(a.folders)}, columns: {len(names)}")


main()
