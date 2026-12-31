# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Places part of the turnaround and the same part of the model, captured in the same pose and from the same direction, side by side at the same scale. Use it to compare enlarged textures of the clothes, hair and shoes.

Usage: ningyo run tools/model/beside_art.py <art.json> <capture folder> <output.png> <view>:<left>,<top>,<right>,<bottom> ... [--scale <how many pixels show 1 pixel of the turnaround>]
The capture folder must have 00.png to 03.png, captured with `tools/shoot.ts` in the order art-front, art-left, art-back, art-right.
A view is a name in views of art.json, or its number in that order (0 to 3). The area is given in pixels of the turnaround.
"""

import argparse
import json
from pathlib import Path

from PIL import Image

TALL = 1.8  # the height from the feet that the art-* framings of the viewer show (m)
GAP = 6


def main():
    p = argparse.ArgumentParser()
    p.add_argument("art", type=Path)
    p.add_argument("shots", type=Path)
    p.add_argument("out")
    p.add_argument("areas", nargs="+")
    p.add_argument("--scale", type=float, default=2.0)
    a = p.parse_args()
    art = json.loads(a.art.read_text())
    sheet = Image.open(a.art.parent / art["image"]).convert("RGB")
    names, k = list(art["views"]), art["metres_per_pixel"]
    pairs = []
    for area in a.areas:
        name, box = area.split(":")
        i = names.index(name) if name in names else int(name)
        x0, y0, x1, y1 = map(float, box.split(","))
        shot = Image.open(a.shots / f"{i:02}.png").convert("RGB")
        per = shot.height / TALL  # number of pixels per 1m
        middle = art["views"][names[i]]["middle"]
        at = lambda x, y: (shot.width / 2 + (x - middle) * k * per, shot.height - (art["ground"] - y) * k * per)
        size = round((x1 - x0) * a.scale), round((y1 - y0) * a.scale)
        pairs.append([sheet.resize(size, Image.Resampling.LANCZOS, (x0, y0, x1, y1)), shot.crop([round(v) for v in (*at(x0, y0), *at(x1, y1))]).resize(size, Image.Resampling.LANCZOS)])  # outside the frame becomes black
    wide = sum(im.width + GAP for pair in pairs for im in pair)
    out = Image.new("RGB", (wide, max(pair[0].height for pair in pairs)), "white")
    x = 0
    for pair in pairs:
        for im in pair:
            out.paste(im, (x, 0))
            x += im.width + GAP
    out.save(a.out)
    print(a.out, out.size)


main()
