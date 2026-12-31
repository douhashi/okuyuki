# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Compares the finished eyes with the head reference and the face design sheet, from many directions. Reports how the iris looks, the depth, the eyelid edges, the lashes, the left-right symmetry and the iris texture as numbers and an image.

Usage: ningyo run tools/sculpt/eye_check.py <model.vrm> <head reference.npz> <settings JSON> <result.json> <comparison image.png>
The size, position and color from the front are compared with the design sheet, and the depth and the look from an angle with the reference. The iris size is decided by the design sheet, so the same iris is placed on the eye surface of the reference and compared.
Places where the iris comes out in front of the eyelid, holes inside the eye and unclosed areas are measured by compare.py, and the overlap of the iris and lashes from the front by quality.py. So they are not measured here.
The image shows, from the top, the model with textures, the model with only the part colors, and the reference. At the lower left, the design sheet and the model are side by side at the same scale. If a value is outside the limits (eyes in limits.json), it exits with 1.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from compare import LOOK, REFERENCE, Surface, axes, gaze, normals, weld
from face_fit import rims
from quality import Glb, fill, judge, lab, like, limits

TURNS = [(a, 0) for a in (-75, -60, -45, -30, 0, 30, 45, 60, 75)] + [(0, e) for e in (30, 20, -20, -30)] + [(a, e) for a in (-45, 45) for e in (20, -20)]
HALF, SCALE = 0.032, 12000  # the range drawn from the middle of the eye (m) and the number of pixels per 1m
CLEAR = np.full((1, 1, 4), 255, np.uint8)
MM = 1000


