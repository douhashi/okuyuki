# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Compares the finished model with the character's references (the body from fit.py, and the head and expressions from face_fit.py) from all directions. Reports line differences, sinking in under the clothes, dents and expression movements as numbers and images.

Usage: ningyo run tools/sculpt/compare.py <model.vrm> <body reference.npz> <head reference.npz> <settings JSON> <result.json> <comparison image.png> [area (body, head, expressions, or the name of a body part in the settings; all if omitted)...]
Front and side images alone do not show dents seen from an angle or differences in depth. So it compares the distance and the curvature between the solid shapes, and also draws them from different directions and compares the outline and the depth for each direction.
For an unfinished model, list only the finished parts as areas. If the parts of an area are not in the model, it counts as a failure. So does a body part that has no surface to compare within its heights in the settings.
A dent is measured as how far the surface within 12mm rises on average, seen from one point of the surface (mm), minus the value of the reference at the same place. Where a body part has regular pleats, the surface is looked at only along the pleat, so the valley of a pleat is not a dent, but a dent in a valley or on a ridge is. If a value is outside the limits (limits.json), it exits with 1.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from face_fit import jut, rims
from quality import STRENGTHS, Glb, fill, judge, limits, outline

# Colors of the comparison images. The material names of the finished face and the part names of the head reference
LOOK = {"Face": (215, 222, 240), "Ear": (215, 222, 240), "Sclera": (255, 255, 255), "Eye": (200, 120, 140), "Brow": (90, 70, 80), "Lash": (70, 50, 60), "Mouth": (80, 60, 120)}
REFERENCE = {"skin": LOOK["Face"], "back_of_head": LOOK["Face"], "sclera": LOOK["Sclera"], "iris": LOOK["Eye"], "brow": LOOK["Brow"], "lash": LOOK["Lash"], "eyeline": LOOK["Lash"], "mouth": LOOK["Mouth"]}
RADIUS = 0.012
SAMPLE = 5000
# How pleats are told from dents
ACROSS = 0.15  # how far the other valleys are looked for, along the cloth (m)
CLOSE = 0.008  # points nearer than this belong to the same valley (m)
WAVE = 1.0  # valleys shallower than this, measured like a dent, are not looked at (mm). They are within the limit by themselves, and so is a part whose value is not over this
EAR = -0.015  # heads are compared only in front of the ears of the reference (m)
# Directions from which the head is viewed (degrees left-right and up-down from the front). The body is viewed every 30 degrees all the way around, horizontally, from above and from below
HEAD_TURNS = [(a, e) for e in (0, 30, -30) for a in range(-90, 91, 30)]
FACE_TURNS = [(0, 0), (45, 0), (90, 0), (0, -30)]  # directions for viewing each expression
MOUTH_TURNS = [(a, e) for e in (0, 30, -30) for a in (0, 30, -30, 45, -45, 60, -60)]  # directions for finding holes inside the mouth and eyes
GAZE_TURNS = [(0, 0), (45, 0), (-45, 0)]  # directions for viewing the eyes at the gaze limits
LASH_TURNS = [(0, 0), (30, 0), (-30, 0), (0, 20), (0, -20)]  # directions for viewing the overlap of the lashes with the skin and sclera behind them, partway through an expression
BODY_TURNS = [(a, e) for e in (0, 30, -30) for a in range(0, 360, 30)]


def normals(v, f):
    n = np.zeros_like(v)
    c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for k in range(3):
        np.add.at(n, f[:, k], c)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def weld(v, f):
    """Join vertices at the same position (connects points that are split by UV seams)."""
    _, first, back = np.unique(np.round(v * 1e6).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    f = back.ravel()[f]
    return v[first], f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])], first


class Surface:
    """A surface whose distance and curvature can be examined."""

    def __init__(self, v, f):
        self.v, self.f, self.first = weld(np.asarray(v, float), f)
        self.n = normals(self.v, self.f)
        # With the vertices alone, the distance is coarse where the faces are large, so add points inside the faces
        a, b, c = (self.v[self.f[:, k]] for k in range(3))
        na, nb, nc = (self.n[self.f[:, k]] for k in range(3))
        self.p = np.concatenate([self.v, (a + b + c) / 3, (a + b) / 2, (b + c) / 2])
        self.m = np.concatenate([self.n, na + nb + nc, na + nb, nb + nc])
        self.m /= np.maximum(np.linalg.norm(self.m, axis=1, keepdims=True), 1e-12)
        self.tree = cKDTree(self.p)

    def signed(self, q):
        """How far the points are outside (positive) or inside (negative) the surface."""
        d, i = self.tree.query(q)
        s = ((q - self.p[i]) * self.m[i]).sum(1)
        return s, i

    def dent(self, q, n):
        """How far the surface around the points q (facing n) rises on average (mm). Positive where it is dented."""
        out = np.zeros(len(q))
        for k, near in enumerate(self.tree.query_ball_point(q, RADIUS)):
            near = np.asarray(near, int)
            near = near[self.m[near] @ n[k] > 0.2]
            if len(near) < 8:
                continue
            e = self.p[near] - q[k]
            # So that the side with more points does not dominate, average for each direction first, then average the whole
            t = np.cross(n[k], [0.31, 0.92, 0.23])
            t /= np.linalg.norm(t)
            s = np.cross(n[k], t)
            a = np.floor((np.arctan2(e @ s, e @ t) / (2 * np.pi) + 0.5) * 8).clip(0, 7).astype(int)
            count = np.bincount(a, minlength=8)
            h = np.bincount(a, e @ n[k], 8)[count > 0] / count[count > 0]
            out[k] = h.mean() * 1000 if len(h) >= 6 else 0
        return out


