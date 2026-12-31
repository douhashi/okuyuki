# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Reads the cross sections of the head reference (the output of face_fit.py) and prints tables of the face shape (half width at each height, and depth for each height × direction).

Usage: ningyo run tools/sculpt/face_table.py <settings JSON> <head reference.npz>
The output is a draft of HEAD (width) and FRONT (depth) in the face.py of each model. It does not include the fine bumps of the nose and lips. The eye openings are treated as covered by a surface stretched between the edges of the eyelids.
From build/, call closed, which closes the top of the head and the chin tip.
The value for directly sideways (90 degrees) is the one where the head is cut in front of the ears. The width above the ears is hidden by hair in the design sheets, so correct it by hand to fit inside the hair.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import RBFInterpolator, make_smoothing_spline

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from face_fit import EAR, rims

TURN = np.arange(0, 91, 15)  # columns of the table: the direction from the front (degrees)
# Rows of the table: the height from the chin tip (m). Finer at the chin and around the mouth, where the shape changes quickly
RISE = np.r_[0, 0.004, 0.008, 0.016, 0.025, 0.034, 0.041, 0.048, np.arange(0.055, 0.120, 0.008), np.arange(0.134, 0.200, 0.015)]


def tables(config, head):
    """(width table [height, half width], depth table [height, depth for each direction…], error of the fitted surface in mm)"""
    marks = json.loads(Path(config).read_text())["body"]["face"]["marks"]
    z = np.load(head)
    v, f = z["skin/v"].astype(float), z["skin/f"]
    a, b, c = (v[f[:, k]] for k in range(3))
    n = np.cross(b - a, c - a)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)

    # Half width: the end at each height of the surface up to the front of the ears. Bumps at the base of the ears are smoothed
    links = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    links = links[(v[links, 2] > EAR).all(1)]
    p, q = v[links[:, 0]], v[links[:, 1]]

    def edge(y):
        cross = (p[:, 1] < y) != (q[:, 1] < y)
        t = (y - p[cross, 1]) / (q[cross, 1] - p[cross, 1])
        return (p[cross, 0] + (q[cross, 0] - p[cross, 0]) * t).max()

    ys = np.arange(marks["chin"] + 0.002, v[links, 1].max() - 0.001, 0.0025)
    keep = (ys < marks["ear"] + 0.005) | (ys > marks["brow"] + 0.003)
    wide = make_smoothing_spline(ys[keep], np.array([edge(y) for y in ys])[keep], lam=1e-9)
    width = lambda y: np.maximum(wide(np.clip(y, ys[0], ys[-1])), 1e-4)

    # Points on the surface that faces forward. The part that curls into the mouth, the nose and the inside of the eye openings are left out
    share = [(1 / 3, 1 / 3), (0.6, 0.2), (0.2, 0.6), (0.2, 0.2)]
    at = np.concatenate([a * (1 - s - t) + b * s + c * t for s, t in share])
    x, y, deep = np.abs(at[:, 0]), at[:, 1], at[:, 2]
    eye = np.mean(marks["eye"], 0)
    mouth = (np.abs(y - marks["mouth"]) < 0.0035) & (x < 0.028) & (deep < marks["tip"] - 0.030)
    nose = (x < 0.0125) & (y > marks["mouth"] + 0.009) & (y < eye[1] + 0.005)
    ok = (np.tile(n[:, 2], len(share)) > 0.05) & (deep > EAR) & (x < width(y)) & (y > ys[0]) & (y < ys[-1]) & ~mouth & ~nose
    rim = min((r for r in rims(f) if v[r, 0].min() > 0.01), key=lambda r: np.hypot(*(v[r, :2].mean(0) - eye)))
    r = v[rim]
    order = np.argsort(np.arctan2(r[:, 1] - eye[1], r[:, 0] - eye[0]))
    loop = r[order, :2]

    def inside(x, y):
        hit = np.zeros(len(x), bool)
        for (x0, y0), (x1, y1) in zip(loop, np.roll(loop, -1, 0)):
            hit ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / ((y1 - y0) or 1e-12) + x0)
        return hit

    ok &= ~inside(x, y)
    gx, gy = (t.ravel() for t in np.meshgrid(np.arange(loop[:, 0].min(), loop[:, 0].max(), 0.002), np.arange(loop[:, 1].min(), loop[:, 1].max(), 0.002)))
    within = inside(gx, gy)
    lid = RBFInterpolator(r[:, :2], r[:, 2], kernel="thin_plate_spline", smoothing=1e-6)(np.c_[gx, gy][within])
    x, y, deep = np.r_[x[ok], gx[within]], np.r_[y[ok], gy[within]], np.r_[deep[ok], lid]

    # Fit a smooth surface on the plane of direction and height. Left and right are treated as the same, so the mirrored points are used too
    turn = np.arcsin(np.clip(x / width(y), 0, 1)) * 0.07
    flat = np.concatenate([np.c_[turn, y], np.c_[-turn, y]])
    _, first = np.unique(np.round(flat / 0.0012).astype(int), axis=0, return_index=True)
    surface = RBFInterpolator(flat[first], np.r_[deep, deep][first], kernel="thin_plate_spline", smoothing=1e-7, neighbors=80)
    miss = np.abs(surface(np.c_[turn, y]) - deep) * 1000
    rows = marks["chin"] + RISE
    rows = rows[rows < ys[-1]]
    front = [surface(np.c_[np.radians(TURN) * 0.07, np.full(len(TURN), h)]) for h in rows]
    return np.c_[rows, width(rows)], np.c_[rows, front], miss


