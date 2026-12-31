# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy<2.3", "opencv-python-headless", "scipy"]
# ///
"""Cuts the figures out of the front, back and side images, matches their height and background color to the front, and lines them up as one turnaround.

Usage: ningyo run tools/model/line_up.py <front.png> <back.png> <sides.png> <output.png> [--back current row:front row,...] [--sides current row:front row,...]
The sides image shows 2 figures: the character's left on the left, and the character's right on the right. The order in the output is front, left, back, right.
The height is measured from the top of the hair to the soles of the feet. It prints the size ratio, so redraw an image whose ratio is far from 1.
Even when the figures are equally tall, the heights of the eyes, chin and hem differ between the views. Line them up once and read the rows of the same places in the output image. If you pass them to --back and --sides, the figures are stretched and shrunk smoothly, only vertically, to match the front.
"""

import argparse
import sys

import cv2
import numpy as np
from scipy import interpolate, ndimage

GAP, EDGE = 140, 150      # between figures, and from the edge of the image (pixels)


def people(path, count):
    """Return the figures in the image from left to right, as (image, area). The background is the background color connected to the edge of the image."""
    im = cv2.imread(path)
    if im is None:
        sys.exit(f"cannot read {path}")
    back = np.median(im[:20].reshape(-1, 3), axis=0)
    near, _ = ndimage.label(abs(im.astype(int) - back).max(2) <= 14)
    edge = np.unique(np.concatenate([near[0], near[-1], near[:, 0], near[:, -1]]))
    label, n = ndimage.label(~np.isin(near, edge[edge > 0]))
    size = ndimage.sum(label > 0, label, range(1, n + 1))
    big = [i + 1 for i in np.argsort(size)[::-1][:count] if size[i] > im.shape[0] * im.shape[1] * 0.02]
    if len(big) != count:
        sys.exit(f"{path}: expected {count} figures, but found only {len(big)}")
    out = []
    for i in big:
        on = label == i
        y, x = np.where(on)
        box = np.s_[y.min() : y.max() + 1, x.min() : x.max() + 1]
        out.append((x.min(), im[box], on[box]))
    return [(a, b) for _, a, b in sorted(out, key=lambda p: p[0])], back


def pairs(text):
    return [tuple(int(n) for n in p.split(":")) for p in text.split(",")]


def level(im, marks, tall):
    """Move the image only vertically, so that (current row, front row) in marks match. Rows are counted in the lined-up image."""
    now, want = np.array(sorted([(EDGE, EDGE), (EDGE + tall - 1, EDGE + tall - 1), *marks]), float).T - EDGE
    if (np.diff(now) <= 0).any() or (np.diff(want) <= 0).any():
        sys.exit("the order of the rows is reversed")
    rate = np.diff(want) / np.diff(now)
    print(f"  vertical stretch {rate.min():.2f} to {rate.max():.2f}")
    y = interpolate.PchipInterpolator(want, now)(np.arange(tall)).astype(np.float32)
    x = np.arange(im.shape[1], dtype=np.float32)
    return cv2.remap(im.astype(np.float32), *np.meshgrid(x, y), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
for name in ("front", "back", "sides", "out"):
    ap.add_argument(name)
ap.add_argument("--back", dest="back_rows", type=pairs, default=[])
ap.add_argument("--sides", dest="sides_rows", type=pairs, default=[])
a = ap.parse_args()
(front,), ground = people(a.front, 1)
(back,), _ = people(a.back, 1)
left, right = people(a.sides, 2)[0]
tall = front[0].shape[0]
row = []
for name, (im, on), marks in (("front", front, []), ("left", left, a.sides_rows), ("back", back, a.back_rows), ("right", right, a.sides_rows)):
    k = tall / im.shape[0]
    size = (round(im.shape[1] * k), tall)
    print(f"{name}: size ratio {k:.3f}")
    alpha = cv2.resize(on.astype(np.float32), size, interpolation=cv2.INTER_AREA)[..., None]
    one = cv2.resize(im, size, interpolation=cv2.INTER_LANCZOS4) * alpha + ground * (1 - alpha)
    row.append(level(one, marks, tall) if marks else one)
sheet = np.tile(ground, (tall + EDGE * 2, sum(p.shape[1] for p in row) + GAP * 3 + EDGE * 2, 1))
x = EDGE
for p in row:
    sheet[EDGE : EDGE + tall, x : x + p.shape[1]] = p
    x += p.shape[1] + GAP
cv2.imwrite(a.out, np.clip(sheet, 0, 255).round().astype(np.uint8))
print(f"{a.out}: {sheet.shape[1]}×{sheet.shape[0]}")