class Pleats:
    """Measures dents in cloth with regular pleats.

    The valley of a pleat goes on along a line, and there are more valleys like it beside it, with ridges between them. So where there are pleats, a point is compared only with the surface before and behind it along the pleat, not with the ridges beside it. A single groove, such as a bad seam, has no others beside it and is measured like any other place.
    """

    def __init__(self, m):
        self.m, self.rise, self.bends = m, m.dent(m.v, m.n), {}
        a, b, c = (m.v[m.f[:, k]] for k in range(3))
        self.faces = np.cross(b - a, c - a) * 1e6  # the direction each face faces. A larger face counts more
        self.middles = cKDTree((a + b + c) / 3)
        self.wide = max(np.linalg.norm(k - self.middles.data, axis=1).max() for k in (a, b, c))  # of the largest face, from its middle
        # The deepest value close to each vertex, on the same side of the cloth. So a line that crosses a valley between two vertices still finds its depth
        pairs = cKDTree(m.v).query_pairs(CLOSE, output_type="ndarray")
        a, b = pairs[(m.n[pairs[:, 0]] * m.n[pairs[:, 1]]).sum(1) > 0.2].T
        self.crest = self.rise.copy()
        np.maximum.at(self.crest, a, self.rise[b])
        np.maximum.at(self.crest, b, self.rise[a])

    def run(self, q):
        """The direction in which the pleats around the vertex q run. All the faces of pleats are parallel to it."""
        around, front = self.faces[self.middles.query_ball_point(self.m.v[q], 3 * RADIUS)], self.m.n[q]
        for _ in range(4):  # first by the vertex, which may be on the side of a pleat, and then by the direction the cloth faces as a whole
            facing = around[around @ front > 0.2 * np.linalg.norm(around, axis=1)]  # without the thickness of the cloth at a hem
            if not len(facing):
                return None
            front = facing.sum(0) / np.linalg.norm(facing.sum(0))
        return np.linalg.eigh(facing.T @ facing)[1][:, 0]

    def walk(self, q, w, far):
        """Cut the surface by the plane through the vertex q that faces w, and follow the cut to both sides of q for the length far (m). [(positions from q, dent values, deepest values close to them, the nearest vertices)]"""
        above = ((self.m.v - self.m.v[q]) @ w > -1e-7)[self.m.f]  # not exactly through the vertex, so that every face is cut at two edges
        cut = np.flatnonzero((above[:, 0] != above[:, 1]) | (above[:, 1] != above[:, 2]))
        cut = cut[np.linalg.norm(self.middles.data[cut] - self.m.v[q], axis=1) < far + self.wide]
        links = {}
        for t, over in zip(self.m.f[cut].tolist(), above[cut].tolist()):
            one, two = [(min(t[i], t[j]), max(t[i], t[j])) for i, j in ((0, 1), (1, 2), (2, 0)) if over[i] != over[j]]
            links.setdefault(one, []).append(two)
            links.setdefault(two, []).append(one)
        around = {e for e in links if q in e}
        out = []
        for e in [k for k in around if any(j not in around for j in links[k])]:
            seen, line = set(around), []
            while e:
                seen.add(e)
                line.append(e)
                e = next((k for k in links[e] if k not in seen), None)
            a, b = np.transpose(line)
            p, r = self.m.v[a] - self.m.v[q], self.m.v[b] - self.m.v[q]
            share = (p @ w + 1e-7) / ((p - r) @ w)
            at = p + (r - p) * share[:, None]
            keep = np.cumsum(np.linalg.norm(np.diff(at, axis=0, prepend=0), axis=1)) < far + self.wide
            out.append((at[keep], (self.rise[a] + (self.rise[b] - self.rise[a]) * share)[keep], np.maximum(self.crest[a], self.crest[b])[keep], np.where(share < 0.5, a, b)[keep]))
        return out

    def beside(self, q, along):
        """Looks at the other valleys beside the vertex q. Returns the depth (mm) that at least 2 of them reach, and vertices on the cloth beside q. The depth is None where there are no 2 others, so no pleats."""
        found, spots = [], []
        for at, rises, crests, k in self.walk(q, along, ACROSS):
            depth = []  # of each valley. A ridge separates two valleys, and the valley that q itself is in is not counted
            for rise, crest in zip(rises, crests):
                if rise < 0:
                    depth.append(0.0)
                elif rise > WAVE / 4 and depth:
                    depth[-1] = max(depth[-1], crest)
            found += [d for d in depth if d > WAVE / 2]
            spots += k[np.linalg.norm(at, axis=1) > 2 * RADIUS].tolist()
        found.sort()
        return (found[-2] if len(found) > 1 and found[-1] > WAVE else None), spots

    def lengthwise(self, q, along):
        """How far the surface rises (mm) within RADIUS before and behind the vertex q along the pleat. The far points count more, so that a round dent has the same value as in dent() of Surface."""
        n = self.m.n[q]
        along = along - n * (along @ n)
        if np.linalg.norm(along) < 0.5:
            return 0.0
        along /= np.linalg.norm(along)
        sides, steps = [], np.linspace(0, RADIUS, 13)[1:]
        for at, *_ in self.walk(q, np.cross(n, along), RADIUS):
            x = np.abs(at @ along)
            on = np.cumprod(np.diff(x, prepend=0) >= 0).astype(bool)  # up to where the cut turns back
            if on.any() and x[on][-1] > RADIUS / 2:
                near = steps[steps <= x[on][-1]]
                sides.append(np.interp(near, np.r_[0, x[on]], np.r_[0, (at @ n)[on]]) @ near / near.sum() * 1000)
        return float(np.mean(sides)) if sides else 0.0

    def dent(self, q, rise):
        """The dent value (mm) of the vertex q, whose value without regard to pleats is rise. What at least 2 other places beside it have too belongs to the pleats."""
        along = self.run(q) if rise > 0 else None
        if along is None:
            return rise
        own = self.lengthwise(q, along)
        if max(own, rise) < WAVE / 2:
            return rise
        others, spots = self.beside(q, along)
        if others is None:  # near a wavy hem, the cut across the pleats soon leaves the cloth. So look at the same pleat a little farther from the hem too
            others = next((d for k in self.farther(q, along) if (d := self.beside(k, along)[0]) is not None), None)
            spots = []
        if others is None:
            return rise
        if own > rise:  # a dent on a ridge, or a bend that every ridge has, such as the flare of a frill
            bends = sorted(self.bend(k) for k in set(spots))
            own = max(rise, own - max(0, bends[-2])) if len(bends) > 1 else rise
        return max(own, rise - others)  # a valley deeper than the others is still a dent

    def farther(self, q, along):
        """The vertices 2 * RADIUS before and behind the vertex q along the pleat, where the cloth goes on that far."""
        across = np.cross(self.m.n[q], along)
        if np.linalg.norm(across) < 0.5:
            return []
        ends = ((np.linalg.norm(at, axis=1), k) for at, _, _, k in self.walk(q, across, 2 * RADIUS))
        return [k[np.argmax(far >= 2 * RADIUS)] for far, k in ends if far.max() >= 2 * RADIUS]

    def bend(self, q):
        """lengthwise() of a vertex beside the one that is measured. Kept, because the same vertex is beside many."""
        if q not in self.bends:
            along = self.run(q)
            self.bends[q] = 0.0 if along is None else self.lengthwise(q, along)
        return self.bends[q]


