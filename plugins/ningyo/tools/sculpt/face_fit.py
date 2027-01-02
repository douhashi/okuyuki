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
LIMITS = {"eye corner error (max)": 0.1, "outline error (mean)": 1.0, "profile error (mean)": 1.0, "chin ahead of the profile above it": 5, "chin tip behind the profile above it": 20}
LEAST = 5  # the number of points that a smooth curve needs
# How far apart `low` and the upper end of a range must be, so that there are LEAST points between them (m)
ROOM = {"ear": 0.024, "brow": 0.025}
ABOVE = 0.012, 0.020  # the heights above the chin tip whose profile the chin is compared with (m)
NECK = 0.015  # a side view that is farther than this behind the profile above the chin shows the neck, not the chin (m)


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
    chin = middle[np.argmin(v[middle, 1])]
    middle = middle[v[middle, 2] >= v[chin, 2]]  # the underside of the chin is at the same heights as the profile but behind it, so fitting it to the profile would push it out
    rings = rims(f)
    eye = next(r for r in rings if 0.02 < v[r, 0].min() and v[r, 1].min() > v[middle, 1].min() + 0.05)
    mouth = next(r for r in rings if np.ptp(v[r, 1]) < 0.004)
    lip = middle[np.argmin(np.abs(v[middle, 1] - v[mouth, 1].mean()))]
    return {"middle": middle, "eye": corners(v, eye), "nose": middle[np.argmax(v[middle, 2])], "chin": chin, "lip": lip}


def front(p, low, high):
    """The depth of the frontmost point of the skin p on the center line between the heights low and high. Not finite if there are no points."""
    z = p[(np.abs(p[:, 0]) < 0.005) & (p[:, 2] > 0) & (p[:, 1] > low) & (p[:, 1] < high), 2]
    return z.max() if len(z) else np.nan


def jut(p, chin):
    """How far the chin is ahead of the profile just above it (mm). p has points of the skin, and chin is the height of the chin tip. Not finite if there are no points to compare."""
    return float(front(p, chin - 0.020, chin + 0.010) - front(p, *np.add(chin, ABOVE))) * 1000


def recess(p, tip):
    """How far the chin tip is behind the profile just above it (mm). p has points of the skin, and tip is the position of the chin tip. Not finite if there are no points to compare. jut does not show this, because it looks at the frontmost point around the chin tip, which stays in place when only the tip goes back."""
    return float(front(p, *np.add(tip[1], ABOVE)) - tip[2]) * 1000


def close(marks, upper, count, what, neck=-np.inf):
    """Stop because there are too few points between the marks `low` and upper to fit the face. neck is the height up to which the side views show the neck."""
    low, high, room = marks["low"], marks[upper], ROOM[upper]
    if neck > low:
        sys.exit(f"✗ `{upper}` ({high:g} m) of body.face.marks is too close to the neck: the side views show the neck below {neck:.4f} m, there are {count} {what} from there to `{upper}`, and {LEAST} are needed. Lowering `low` ({low:g} m) does not help. Raise `{upper}` above {neck + room:.4f} m")
    sys.exit(f"✗ `low` ({low:g} m) and `{upper}` ({high:g} m) of body.face.marks are too close: there are {count} {what} between them, and {LEAST} are needed. `{upper}` is {(high - low) * 1000:.1f} mm above `low`, and must be more than {room * 1000:g} mm above it. Raise `{upper}` above {low + room:.4f} m, or lower `low` below {high - room:.4f} m")


def sideline(drawing):
    """The heights where the profile line is fitted, and its depth there. The heights where a side view shows the neck beside the chin are left out, because fitting the chin to the neck would pull it to the back."""
    marks = drawing.face
    heights = np.arange(marks["low"], marks["brow"], 0.002)
    both = np.reshape([(-drawing.row("left", y, 0.16)[0][0], drawing.row("right", y, 0.16)[-1][1]) for y in heights], (-1, 2))
    low, high = np.add(marks["chin"], ABOVE)
    face = both[(heights > low) & (heights < high)].max(0, initial=-np.inf)
    neck = np.flatnonzero((heights < low) & (both < face - NECK).any(1))
    start = neck[-1] + 1 if len(neck) else 0
    return heights[start:], both[start:].mean(1)


def widths(drawing):
    """The heights where the width of the face is fitted, and half the width there. Stops with the reason if there are too few."""
    marks = drawing.face
    heights = np.arange(marks["low"] + 0.020, marks["ear"] + 0.012, 0.004)  # near the chin tip the face appears joined to the skin of the neck, so leave it out
    if len(heights) < LEAST:
        close(marks, "ear", len(heights), "heights to read the width of the face at")
    half = drawing.face_width(heights, marks["low"])
    read = np.isfinite(half)
    if read.sum() < LEAST:
        sys.exit(f"✗ the width of the face could be read at only {read.sum()} of the {len(heights)} heights that `low` ({marks['low']:g} m) and `ear` ({marks['ear']:g} m) of body.face.marks give, and {LEAST} are needed. The middle of the front view is not skin at {', '.join(f'{y:.4f}' for y in heights[~read])} m. Change `low` or `ear` so that the middle is skin at {LEAST} heights or more. If the middle of the face is somewhere else, correct `middle` of the front view in views")
    return heights[read], half[read]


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
    heights, goal = widths(drawing)
    side, line = sideline(drawing)
    low = side[0] if len(side) else art["low"]
    if low > art["low"]:
        print(f"the profile line is fitted from {low:.4f} m up, not from `low` ({art['low']:g} m), because the side views show the neck below that")

    def profile(v):
        """The vertices of the center line in the range where the profile line is fitted, one for each height from the bottom up, and their heights. Stops with the reason if there are too few."""
        m = middle[np.argsort(v[middle, 1])]
        m = m[(v[m, 1] > low) & (v[m, 1] < side.max(initial=low))]
        ys, k = np.unique(v[m, 1].round(5), return_index=True)
        if len(ys) < LEAST:
            close(art, "brow", len(ys), "points of the shared head to fit to the profile line", low)
        return m[k], ys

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
        m, ys = profile(v)
        gap = np.interp(ys, side, line) - v[m, 2]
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
    bad = verdict({"eye corner error (max)": miss.max(), "outline error (mean)": np.abs(wide).mean() * 1000, "profile error (mean)": np.abs(deep).mean() * 1000, "chin ahead of the profile above it": jut(v, art["chin"]), "chin tip behind the profile above it": recess(v, v[chin])}, LIMITS)
    move = np.abs(v - ratio[0])
    for y in np.arange(art["chin"] + 0.01, art["brow"] + 0.06, 0.01):
        half = lambda p: edge(p, y)[0] * 1000
        print(f"  height {y:.2f}: half width, reference {half(ratio[0]):.1f}mm → after fitting {half(v):.1f}mm")
    print(f"how far the reference was moved from its shape (after matching the size): mean {move.mean(0).round(4) * 1000}mm")
    np.savez_compressed(out, **packed(parts, first, fitted))
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