class Eye:
    """The character's left eye. parts is {part: (vertices, faces, UV, texture)}. The model and the reference use the same names."""

    def __init__(self, parts, marks):
        self.parts = parts
        v, f, _ = weld(*parts["skin"][:2])
        self.middle = np.mean(marks, 0)
        rings = [r for r in rims(f) if np.linalg.norm(v[r][:, :2].mean(0) - self.middle) < 0.008 and np.ptp(v[r, 0]) < 0.06]
        assert rings, "the edge of the eye hole was not found"
        ring = v[max(rings, key=len)]
        at = ring[:, :2].mean(0)
        self.ring = ring[np.argsort(np.arctan2(*(ring[:, :2] - at).T[::-1]))]
        self.pivot = np.array([*self.middle, self.ring[:, 2].mean()])

    def draw(self, name, view, half=HALF, scale=SCALE, shaded=None):
        v, f, uv, tex = self.parts[name]
        across, up, toward = axes(*view)
        p, n = v - self.pivot, round(2 * half * scale)
        side = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]) @ toward
        if name in ("skin", "sclera", "iris"):  # faces seen from the back are not drawn
            f = f[side > 0]
        if shaded is not None:
            light = np.abs(normals(v, self.parts[name][1]) @ (toward * 0.8 + across * 0.35 + up * 0.45))
            uv = np.stack([np.clip(light, 0, 1) * 0.98 + 0.01, np.full(len(v), 0.5)], 1)
            tex = np.full((1, 256, 4), 255, np.uint8)
            tex[0, :, :3] = np.linspace(0.45, 1.0, 256)[:, None] * np.array(shaded, float)
        frame, z = np.zeros((n, n, 3), np.float32), np.full((n, n), -np.inf)
        fill(np.stack([(p @ across + half) * scale, (half - p @ up) * scale], 1), p @ toward, f, uv, tex, np.ones(3), frame, z, True)
        return frame, z

    def picture(self, view, colors=None, half=HALF, scale=SCALE):
        """How it looks with the texture (or, with colors, only the part colors), and the part name for each pixel."""
        im = np.full((round(2 * half * scale),) * 2 + (3,), 255, np.float32)
        near, name = np.full(im.shape[:2], -np.inf), np.full(im.shape[:2], "", object)
        for k in self.parts:
            frame, z = self.draw(k, view, half, scale, colors and colors[k])
            front = z > near
            im[front], near[front], name[front] = frame[front], z[front], k
        return im.clip(0, 255).astype(np.uint8), name

    def seen(self, view):
        """How the iris and sclera look inside the opening. In the reference the lashes are a see-through plate, so it is cut only by the eyelid edge."""
        skin, white, iris = (self.draw(k, view)[1] for k in ("skin", "sclera", "iris"))
        a, b = (iris > skin) & (iris >= white), (white > skin) & (white > iris)
        whole = a | b
        if whole.sum() < 200 or not a.any():
            return {"area": whole.sum() / (SCALE / MM) ** 2, "iris": 0.0, "position": 0.5, "sclera": 0.5}
        x = np.arange(len(a))
        cols = np.flatnonzero(whole.any(0))
        middle = (a.sum(0) @ x) / a.sum()
        return {
            "area": whole.sum() / (SCALE / MM) ** 2,
            "iris": a.sum() / whole.sum(),
            "position": (middle - cols[0]) / max(1, np.ptp(cols)),  # 0 is the left end of the image (the nose side in the front view)
            "sclera": b[:, : round(middle)].sum() / max(1, b.sum()),  # of the sclera, the ratio that is to the left of the iris
        }

    def deep(self):
        """Depth. How far behind (mm) the iris and sclera are, measured from a surface stretched between the eyelid edges."""
        lid = LinearNDInterpolator(self.ring[:, :2], self.ring[:, 2])
        n = round(2 * HALF * SCALE)
        x = (np.arange(n) + 0.5) / SCALE - HALF
        skin, white, iris = (self.draw(k, (0, 0))[1] for k in ("skin", "sclera", "iris"))
        ball, inside = np.maximum(white, iris), np.maximum(white, iris) > skin
        r, c = (q[::97] for q in np.nonzero(inside))
        q = np.stack([x[c] + self.middle[0], self.middle[1] - x[r]], 1)
        d = (lid(q) - (ball[r, c] + self.pivot[2])) * MM
        good = np.isfinite(d)
        return q[good], d[good], (iris > skin)[r, c][good]

    def edge(self):
        """The depth line of the eyelid edge. Splits it into upper and lower from the inner to the outer corner of the eye, and returns it so that places at the same ratio can be compared."""
        a, b = np.argmin(self.ring[:, 0]), np.argmax(self.ring[:, 0])
        ring = np.roll(self.ring, -a, 0)
        b = (b - a) % len(ring)
        out = []
        # The direction of the ring differs between models, so decide upper and lower by height
        for line in sorted((ring[: b + 1], np.r_[ring[b:], ring[:1]]), key=lambda q: -q[:, 1].mean()):
            order = np.argsort(line[:, 0])
            line = line[order]
            t = (line[:, 0] - line[0, 0]) / np.ptp(line[:, 0])
            out.append(np.interp(np.linspace(0, 1, 40), t, line[:, 2]))
        return np.concatenate(out) * MM

    def facing(self):
        """The direction the iris surface faces (degrees left-right and up-down)."""
        v, f, *_ = self.parts["iris"]
        n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]).sum(0)
        n *= np.sign(n[2])
        return np.degrees([np.arctan2(n[0], n[2]), np.arctan2(n[1], np.hypot(n[0], n[2]))])