def pick(v, count):
    """Choose count points of the surface evenly."""
    if len(v) <= count:
        return np.arange(len(v))
    return np.random.default_rng(0).choice(len(v), count, replace=False)


def lid(reference, at):
    """The depth of the head reference at the eyelid edge point at (x, y)."""
    v, f = reference["skin/v"], reference["skin/f"]
    ring = np.concatenate(rims(f))
    ring = ring[(v[ring, 1] > at[1] - 0.05) & (v[ring, 2] > 0)]
    return v[ring[np.argmin(np.hypot(*(v[ring, :2] - at).T))], 2]


def axes(turn, tilt=0):
    """The axes to the right, up and toward the viewer for a viewing direction (degrees). turn goes around to the character's left, and tilt goes up."""
    a, e = np.radians(turn), np.radians(tilt)
    across = np.array([np.cos(a), 0, -np.sin(a)])
    toward = np.array([np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e)])
    return across, np.cross(toward, across), toward


def shade(v, f, view, box, scale, color=(255, 255, 255), n=None, pivot=None):
    """Draw with an orthographic projection and only the shading of the direction. Returns the image and the nearest position for each pixel (m; -inf where there is nothing)."""
    across, up, toward = axes(*view)
    if pivot is not None:
        v = v - pivot
    w, h = round((box[2] - box[0]) * scale), round((box[1] - box[3]) * scale)
    frame, z = np.zeros((h, w, 3), np.float32), np.full((h, w), -np.inf)
    xy = np.stack([(v @ across - box[0]) * scale, (box[1] - v @ up) * scale], 1)
    n = normals(v, f) if n is None else n
    light = np.clip(n @ (toward * 0.8 + across * 0.35 + up * 0.45), 0, 1)
    uv = np.stack([light * 0.98 + 0.01, np.full(len(v), 0.5)], 1)
    ramp = np.zeros((1, 256, 4), np.uint8)
    ramp[0, :, :3] = np.linspace(0.30, 1.0, 256)[:, None] * np.array(color, float)
    ramp[..., 3] = 255
    fill(xy, v @ toward, f, uv, ramp, np.ones(3), frame, z, False)
    return frame, z


# The frame for drawing the face (m from the middle), and the height of the center of rotation from the chin tip
FRAME = (-0.14, 0.15, 0.14, -0.15)
MIDDLE = 0.12


def portrait(parts, view, chin, scale=1300):
    """A face drawn only with a color for each part and shading. chin is the height of the chin tip."""
    im, near = None, None
    for v, f, color in parts:
        frame, z = shade(v, f, view, FRAME, scale, color, pivot=np.array([0, chin + MIDDLE, 0]))
        if im is None:
            im, near = np.full_like(frame, 255), np.full(z.shape, -np.inf)
        front = z > near
        im[front], near[front] = frame[front], z[front]
    return im.astype(np.uint8)


