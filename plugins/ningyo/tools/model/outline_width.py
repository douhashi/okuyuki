# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy<2.3", "pillow"]
# ///
"""Measures the outline width of front images at each height, with the hair width as 1. Compares the shoulder width and height of the design sheet and the finished model.
For clothes with wide sleeves, it also measures how far the outer line bulges out (positive) and in (negative) from the straight line between the shoulder tip and the cuff, with the hair width as 1.

Usage: ningyo run tools/model/outline_width.py <image.png> ... [--at 1.3,1.5,1.75] [--box left,top,right,bottom] [--sheet <output.png>]
The images must have a plain background and show only one figure from the front, without removable accessories. When capturing, pass hide=all to tools/shoot.ts.
A height is a distance down from the top of the head, in multiples of the hair width. The shoulder tip is the outline at the first height, and the cuff is the first place below it where the outline is widest.
--box is the area (pixels) that cuts one figure out of an image with several figures. It is used for all images. --sheet lines up the images with the same hair width and the same top of the head, and draws lines at the measured heights.
"""

import argparse

import numpy as np
from PIL import Image, ImageDraw

UNIT = 360      # how many pixels wide the hair is when the images are lined up


def outline(im):
    """The row of the top of the head, the hair width, the hair center, the width of each row, and the left and right ends of each row."""
    a = np.asarray(im).astype(int)
    back = np.median(a[:20].reshape(-1, 3), axis=0)
    on = abs(a - back).max(axis=2) > 14
    top = int(np.flatnonzero(on.sum(axis=1) > 8)[0])
    ends = [(k[0], k[-1]) if len(k := np.flatnonzero(row)) else (0, 0) for row in on[top:]]
    width = np.array([r - l for l, r in ends], float)
    # The hair is round, and its width and height are almost the same. Using the width measured only at the top of the head as a guide, take the maximum down to that height
    hair = width[: int(width[: int(len(on) * 0.11)].max())].max()
    return top, hair, sum(ends[int(hair * 0.8)]) / 2, width, np.array(ends, float)


def bulge(ends, center, hair, start):
    """For the left and right sides, the largest outward and inward distance of the outer line from the straight line between the shoulder tip (row start) and the cuff, and the position of the cuff. A side whose sleeve does not widen is not returned."""
    out = []
    for side, sign in ((0, -1), (1, 1)):
        x = (ends[:, side] - center) * sign
        # So that small waves in the line are not mistaken for a maximum, look a little further down, and treat a row as the cuff only when no row there is wider
        ahead = int(hair * 0.15)
        cuff = next((i for i in range(start + 1, len(x) - ahead) if x[i] > x[start] and x[i] >= x[i : i + ahead].max()), None) if start < len(x) else None
        if cuff is None:
            continue
        run, rise = cuff - start, x[cuff] - x[start]
        off = (x[start : cuff + 1] - x[start] - rise * np.arange(run + 1) / run) * run / np.hypot(run, rise) / hair
        out.append((("left", "right")[side], off.max(), off.min(), x[cuff] / hair, cuff / hair))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("images", nargs="+")
    p.add_argument("--at", default="1.3,1.5,1.75")
    p.add_argument("--box", type=lambda s: tuple(map(int, s.split(","))))
    p.add_argument("--sheet")
    a = p.parse_args()
    heights = [float(v) for v in a.at.split(",")]
    size = int(UNIT * 2.6), int(UNIT * (max(heights) + 0.5))
    tiles = []
    for path in a.images:
        im = Image.open(path).convert("RGB")
        im = im.crop(a.box) if a.box else im
        top, hair, center, width, ends = outline(im)
        print(path, f"hair width {hair:.0f}px", *(f"{h}: {width[int(h * hair)] / hair:.2f}" if h * hair < len(width) else f"{h}: outside the image" for h in heights))
        for name, out, dent, x, y in bulge(ends, center, hair, int(heights[0] * hair)):
            print(f"  sleeve on the {name} of the image: bulge {out:.3f}, dent {dent:.3f}, cuff x {x:.2f}, height {y:.2f}")
        s = hair / UNIT
        tile = im.transform(size, Image.Transform.AFFINE, (s, 0, center - 1.3 * hair, 0, s, top - 0.15 * hair), Image.Resampling.BICUBIC, fillcolor=im.getpixel((0, 0)))
        for h in heights:
            y = int((h + 0.15) * UNIT)
            ImageDraw.Draw(tile).line((0, y, tile.width, y), fill=(220, 60, 60))
        tiles.append(tile)
    if a.sheet:
        sheet = Image.new("RGB", (size[0] * len(tiles), size[1]))
        for i, tile in enumerate(tiles):
            sheet.paste(tile, (size[0] * i, 0))
        sheet.save(a.sheet)


main()