def loops(v, f):
    """Turn the borders of a surface into rings, followed in order."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    _, back, count = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    after = dict(e[count[back.ravel()] == 1])
    while after:
        start = at = next(iter(after))
        ring = [start]
        while (at := after.pop(at, start)) != start:
            ring.append(at)
        if len(ring) > 5:
            yield v[ring]


def corner(line):
    """How far the corners of the polyline are from a smooth line (mm), and where. Sharp corners like lash tips (sharper than 50 degrees) are intentional, so they are not counted."""
    p = line[np.linalg.norm(line - np.roll(line, 1, 0), axis=1) > 1e-6]
    while True:  # points in a straight line are joined into one edge
        a, b = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p
        turn = np.abs(np.degrees(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))
        flat = turn < 0.5
        flat[1:] &= ~flat[:-1]
        if not flat.any() or len(p) < 6:
            break
        p = p[~flat]
    short = np.minimum(np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1))
    off = np.where(turn < 50, short * np.tan(np.radians(turn) / 4) / 2, 0) * MM
    return off.max(), [round(float(x), 4) for x in p[np.argmax(off)]]


def read(im, art, k):
    """Read the outer shape of the iris, the highlight and the lash band from a front image (1 pixel is k mm). Coordinates are in pixels."""
    q = im.astype(int)
    hue = like(art["iris"])(q)
    white, dark = (np.ptp(q, 2) < 48) & (q.mean(2) > 175), (q.sum(2) < 230) & ~hue
    count, label, stats, middles = cv2.connectedComponentsWithStats(cv2.morphologyEx(hue.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))
    big = 1 + np.argmax(stats[1:, 4])
    x0, y0, w, h, _ = stats[big]
    count, label, stats, middles = cv2.connectedComponentsWithStats(white.astype(np.uint8), connectivity=4)
    inner = [i for i in range(1, count) if x0 < middles[i][0] < x0 + w and y0 - 0.1 * h < middles[i][1] < y0 + h and stats[i, 2] < 0.7 * w]
    light = max(inner, key=lambda i: stats[i, 4]) if inner else None
    sclera = white & ~np.isin(label, inner)
    left, right, cx = [], [], x0 + w / 2
    for y in range(round(y0 + 0.12 * h), round(y0 + 0.85 * h)):
        a, b = np.flatnonzero(sclera[y, : round(cx)]), np.flatnonzero(sclera[y, round(cx) :])
        if len(a) and cx - a[-1] < 0.8 * w:
            left.append((a[-1] + 1, y))
        if len(b) and b[0] < 0.8 * w:
            right.append((round(cx) + b[0], y))
    left, right = np.array(left), np.array(right)
    ends = np.percentile(left[:, 0], 20), np.percentile(right[:, 0], 80)  # leave out the outermost 20%, so that rows misread because of lash shadows and the like do not affect the result
    wide, cx = ends[1] - ends[0], (ends[0] + ends[1]) / 2
    top, under = [], []
    for x in range(round(cx - 0.15 * wide), round(cx + 0.15 * wide)):
        col = dark[: round(y0 + 0.2 * h), x]
        spans = np.flatnonzero(np.diff(np.r_[0, col.astype(int), 0])).reshape(-1, 2)
        if len(spans):
            a, b = max(spans, key=np.ptp)
            top.append(a)
            under.append(b)
    lid = np.median(under)
    tall = y0 + h - lid
    # Pupil: a dark place inside the iris that is closed and not connected to the lines of the edge
    count, _, size, spots = cv2.connectedComponentsWithStats(dark.astype(np.uint8), connectivity=4)
    pupils = [i for i in range(1, count) if abs(spots[i][0] - cx) < 0.2 * wide and abs(spots[i][1] - lid - tall / 2) < 0.3 * tall and size[i, 2] < 0.6 * wide and size[i, 4] > 0.01 * wide**2]
    pupil = max(pupils, key=lambda i: size[i, 4]) if pupils else None
    middle = np.array([cx, lid + tall / 2])
    return {
        "edges": [dict((int(y), x * k) for x, y in side) for side in (left, right)],
        "center": middle * k,
        "width": wide * k,
        "aspect": wide / tall,
        "band": (lid - np.median(top)) * k,
        "pupil": None if pupil is None else (spots[pupil] - [0, lid]) * k,
        "highlight": None if light is None else ((middles[light] - middle) * k, np.sqrt(stats[light, 4] * 4 / np.pi) * k),
        "frame": (middle, np.array([wide, tall]) / 2),
    }


def drawn(model, art, folder):
    """The comparison with the face design sheet, and an image with both side by side."""
    face, fine = art["face"], 4
    x0, y0, x1, y1 = face["eyes"]
    x0, y0, x1, y1 = x0 - 20, y0 - 50, x1 + 90, y1 + 30
    k = face["metres_per_pixel"]
    design = cv2.imread(str(folder / face["image"]))[y0:y1, x0:x1]
    # The model has the left and right eyes aligned, so move the captured place by the offset in the design sheet
    left, high = (x0 + face["eye_shift"][0] - face["middle"]) * k, face["chin"] + (face["chin_row"] - y0 - face["eye_shift"][1]) * k
    half = 0.05
    im, _ = model.picture((0, 0), half=half, scale=fine / k)
    c, r = round((left - model.middle[0] + half) * fine / k), round((model.middle[1] + half - high) * fine / k)
    im = cv2.resize(im[r : r + fine * (y1 - y0), c : c + fine * (x1 - x0)], design.shape[1::-1], interpolation=cv2.INTER_AREA)
    a, b = (read(q, face, k * MM) for q in (design, im))
    gaps = [abs(p[y] - q[y]) for p, q in zip(a["edges"], b["edges"]) for y in p.keys() & q.keys()]
    out = {
        "iris side edge error (95% mm)": np.percentile(gaps, 95) if gaps else np.inf,
        "iris center offset (mm)": np.linalg.norm(a["center"] - b["center"]),
        "iris width difference (mm)": abs(a["width"] - b["width"]),
        "visible iris aspect ratio difference": abs(a["aspect"] - b["aspect"]),
        "lash band thickness difference (mm)": abs(a["band"] - b["band"]),
    }
    if a["pupil"] is not None:  # how far the upper eyelid covers the iris. The top of the iris is hidden, so measure from the pupil
        out["pupil to upper eyelid difference (mm)"] = np.inf if b["pupil"] is None else abs(a["pupil"][1] - b["pupil"][1])
    if a["highlight"]:  # not measured for a character without highlights in the design sheet
        lost = b["highlight"] is None
        out |= {"highlight position offset (mm)": np.inf if lost else np.linalg.norm(a["highlight"][0] - b["highlight"][0]), "highlight size difference (mm)": np.inf if lost else abs(a["highlight"][1] - b["highlight"][1])}
    colors = []
    for q, e in ((design, a), (im, b)):
        (cx, cy), (rx, ry) = e["frame"]
        g = np.stack(np.meshgrid(np.linspace(-0.75, 0.75, 12), np.linspace(-0.85, 0.85, 14)), -1).reshape(-1, 2)
        g = g[np.hypot(*g.T) < 0.88]
        soft = lab(cv2.GaussianBlur(q, (0, 0), 0.05 * ry))
        colors.append(soft[np.round(cy + g[:, 1] * ry).astype(int), np.round(cx + g[:, 0] * rx).astype(int)])
    out["iris color difference (median ΔE)"] = np.median(np.linalg.norm(colors[0] - colors[1], axis=1))
    return out, np.hstack([design, im])


def strip(model, view):
    """The area (mm²) where a bright line (skin or sclera) shows between the lower edge of the lashes and the iris. If the lashes are lifted off the skin, it shows from an angle or from below."""
    im, name = model.picture(view)
    lash, iris = (name == "lash"), name == "iris"
    light = ~lash & ~iris & (im.astype(int).sum(2) > 400)
    n, total = round(0.0025 * SCALE), 0
    cols = np.flatnonzero(iris.any(0))
    cut = len(cols) // 4  # at the left and right ends of the iris, it is correct that the sclera shows outside the round edge, so look only at the middle half
    for x in cols[cut : len(cols) - cut]:
        first = np.argmax(iris[:, x])
        up = lash[max(0, first - n) : first, x]
        if up.any():
            total += light[max(0, first - n) + np.flatnonzero(up)[-1] : first, x].sum()
    return total / (SCALE / MM) ** 2


def density(v, f, uv, size, near):
    """The number of texture pixels per 1mm of surface, at the places chosen by near. The smaller of vertical and horizontal."""
    f = f[near(v[f].mean(1))]
    a, b = v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
    p, q = ((uv[f[:, i]] - uv[f[:, 0]]) * size for i in (1, 2))
    g = np.stack([np.stack([(a * a).sum(1), (a * b).sum(1)], 1), np.stack([(a * b).sum(1), (b * b).sum(1)], 1)], 1)
    good = np.linalg.det(g) > 1e-16
    j = np.stack([p, q], 2)[good]
    m = j @ np.linalg.inv(g[good]) @ j.transpose(0, 2, 1)  # how far a texture pixel spreads on the surface
    return np.sqrt(np.median(np.linalg.eigvalsh(m)[:, 0])) / MM


def laid(iris, taught):
    """Place the iris of the model on the iris surface of the reference, keeping its position seen from the front. The iris size is decided by the design sheet, and the iris surface of the reference is a plate larger than in the design sheet. So if they were compared as they are, the views from an angle would not match."""
    v, f, uv, tex = iris
    p = taught[0][np.unique(taught[1])]
    o = p[:, :2].mean(0)
    form = lambda q: np.stack([np.ones(len(q)), *(q - o).T, *((q - o) ** 2).T, np.prod(q - o, 1)], 1)
    z = form(v[:, :2]) @ np.linalg.lstsq(form(p[:, :2]), p[:, 2], rcond=None)[0]
    return np.c_[v[:, :2], z], f, uv, tex


def halves(v, f):
    """Split into the faces on the character's left and right."""
    left = v[f].mean(1)[:, 0] > 0
    return f[left], f[~left]


