# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Fits the shared head reference (the one head.py cut out of Vita) to the outline, the profile and the positions of the eyes, nose and mouth in the design sheets, and makes the head and expression reference of a character.

Usage: ningyo run tools/sculpt/face_fit.py <settings JSON> <shared head reference.glb> <output.npz>
Only what the design sheets decide (the four corners of the eyes, the nose tip, the mouth, the chin, the outline width, the profile line) is fitted to them. What they do not show (the depth of the eyes, the roundness of the cheeks, the curve of the eyelids) keeps the shape of the reference.
Comparing the finished face with this reference from all directions shows depth mistakes that the front image alone does not show. The expression movements are written through the same deformation.
If the error after fitting is outside the limits, it exits with 1.
"""

import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.interpolate import RBFInterpolator, make_smoothing_spline

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from drawing import Drawing
from quality import Glb, verdict

EAR = -0.015  # depth of the border that leaves out the ears and what is behind them (m)
# Limits after fitting (mm)
LIMITS = {"eye corner error (max)": 0.1, "outline error (mean)": 1.0, "profile error (mean)": 1.0}


def load(path):
    """The shared head reference. {part: (vertices, faces, movement of each expression)}"""
    glb = Glb(path)
    out = {}
    for node in glb.g["nodes"]:
        mesh = glb.g["meshes"][node["mesh"]]
        piece = mesh["primitives"][0]
        names = mesh.get("extras", {}).get("targetNames", [])
        moves = {e: glb.read(t["POSITION"]).astype(float) for e, t in zip(names, piece.get("targets", []))}
        out[node["name"]] = glb.read(piece["attributes"]["POSITION"]).astype(float), glb.read(piece["indices"]).reshape(-1, 3).astype(int), moves
    return out


def rims(f):
    """The borders of the surface, as vertex numbers for each connected ring."""
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
    e, count = np.unique(e, axis=0, return_counts=True)
    near = defaultdict(list)
    for a, b in e[count == 1]:
        near[a].append(b)
        near[b].append(a)
    out, seen = [], set()
    for start in near:
        if start in seen:
            continue
        ring = [start]
        seen.add(start)
        for a in ring:
            for b in near[a]:
                if b not in seen:
                    seen.add(b)
                    ring.append(b)
        out.append(np.array(ring))
    return out


def corners(v, ring):
    """The inner corner, outer corner, top and bottom vertices of the ring of the character's left eye."""
    p = v[ring]
    return [ring[i] for i in (np.argmin(p[:, 0]), np.argmax(p[:, 0]), np.argmax(p[:, 1]), np.argmin(p[:, 1]))]


def landmarks(v, f):
    """The landmarks on the skin of the shared head reference. {name: vertex number (eye has 4: inner corner, outer corner, top and bottom; middle has the whole center line)}"""
    middle = np.flatnonzero(np.abs(v[:, 0]) < 5e-4)
    middle = middle[v[middle, 2] > 0.03]
    rings = rims(f)
    eye = next(r for r in rings if 0.02 < v[r, 0].min() and v[r, 1].min() > v[middle, 1].min() + 0.05)
    mouth = next(r for r in rings if np.ptp(v[r, 1]) < 0.004)
    lip = middle[np.argmin(np.abs(v[middle, 1] - v[mouth, 1].mean()))]
    return {"middle": middle, "eye": corners(v, eye), "nose": middle[np.argmax(v[middle, 2])], "chin": middle[np.argmin(v[middle, 1])], "lip": lip}


def sized(v, at, art):
    """Match the reference to the size and position of the landmarks art in the settings, by the distance between the eyes and the chin. (scale, function that moves points). at has the numbers from landmarks."""
    scale = (np.mean([p[1] for p in art["eye"]]) - art["chin"]) / (v[at["eye"], 1].mean() - v[at["chin"], 1])
    foot = [0, v[at["chin"], 1], v[at["nose"], 2]]
    return scale, lambda p: (p - foot) * scale + [0, art["chin"], art["tip"]]


def packed(parts, first, fitted):
    """The content of the character's head reference (head.npz). first: the deformation that only matches the size, fitted: the deformation fitted to the design sheets."""
    data = {}
    for name, (p, tri, moves) in parts.items():
        q = fitted(p)
        data |= {f"{name}/v": q.astype(np.float32), f"{name}/f": tri.astype(np.int32), f"{name}/raw": first(p).astype(np.float32)}
        for e, d in moves.items():
            if np.abs(d).max() > 1e-6:
                data[f"{name}/{e}"] = (fitted(p + d) - q).astype(np.float32)
    return data