class Head:
    """The head to compare for each direction. skin and eyes are (vertices, faces), and rest has the vertices of the neutral face.

    What is compared is the skin from the chin line to the hairline, in front of the ears. What sticks out of that is removed pixel by pixel, so that the cut is not jagged.
    """

    SCALE = 1000  # 1 pixel is 1mm

    def __init__(self, skin, eyes, rest, low, high, chin):
        self.v, self.f = skin
        self.eyes = eyes
        self.pivot = np.array([0, chin + MIDDLE, 0])
        area = np.array([[chin - 0.05, chin + 0.30], [-0.15, 0.15]])  # the range of height and depth (m)
        self.uv = (np.asarray(rest, float)[:, 1:] - area[:, 0]) / np.ptp(area, axis=1)
        y, z = (np.linspace(*r, 1024) for r in area)
        self.mask = np.full((1024, 1024, 4), 255, np.uint8)
        self.mask[..., 3] = 255 * ((y > low) & (y < high) & (z[:, None] > EAR))

    def draw(self, v, f, view, uv, mask):
        """The nearest position for each pixel (m) of the faces that face the viewer."""
        across, up, toward = axes(*view)
        p = v - self.pivot
        w, h = round((FRAME[2] - FRAME[0]) * self.SCALE), round((FRAME[1] - FRAME[3]) * self.SCALE)
        frame, z = np.zeros((h, w, 3), np.float32), np.full((h, w), -np.inf)
        side = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]) @ toward
        fill(np.stack([(p @ across - FRAME[0]) * self.SCALE, (FRAME[1] - p @ up) * self.SCALE], 1), p @ toward, f[side > 0], uv, mask, np.ones(3), frame, z, True)
        return z

    def depth(self, view):
        return self.draw(self.v, self.f, view, self.uv, self.mask)

    def seen(self, view):
        """The nearest position for each pixel (m) of the skin and of the eyes (sclera and iris), drawn without cutting at the range to compare. For a model that has no eyes yet, the eyes are all -inf."""
        clear = np.full((1, 1, 4), 255, np.uint8)
        skin, *eyes = (self.draw(v, f, view, np.zeros((len(v), 2)), clear) for v, f in ((self.v, self.f), *self.eyes))
        return skin, np.max(eyes, axis=0, initial=-np.inf)

    def front(self):
        """The points (x, y, z) of the skin seen from the front, one for each pixel. Even where the faces are large, no height is left without points."""
        z, _ = self.seen((0, 0))
        row, column = np.nonzero(np.isfinite(z))
        return np.stack([FRAME[0] + (column + 0.5) / self.SCALE, self.pivot[1] + FRAME[1] - (row + 0.5) / self.SCALE, z[row, column]], 1)

    def region(self, view, depth):
        """The range drawn in depth. Holes of the eyes and mouth are filled. Places left empty by skin outside the range to compare (the chin tip or behind the ears) are not filled.

        Skin outside the range is sometimes visible deep inside an eye hole. Where the sclera or iris is in front of the skin, it is filled as an eye hole.
        """
        skin, eye = self.seen(view)
        return solid(depth) & ~(np.isfinite(skin) & ~np.isfinite(depth) & (skin >= eye))

    def opened(self, view):
        """The area of the sclera and iris visible between the eyelids (mm²)."""
        skin, eye = self.seen(view)
        return float((eye > skin).sum()) * (1000 / self.SCALE) ** 2