def closed(config, head):
    """Tables for the whole way around the head, closed to one point at the top of the head and at the chin tip. (width table [height, half width, center line of the back], depth table [height, depth for each direction…])

    Above the forehead, where the table of the front surface gets coarse, and for the center line of the back, the reference is sliced at each height and read.
    """
    wide, front, _ = tables(config, head)
    z = np.load(head)
    skin, skull = (z[f"{k}/v"].astype(float) for k in ("skin", "back_of_head"))
    v = np.concatenate([skin, skull])
    f = np.concatenate([z["skin/f"], z["back_of_head/f"] + len(skin)])
    links = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    p, q = v[links[:, 0]], v[links[:, 1]]

    def ring(y):
        """The points of the slice at height y."""
        cross = (p[:, 1] < y) != (q[:, 1] < y)
        a, b = p[cross], q[cross]
        return a + (b - a) * ((y - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]

    chin, top = wide[0, 0], v[:, 1].max() + 0.0004
    keep = wide[:, 0] < chin + 0.70 * (top - chin)
    wide, front = wide[keep], front[keep]
    tip = front[0, 1] - 0.008  # depth at which the surface closes at the chin tip
    nape = chin + 0.14 * (top - chin)  # below this the back is the neck, so connect it straight to the chin tip
    head = [[chin - 0.0004, 0.00002, tip]]
    face = [[chin - 0.0004, *np.linspace(tip + 0.004, tip + 0.001, len(TURN))]]
    for (y, a), row in zip(wide[1:], front[1:]):
        k = min((y - chin) / (nape - chin), 1)
        back = tip * (1 - k) + ring(max(y, nape))[:, 2].min() * k
        head.append([y, a, min(back, row[-1] - 0.004)])
        face.append(row)
    # From the forehead up, read only the front and back of the middle, and go around to the sides with an ellipse. The rows get finer toward the top
    turn = np.cos(np.radians(TURN))
    for y in top - (top - wide[-1, 0]) * np.array([0.72, 0.5, 0.32, 0.18, 0.08, 0.03, 0.008]):
        c = ring(y)
        a, near, far = np.abs(c[:, 0]).max(), c[:, 2].max(), c[:, 2].min()
        side = 0.3 * (near + far) - 0.004
        head.append([y, a, far])
        face.append([y, *(side + (near - side) * turn)])
    end = (near + far) / 2
    head.append([top, 0.00002, end])
    face.append([top, *[end] * len(TURN)])
    return np.array(head), np.array(face, float)


def main(config, head):
    wide, front, miss = tables(config, head)
    print(f"error of the fitted surface: median {np.median(miss):.2f}mm, 95% {np.percentile(miss, 95):.2f}mm")
    print("\n# height, half width")
    for h, a in wide:
        print(f"    [{h:.4f}, {a:.4f}],")
    print("\n# height, depth at " + ", ".join(map(str, TURN)) + " degrees from the front")
    for h, *row in front:
        print(f"    [{h:.4f}, " + ", ".join(f"{q:.4f}" for q in row) + "],")


if __name__ == "__main__":
    main(*sys.argv[1:3])