def main(config, model, out):
    drawing = Drawing(config)
    art = drawing.face
    parts = load(model)
    v, f, _ = parts["skin"]
    at = landmarks(v, f)
    middle, marks, nose, chin, lip = (at[k] for k in ("middle", "eye", "nose", "chin", "lip"))
    mirror = lambda c, t: (np.concatenate([c, c * [-1, 1, 1]]), np.concatenate([t, t * [-1, 1]]))

    # First, match the size by the distance between the eyes and the chin
    scale, first = sized(v, at, art)
    steps = [first]
    v = first(v)
    ratio = [v.copy()]
    heights = np.arange(art["low"] + 0.020, art["ear"] + 0.012, 0.004)  # near the chin tip the face appears joined to the skin of the neck, so leave it out
    goal = np.array([(lambda q: (q[0][1] - q[0][0]) / 2)([q for q in drawing.skin("front", y, 0.10) if q[0] < 0 < q[1]]) for y in heights])
    side = np.arange(art["low"], art["brow"], 0.002)
    line = np.array([(drawing.row("left", y, 0.16)[0][0], drawing.row("right", y, 0.16)[-1][1]) for y in side])
    line = (line[:, 1] - line[:, 0]) / 2
    links = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    links = links[(v[links, 2] > EAR).all(1)]

    def edge(v, y):
        """The end point of the outline at height y, seen from the front. Found from where the edges cross height y."""
        a, b = v[links[:, 0]], v[links[:, 1]]
        cross = (a[:, 1] < y) != (b[:, 1] < y)
        a, b = a[cross], b[cross]
        p = a + (b - a) * ((y - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]
        return p[np.argmax(p[:, 0])]

    for _ in range(6):
        # Outline: the width factor at each height. From the ears up, where the design sheet hides the outline, keep the factor of the highest point
        now = np.array([edge(v, y)[0] for y in heights])
        grow = make_smoothing_spline(heights, goal / now - 1, w=now, lam=1e-6)
        wide = lambda p, grow=grow: p * np.stack([1 + grow(np.clip(p[:, 1], heights[0], heights[-1])), np.ones(len(p)), np.ones(len(p))], 1)
        steps.append(wide)
        v = wide(v)
        # Position in the front view (x, y): the four corners of the eyes, the nose tip, the mouth and the chin tip. The outline width is not moved
        c = [*v[marks], v[nose], v[lip], v[chin]]
        t = [*art["eye"], [0, art["nose"]], [0, art["mouth"]], [0, art["chin"]]]
        for y in heights[::3]:
            c.append(edge(v, y))
            t.append(c[-1][:2])
        c, t = mirror(np.array(c), np.array(t))
        _, keep = np.unique(np.round(c * 1e4).astype(int), axis=0, return_index=True)
        warp = RBFInterpolator(c[keep], (t - c[:, :2])[keep], kernel="linear", degree=1)
        # Depth: the line of the profile. Gradual differences go to the whole face, and fine differences such as the nose go only to the middle
        m = middle[np.argsort(v[middle, 1])]
        m = m[(v[m, 1] > side[0]) & (v[m, 1] < side[-1])]
        ys, k = np.unique(v[m, 1].round(5), return_index=True)
        gap = np.interp(ys, side, line) - v[m, 2][k]
        slow = make_smoothing_spline(ys, gap, lam=3e-7)
        fine = lambda y, ys=ys, gap=gap, slow=slow: np.interp(y, ys, gap - slow(ys))

        def step(p, warp=warp, slow=slow, fine=fine, lo=ys[0], hi=ys[-1]):
            y = np.clip(p[:, 1], lo, hi)
            q = p.copy()
            q[:, :2] += warp(p)
            q[:, 2] += slow(y) + fine(y) * np.exp(-((p[:, 0] / 0.008) ** 2))
            return q

        steps.append(step)
        v = step(v)

    def fitted(p):
        for s in steps:
            p = s(p)
        return p

    # The face in the design sheets is treated as symmetric
    miss = np.linalg.norm(v[marks][:, :2] - art["eye"], axis=1) * 1000
    wide = np.array([edge(v, y)[0] for y in heights]) - goal
    m = middle[np.argsort(v[middle, 1])]
    deep = np.interp(side, v[m, 1], v[m, 2]) - line
    print(f"scaled the reference by {scale:.3f}. Profile error: max {np.abs(deep).max() * 1000:.1f}mm")
    bad = verdict({"eye corner error (max)": miss.max(), "outline error (mean)": np.abs(wide).mean() * 1000, "profile error (mean)": np.abs(deep).mean() * 1000}, LIMITS)
    move = np.abs(v - ratio[0])
    for y in np.arange(art["chin"] + 0.01, art["brow"] + 0.06, 0.01):
        half = lambda p: edge(p, y)[0] * 1000
        print(f"  height {y:.2f}: half width, reference {half(ratio[0]):.1f}mm → after fitting {half(v):.1f}mm")
    print(f"how far the reference was moved from its shape (after matching the size): mean {move.mean(0).round(4) * 1000}mm")
    np.savez_compressed(out, **packed(parts, first, fitted))
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