class Closeup:
    """Draws part of the face (the mouth or an eye) large and examines the holes inside and which surface is in front."""

    HALF, SCALE = 0.030, 4000  # the range from the middle (m) and the number of pixels per 1m. 1 pixel is 0.0625mm²

    def __init__(self, pieces, x, y):
        """pieces are (material name, vertices, faces, deltas of the expressions, material) of the face. x, y is the position of the middle."""
        self.pieces = [(name, v, np.concatenate([f, f[:, ::-1]]) if look.get("doubleSided") else f, moves) for name, v, f, moves, look in pieces if look.get("alphaMode", "OPAQUE") != "BLEND"]
        skin = next(v for name, v, *_ in self.pieces if name == "Face")
        skin = skin[skin[:, 2] > 0]
        self.pivot = np.array([x, y, skin[np.argsort(np.hypot(skin[:, 0] - x, skin[:, 1] - y))[:20], 2].max()])

    def draw(self, v, f, view):
        """The nearest position for each pixel (m) of the faces that face the viewer."""
        across, up, toward = axes(*view)
        p, n = v - self.pivot, round(2 * self.HALF * self.SCALE)
        side = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]) @ toward
        z = np.full((n, n), -np.inf)
        fill(np.stack([(p @ across + self.HALF) * self.SCALE, (self.HALF - p @ up) * self.SCALE], 1), p @ toward, f[side > 0], np.zeros((len(v), 2)), np.full((1, 1, 4), 255, np.uint8), np.ones(3), np.zeros((n, n, 3), np.float32), z, False)
        return z

    def hole(self, e, view):
        """The area (mm²) where, with expression e, the back side of the skin is visible in front. If the surface inside the mouth or of the sclera is not large enough, the inside of the head (the outline color on the back of the skin) shows between the edges. Even a closed mouth gives nearly 1mm² from pixels at the edges, so lines less than 2 pixels wide are not counted."""
        shapes = [(name, v + moves[e] if e in moves else v, f) for name, v, f, moves in self.pieces]
        seen = np.max([self.draw(v, f, view) for _, v, f in shapes], axis=0)
        back = np.max([self.draw(v, f[:, ::-1], view) for name, v, f in shapes if name == "Face"], axis=0)
        return float(cv2.morphologyEx((back > seen + 1e-4).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).sum()) * (1000 / self.SCALE) ** 2

    def buried(self, e):
        """The worst value and place of the area (mm²) of skin and eye that comes through to the front of the lashes, partway through expression e.

        A shape partway is a straight line between the start and end points. So even if both ends are good, front and back can swap in between. Bright skin or sclera then shows as dots inside the lashes.
        """
        worst = (0.0, "")
        for k in STRENGTHS:
            shapes = [(name, v + moves[e] * k if e in moves else v, f) for name, v, f, moves in self.pieces]
            for view in LASH_TURNS:
                lash, under = (np.max([self.draw(v, f, view) for name, v, f in shapes if name in names], axis=0) for names in (("Lash",), ("Face", "Sclera", "Eye")))
                through = np.isfinite(lash) & (under > lash) & (under < lash + 0.003)  # things that hide the lashes from far in front, such as the nose or forehead, are not counted
                worst = max(worst, (float(through.sum()) * (1000 / self.SCALE) ** 2, f"{k:.0%} seen from yaw {view[0]}°, pitch {view[1]}°"), key=lambda a: a[0])
        return worst

    def gazed(self, e, bone, angles):
        """The iris when the bone of the eye (bone) is turned to angles (degrees left-right and up-down) with expression e.

        Returns the worst value and place of each of these: the area that comes out in front of the eyelid and skin (mm²), and the ratio of the iris in the opening that is hidden by the sclera.
        """
        shapes = {name: (v + moves[e] if e in moves else v, f) for name, v, f, moves in self.pieces if name in ("Face", "Sclera")}
        v, f, moves = next(p[1:] for p in self.pieces if p[0] == "Eye" and p[1][:, 0].mean() > 0)
        v = v + moves[e] if e in moves else v
        out, sunk = (0.0, ""), (0.0, "")
        for view in GAZE_TURNS:
            lid, white = (self.draw(*shapes[name], view) for name in ("Face", "Sclera"))
            for side, down in angles:
                turn = Rotation.from_euler("YX", [side, down], degrees=True)
                iris = self.draw(turn.apply(v - bone) + bone, f, view)
                where = f"yaw {side:g}°, down {down:g}°, seen from yaw {view[0]}°"
                shown = iris > lid
                through = float((shown & np.isfinite(lid)).sum()) * (1000 / self.SCALE) ** 2
                out = max(out, (through, where), key=lambda a: a[0])
                if shown.sum() * (1000 / self.SCALE) ** 2 > 4:  # for an eye that is almost closed, the ratio has no meaning
                    sunk = max(sunk, (float((shown & (white > iris)).sum() / shown.sum()), where), key=lambda a: a[0])
        return out, sunk


def gaze(glb):
    """The position of the bone of the character's left eye, and the directions of the eye bone at the gaze limits (left-right, up-down and diagonal) (degrees, positive to the left and down)."""
    vrm, nodes = glb.g["extensions"]["VRMC_vrm"], glb.g["nodes"]
    parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    i, at = vrm["humanoid"]["humanBones"]["leftEye"]["node"], np.zeros(3)
    while i is not None:
        assert np.allclose(nodes[i].get("rotation", (0, 0, 0, 1)), (0, 0, 0, 1)), "a bone on the way to the eye bone has a rotation"
        at, i = at + nodes[i].get("translation", (0, 0, 0)), parent.get(i)
    inner, outer, down, up = (vrm["lookAt"][f"rangeMap{k}"]["outputScale"] for k in ("HorizontalInner", "HorizontalOuter", "VerticalDown", "VerticalUp"))
    return at, [(a, b) for a in (0, outer, -inner) for b in (0, down, -up)]


FEELINGS, SHAPES = ("happy", "relaxed", "sad", "angry", "surprised"), ("aa", "ih", "ou", "ee", "oh")


def spoken(glb, face, height):
    """The mouth when talking with an emotion. Adds the mouth shapes (100%) to the emotions (50% and 100%) and measures the area flipped around the mouth (mm²) and the mouth width (mm). {emotion: {combination: value}}

    The weights of the mouth shapes are reduced as overrideMouth of VRM defines. Movements that were made separately are added together, so when two shapes that both narrow the mouth are combined, the width goes below 0 and the surface flips.
    """
    v, f, moves = face
    rule = glb.g["extensions"]["VRMC_vrm"]["expressions"]["preset"]
    middle = np.array([0, height, v[np.hypot(v[:, 0], v[:, 1] - height) < 0.004, 2].max()])
    ring = min(rims(f), key=lambda r: np.linalg.norm(v[r].mean(0) - middle))
    right, left = ring[v[ring, 0].argmin()], ring[v[ring, 0].argmax()]
    g = f[(np.abs(v[f].mean(1) - middle) < [0.03, 0.03, 0.04]).all(1)]
    across = lambda p: np.cross(p[g[:, 1]] - p[g[:, 0]], p[g[:, 2]] - p[g[:, 0]])
    rest, out = across(v), {}
    for a in FEELINGS:
        out[a] = {}
        for k in (0.5, 1.0):
            left_over = 1 - {"none": 0, "blend": k, "block": 1}[rule[a].get("overrideMouth", "none")]
            for b in SHAPES:
                p = v + k * moves[a] + left_over * moves[b]
                n = across(p)
                over = np.linalg.norm(n[(n * rest).sum(1) < 0], axis=1).sum() / 2 * 1e6
                out[a][f"{a} {k:.0%} + {b}"] = {"flipped area (mm²)": over, "mouth width (mm)": (p[left, 0] - p[right, 0]) * 1000}
    return out