def main(model, head, config, result, picture):
    config = Path(config)
    art, reference, glb = json.loads(config.read_text()), dict(np.load(head)), Glb(model)
    marks = np.array(art["body"]["face"]["marks"]["eye"])
    names = {"Face": "skin", "Sclera": "sclera", "Eye": "iris", "Lash": "lash", "Brow": "brow"}
    mine, right = {}, {}
    for node, name, v, f, uv, _, _, look in glb.parts():
        if node != "Face" or name not in names:
            continue
        v, (tex, color) = v.astype(float), glb.colored(look)
        tex = tex * np.r_[color, 1].astype(np.float32)
        sides = (f, f) if name == "Face" else halves(v, f)
        for to, g in zip((mine, right), sides):
            if len(g):
                to[names[name]] = v, g, uv.astype(float), tex
    if missing := set(names.values()) - {"brow"} - set(mine):
        print(f"✗ missing eye parts: {', '.join(sorted(missing))}")
        return True
    theirs = {}
    for k in REFERENCE:
        if f"{k}/v" in reference and k not in ("mouth", "back_of_head"):
            v, f = reference[f"{k}/v"].astype(float), reference[f"{k}/f"].astype(np.int64)
            theirs[k] = v, f if k == "skin" else halves(v, f)[0], np.zeros((len(v), 2)), CLEAR
    theirs["iris"] = laid(mine["iris"], theirs["iris"])
    a, b = Eye(mine, marks), Eye(theirs, marks)
    out = {}

    # --- The look from each direction
    table, base = {}, [e.seen((0, 0))["area"] for e in (a, b)]
    for view in TURNS:
        p, q = (e.seen(view) for e in (a, b))
        open_ = [s["area"] / t for s, t in zip((p, q), base)]
        row = {"model": p, "reference": q, "visible eye opening difference": abs(open_[0] - open_[1])}
        if min(open_) > 0.15:  # in directions where the eye is almost hidden by the nose, the ratios have no meaning
            row |= {f"{name} difference": abs(p[k] - q[k]) for k, name in (("iris", "visible iris ratio"), ("position", "iris position"), ("sclera", "sclera left-right ratio"))}
        table[f"yaw {view[0]}°, pitch {view[1]}°"] = row
    for k in ("visible eye opening difference", "visible iris ratio difference", "iris position difference", "sclera left-right ratio difference"):
        out[f"{k} (worst view)"] = max((r[k], view) for view, r in table.items() if k in r)
    out["bright gap between lashes and iris (worst view mm²)"] = max((strip(a, t), f"yaw {t[0]}°, pitch {t[1]}°") for t in TURNS if abs(t[0]) <= 60)

    # --- Depth
    (p, d, iris), (q, e, other) = a.deep(), b.deep()
    out["iris depth difference (mm)"] = abs(np.median(d[iris]) - np.median(e[other]))
    out["eye to eyelid clearance (closest mm)"] = np.percentile(d, 1)
    dist, i = cKDTree(q).query(p)
    # The iris surface is fitted to the reference. In the reference the sclera is placed deeper, away from the iris, and being shallower is fine. So look only at how far it sinks deeper than the reference
    for name, keep, gap in (("iris surface error", iris & other[i], np.abs(d - e[i])), ("sclera sunk behind the reference", ~iris & ~other[i], np.maximum(0, d - e[i]))):
        keep &= dist < 0.0015
        out[f"{name} (95% mm)"] = np.percentile(gap[keep], 95), [round(float(x), 4) for x in p[keep][np.argmax(gap[keep])]]
    line = np.abs(a.edge() - b.edge())
    out["eyelid edge depth error (95% mm)"] = np.percentile(line, 95), f"{"upper" if np.argmax(line) < 40 else "lower"} edge, from the inner corner {np.argmax(line) % 40 / 39:.0%}"

    # --- Direction and left-right symmetry
    turn = [e.facing() for e in (a, b)]
    out["iris facing difference (deg)"] = np.abs(turn[0] - turn[1]).max(), f"model yaw {turn[0][0]:.1f}°, pitch {turn[0][1]:.1f}°, reference {turn[1][0]:.1f}°, {turn[1][1]:.1f}°"
    miss = 0.0
    for k in ("sclera", "iris", "lash"):
        one, two = (s[k][0][np.unique(s[k][1])] for s in (mine, right))
        miss = max(miss, cKDTree(one).query(two * [-1, 1, 1])[0].max(), cKDTree(two * [-1, 1, 1]).query(one)[0].max())
    out["left-right eye difference (max mm)"] = miss * MM
    # Gaze: whether the left and right irises slide by the same amount when looking in the same direction. If the bone positions are off, the eyes cross or point outward
    bone, angles = gaze(glb)
    middle = lambda s: s["iris"][0][np.unique(s["iris"][1])].mean(0)
    slide = [[Rotation.from_euler("YX", t, degrees=True).apply(middle(s) - o) + o - middle(s) for t in angles] for s, o in ((mine, bone), (right, bone * [-1, 1, 1]))]
    out["left-right iris travel difference at the gaze limits (mm)"] = np.linalg.norm(np.subtract(*slide)[:, :2], axis=1).max() * MM

    # --- Lashes
    v, f = mine["lash"][:2]
    v = v[np.unique(f)]
    skin = Surface(*mine["skin"][:2])
    off = skin.signed(v)[0] * MM
    rim = cKDTree(a.ring[:, :2]).query(v[:, :2])[0] < 0.0006
    out["lash root lift (95% mm)"] = np.percentile(off[rim], 95)
    out["lash protrusion (max mm)"] = off.max()
    out["lash depth inside the skin (max mm)"] = max(0.0, -off[~rim].min())
    # --- Smoothness of the lines
    lash = weld(*mine["lash"][:2])
    lines = {"eyelid edge": a.ring[:, :2]} | {f"lash {i}": p[:, :2] for i, p in enumerate(loops(*lash[:2]))} | {f"iris {i}": p[:, :2] for i, p in enumerate(loops(*weld(*mine["iris"][:2])[:2]))}
    worst, where, at = max((*corner(p), k) for k, p in lines.items())
    out["line jaggedness (max mm)"] = worst, f"{at} {where}"

    # --- Design sheet and textures
    drew, side = drawn(a, art, config.parent)
    out |= {f"design / {k}": x for k, x in drew.items()}
    for k, near in (("iris", lambda p: p[:, 0] > 0), ("skin", lambda p: (np.linalg.norm(p[:, :2] - a.middle, axis=1) < 0.028) & (p[:, 2] > 0))):
        v, f, uv, tex = mine[k]
        out[f"{"iris" if k == "iris" else "skin around the eyes"} texture density (pixels per mm)"] = density(v, f, uv, tex.shape[1::-1], near)

    sheet = [np.hstack([cv2.resize(e.picture(t, c)[0], None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA) for t in TURNS[at : at + 9]]) for at in (0, 9) for e, c in ((a, None), (a, {n: next(x for w, x in LOOK.items() if names.get(w) == n) for n in mine}), (b, REFERENCE))]
    wide = max(s.shape[1] for s in sheet)
    side = cv2.resize(side, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    pad = lambda im: cv2.copyMakeBorder(im, 0, 0, 0, wide - im.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255))
    cv2.imwrite(picture, np.vstack([pad(s) for s in [*sheet, side]]))
    bad = judge({f"eyes / {k}": x for k, x in out.items()}, limits("eyes", art))
    Path(result).write_text(json.dumps(out | {"by_view": table}, ensure_ascii=False, indent=2, default=float) + "\n")
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