def around(mine, theirs, views):
    """Draw two heads from each direction and compare them. {direction: value}"""
    out = {}
    for view in views:
        a, b = mine.depth(view), theirs.depth(view)
        both = np.isfinite(a) & np.isfinite(b)
        gap = np.abs(a[both] - b[both]) * 1000
        out[f"yaw {view[0]}°, pitch {view[1]}°"] = {"outline error (95% mm)": outline(mine.region(view, a), theirs.region(view, b), 1000 / Head.SCALE)[1], "depth error (95% mm)": np.percentile(gap, 95)}
    return out


def solid(z):
    """The range that was drawn. Holes inside are filled."""
    shapes, _ = cv2.findContours(np.isfinite(z).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return cv2.drawContours(np.zeros(z.shape, np.uint8), shapes, -1, 1, -1).astype(bool)


def worst(table, name):
    """The worst of the values for each direction, and its direction."""
    view = max(table, key=lambda k: table[k][name])
    return table[view][name], view


LOST = "the model does not have the parts"
NEAR = 0.05  # a surface farther than this from the reference is not a counterpart of it (m)


def bodies(glb, art, body, wanted, out):
    """Body parts: the distance from the surface of the reference, and dents. Returns the parts that cannot be compared: {part: reason}"""
    parts = {}
    for _, name, v, f, *_ in glb.parts():
        for part in wanted:
            if name in art["parts"][part]["materials"]:
                parts.setdefault(part, []).append((v.astype(float), f))
    lost = {part: LOST for part in wanted if part not in parts}
    for part, pieces in parts.items():
        rule = art["parts"][part]
        at = np.cumsum([0, *[len(v) for v, _ in pieces]])
        m = Surface(np.concatenate([v for v, _ in pieces]), np.concatenate([f + a for a, (_, f) in zip(at, pieces)]))
        low, high = rule.get("height", [-1, 3])
        keep = np.flatnonzero((m.v[:, 1] > low) & (m.v[:, 1] < high))
        where = f"at the heights {low:g} to {high:g} m"
        if not np.isin(keep, m.f).any():  # vertices without faces are not a surface
            lost[part] = f"the model has no surface {where}"
            continue
        q = keep[pick(keep, SAMPLE)]
        s, i = body.signed(m.v[q])
        close = np.abs(s) < NEAR
        if not close.any():
            lost[part] = f"no surface of the model is within {NEAR * 1000:g} mm of the reference {where}"
            continue
        out[part] = {}
        if rule["kind"] == "skin":
            out[part] |= {"distance from the reference (mean mm)": np.abs(s[close]).mean() * 1000, "distance from the reference (95% mm)": np.percentile(np.abs(s[close]), 95) * 1000}
        else:
            out[part] |= {"reference poke-through ratio": (s[close] < -0.002).mean(), "gap to the reference (median mm)": np.median(s[close]) * 1000}
        rise, usual = m.dent(m.v[q], m.n[q]), np.maximum(0, body.dent(body.p[i], body.m[i]))
        extra = rise - usual
        if np.percentile(extra, 99.5) > WAVE:
            pleats = Pleats(m)
            extra = np.array([pleats.dent(k, r) for k, r in zip(q, rise)]) - usual
        k = np.argmax(extra)
        out[part]["dent (99.5% mm)"] = np.percentile(extra, 99.5), [round(float(x), 3) for x in m.v[q[k]]]
    return lost


def silhouettes(glb, art, base, out, picture, hands):
    """Draw the body from each direction and measure how far the reference sticks out of the outline of the clothes and skin. hands: also compare the hands of the human body."""
    pieces = [(v.astype(float), f) for node, name, v, f, *_ in glb.parts() if any(name in p["materials"] for p in art["parts"].values()) or node == "BodyMesh"]
    at = np.cumsum([0, *[len(v) for v, _ in pieces]])
    v, f = np.concatenate([v for v, _ in pieces]), np.concatenate([f + a for a, (_, f) in zip(at, pieces)])
    b, g = base["vertices"].astype(float), base["triangles"]
    names = [str(n) for n in base["joint_names"]]
    g = g[((base["weights"][:, names.index("head")] < 0.02)[g] & (b[g, 1] < v[:, 1].max() - 0.01)).all(1)]  # the human head is not used
    if not hands:  # for a model whose hands are compared with the hand reference (hand_check.py), the human hands are not used either
        palm = [i for i, n in enumerate(names) if n[4:] == "Hand" or any(k in n for k in ("Thumb", "Index", "Middle", "Ring", "Little"))]
        g = g[(base["weights"][:, palm].sum(1)[g] < 0.02).all(1)]
    n, m = normals(v, f), normals(b, g)
    tall = v[:, 1].max()  # the upper end of the neck
    pivot, box, scale = np.array([0, tall / 2, 0]), (-0.50, tall / 2 + 0.14, 0.50, -tall / 2 - 0.14), 500
    table, sheet = {}, []
    for view in BODY_TURNS:
        flat, z = shade(v, f, view, box, scale, (235, 225, 215), n, pivot)
        inner = np.isfinite(shade(b, g, view, box, scale, n=m, pivot=pivot)[1])
        mine = np.isfinite(z)
        over = cv2.distanceTransform((~mine).astype(np.uint8), cv2.DIST_L2, 5)[inner & ~mine]
        table[f"yaw {view[0]}°, pitch {view[1]}°"] = {"reference overhang (max mm)": float(over.max(initial=0)) * 1000 / scale}
        if view[0] % 90 == 0 or view[1] == 0 and view[0] % 60 == 0:
            flat = np.where(mine[..., None], flat, 255).astype(np.uint8)
            flat[inner & ~cv2.erode(inner.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)] = (60, 60, 230)
            sheet.append(flat[:, 90:-90])
    out["body outline"] = {"reference overhang (worst view mm)": worst(table, "reference overhang (max mm)"), "by_view": table}
    half = len(sheet) // 2
    cv2.imwrite(str(picture), np.vstack([np.hstack(sheet[:half]), np.hstack(sheet[half : 2 * half])]))


def heads(glb, art, reference, wanted, out, picture):
    """Head and expressions: surface error, eye corners, dents, outline and depth for each direction, how it moves, and gaps in closed eyes. Returns the areas that cannot be compared: {area: reason}"""
    face = next(((v.astype(float), f, moves) for _, name, v, f, _, _, moves, _ in glb.parts() if name == "Face"), None)
    if face is None:
        return dict.fromkeys(wanted, LOST)
    v, f, moves = face
    marks, low, skip = art["face"]["marks"], art["face"]["low"], art["face"]["skip"]
    # The upper end of the comparison. If it crossed the eyes, a small difference in the eyelid line would open the eye hole to the outside, and the outline would cut in to the edge of the eye
    high = max(marks["brow"] + 0.015, np.max(marks["eye"], 0)[1] + 0.009)
    chin = art["face"]["marks"]["chin"]
    skull = Surface(reference["skin/v"], reference["skin/f"])
    whole = [(name, v.astype(float), f, m, look) for node, name, v, f, _, _, m, look in glb.parts() if node == "Face"]
    pieces = [p[:4] for p in whole]
    posed = lambda v, m, e: v + m[e] if e in m else v
    taught = lambda part, e: reference[f"{part}/v"].astype(float) + (reference[f"{part}/{e}"] if f"{part}/{e}" in reference else 0)
    mine = lambda e=None: Head((posed(v, moves, e), f), [(posed(p, m, e), g) for name, p, g, m in pieces if name in ("Sclera", "Eye")], v, low, high, chin)
    theirs = lambda e=None: Head((taught("skin", e), reference["skin/f"]), [(taught(k, e), reference[f"{k}/f"]) for k in ("sclera", "iris")], reference["skin/v"], low, high, chin)

    def dents(e):
        """The depth of the dents with expression e (minus the same place of the reference), and the place."""
        m = Surface(posed(v, moves, e), f)
        rest = v[m.first]
        keep = (m.n[:, 2] > 0.1) & (rest[:, 1] > low)
        for x, y, rx, ry in skip:
            keep &= ((np.abs(rest[:, 0]) - x) / rx) ** 2 + ((rest[:, 1] - y) / ry) ** 2 > 1
        q = np.flatnonzero(keep)
        q = q[pick(q, 2500)]
        other = Surface(taught("skin", e), reference["skin/f"])
        _, i = other.signed(m.v[q])
        d = m.dent(m.v[q], m.n[q]) - np.maximum(0, other.dent(other.p[i], other.m[i]))
        return m, rest, q, (np.percentile(d, 99.5), [round(float(x), 3) for x in m.v[q[np.argmax(d)]]])

    if "head" in wanted:
        m, rest, _, dent = dents(None)
        near = np.flatnonzero((m.n[:, 2] > 0.1) & (rest[:, 1] > low) & (rest[:, 2] > 0))
        near = near[pick(near, SAMPLE)]
        s, _ = skull.signed(m.v[near])
        gap = np.abs(s) * 1000
        ahead = v[v[:, 2] > 0]  # so that points of the back of the head, which overlap in the front view, are not mistaken for the edge of the eye
        eye = [abs(ahead[np.argmin(np.hypot(*(ahead[:, :2] - at).T)), 2] - lid(reference, at)) * 1000 for at in np.array(art["face"]["marks"]["eye"])]
        table = around(mine(), theirs(), HEAD_TURNS)
        out["head"] = {
            "distance from the reference (mean mm)": gap.mean(),
            "distance from the reference (95% mm)": (np.percentile(gap, 95), [round(float(x), 3) for x in m.v[near[np.argmax(gap)]]]),
            "chin ahead of the profile above it (mm)": jut(mine().front(), chin),
            "eye corner depth error (max mm)": max(eye),
            "dent (99.5% mm)": dent,
            "outline error (worst view mm)": worst(table, "outline error (95% mm)"),
            "depth error (worst view mm)": worst(table, "depth error (95% mm)"),
            "by_view": table,
        }
    if "expressions" in wanted:
        taught_v = reference["skin/v"].astype(float)
        near = cKDTree(taught_v)
        opened = {}
        for who, make in (("model", mine), ("reference", theirs)):
            for e in (None, *moves):
                head = make(e)
                opened[who, e] = np.array([head.opened(t) for t in ((0, 0), (45, 0), (-45, 0), (0, 30), (0, -30))])
        lips = Closeup(whole, 0, marks["mouth"])
        eye = Closeup(whole, *np.mean(marks["eye"], 0))
        bone, angles = gaze(glb)

        def looked(e):
            """The values around the eyes. The consuming app moves the gaze during talking, so it combines with every expression."""
            through, sunk = eye.gazed(e, bone, angles)
            return {
                "iris in front of the eyelid at the gaze limits (worst combination mm²)": through,
                "iris ratio hidden by the sclera at the gaze limits (worst combination)": sunk,
                "hole inside the eye (worst view mm²)": max((eye.hole(e, t), f"yaw {t[0]}°, pitch {t[1]}°") for t in MOUTH_TURNS),
            }

        out["expression neutral"] = looked(None)
        talk = spoken(glb, face, marks["mouth"])
        for e in moves:
            if f"skin/{e}" not in reference:
                continue
            m, rest, q, dent = dents(e)
            d, i = near.query(rest[q], 4)
            k = 1 / (d + 1e-4) ** 2
            goal = np.einsum("ij,ijk->ik", k / k.sum(1, keepdims=True), reference[f"skin/{e}"].astype(float)[i])
            off = np.linalg.norm(moves[e][m.first][q] - goal, axis=1) * 1000
            table = around(mine(e), theirs(e), FACE_TURNS)
            row = {
                "dent (99.5% mm)": dent,
                "cheek and jaw motion error (95% mm)": (np.percentile(off, 95), [round(float(x), 3) for x in rest[q[np.argmax(off)]]]),
                "outline error (worst view mm)": worst(table, "outline error (95% mm)"),
                "hole inside the mouth (worst view mm²)": max((lips.hole(e, t), f"yaw {t[0]}°, pitch {t[1]}°") for t in MOUTH_TURNS),
                "by_view": table,
            }
            if e in (*FEELINGS, "blink"):
                row |= looked(e)
                row["skin or sclera through the lashes at partial strength (worst case mm²)"] = eye.buried(e)
            if e in talk:
                row["area flipped by combined mouth shapes (worst combination mm²)"] = worst(talk[e], "flipped area (mm²)")
                row["mouth width with combined mouth shapes (narrowest combination mm)"] = min((q["mouth width (mm)"], name) for name, q in talk[e].items())
                row["by_combination"] = talk[e]
            if (opened["reference", e] < 0.05 * opened["reference", None]).all():  # an expression whose eyes are fully closed in the reference must look closed from every direction
                row["unclosed eye area (worst view mm²)"] = opened["model", e].max()
            out[f"expression {e}"] = row
    # Comparison image: the model on top, the reference below
    look = lambda e: [(posed(p, m, e), g, LOOK[k]) for name, p, g, m in pieces for k in LOOK if name.startswith(k)]
    base = lambda e: [(taught(k, e), reference[f"{k}/f"], c) for k, c in REFERENCE.items() if f"{k}/v" in reference]
    row = lambda parts, views: np.hstack([portrait(parts, t, chin) for t in views])
    if "head" in wanted:
        sides = [(a, 0) for a in (-90, -45, 0, 45, 90)] + [(0, 30), (0, -30), (45, 30), (45, -30)]
        cv2.imwrite(str(picture.with_stem(picture.stem + "-head")), np.vstack([row(look(None), sides), row(base(None), sides)]))
    if "expressions" in wanted:
        sides = [(0, 0), (45, 0), (90, 0)]
        rows = [np.hstack([row(look(e), sides), row(base(e), sides)]) for e in moves if f"skin/{e}" in reference]
        cv2.imwrite(str(picture.with_stem(picture.stem + "-expressions")), cv2.resize(np.vstack(rows), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    return {}


def main(model, body, head, config, result, picture, *only):
    config = json.loads(Path(config).read_text())
    art = config["body"]
    glb, picture = Glb(model), Path(picture)
    known = {"body", "head", "expressions", *art["parts"]}
    assert set(only) <= known, f"choose the area from: {', '.join(sorted(known))}"
    only = set(only) or {"body", "head", "expressions"}
    base, out = np.load(body), {}
    parts = [p for p in art["parts"] if "body" in only or p in only]
    missing = bodies(glb, art, Surface(base["vertices"], base["triangles"]), parts, out) if parts else {}
    if parts and not missing:
        silhouettes(glb, art, base, out, picture, "hand" not in config)
        if "body" not in only:  # Until there are clothes, the overhang cannot be measured. Use only the image
            del out["body outline"]
    if only & {"head", "expressions"}:
        missing |= heads(glb, art, dict(np.load(head)), only & {"head", "expressions"}, out, picture)
    bad = bool(missing)
    for part, reason in sorted(missing.items()):
        print(f"✗ {part}: {reason}")
    bad |= judge({f"{part} / {name}": value for part, values in out.items() for name, value in values.items() if name not in ("by_view", "by_combination")}, limits("reference", config))
    Path(result).write_text(json.dumps(out, ensure_ascii=False, indent=2, default=float) + "\n")
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
