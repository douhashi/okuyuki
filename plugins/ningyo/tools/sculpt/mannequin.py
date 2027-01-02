"""How to use the character's body reference (made by fit.py, which solves the body shape parameters of the shared human body to fit the design sheets) and hand reference (made by hand_fit.py, which fits the shared hand to the arm).

Mannequin: closes the remaining offsets of the bone positions (a few mm) by stretching and shrinking, and serves as the source from which the bone weights are copied to the surfaces.
Bare: returns the distance from the surface of the body reference. Used so that the surfaces of the clothes and shoes do not go inside the body.
BareHand: reads the distance from the surface of the palm, the cross sections of the fingers, the places of the nails and the bone weights from the hand reference.

The distances take the longest of all to calculate, so Bare and BareHand keep them (reuse.py), and calculate them again only when the reference, the arguments or the tools change.
"""

import io
from pathlib import Path

import numpy as np
from mesh import adjacency, edges_of, gradient, smoothstep, unit
from places import ROOT
from reuse import kept
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree
from vrm import FINGERS, SIDES, arc

REFERENCE = ROOT / "reference/gnm/gnm.npz"


class Mannequin:
    def __init__(self, sk, tips, base):
        z, base = np.load(REFERENCE), np.load(base)
        names = [str(n) for n in z["joint_names"]]
        gj = dict(zip(names, base["joints"].astype(float)))
        at = {n: sk.at[n] for n in names if n in sk.at} | {k.replace("Distal", "Tip"): v for k, v in tips.items()}
        child = {"hips": "spine", "spine": "chest", "chest": "upperChest", "upperChest": "neck", "neck": "head"}
        for s in SIDES:
            child |= {s + a: s + b for a, b in [("Shoulder", "UpperArm"), ("UpperArm", "LowerArm"), ("LowerArm", "Hand"), ("Hand", "MiddleProximal"), ("UpperLeg", "LowerLeg"), ("LowerLeg", "Foot"), ("Foot", "Toes")]}
            for f, js in FINGERS.items():
                child |= {s + f + a: s + f + b for a, b in zip(js, [*js[1:], "Tip"])}
        v, w = base["vertices"].astype(float), z["weights"]
        out = np.zeros_like(v, dtype=float)
        for i, n in enumerate(names):
            if n in child:
                a, b = gj[n], gj[child[n]]
                p, q = at[n], at[child[n]]
                r = arc(b - a, q - p)
                axis = unit(b - a)
                along = np.linalg.norm(q - p) / np.linalg.norm(b - a)
                m = r @ (np.eye(3) + (along - 1) * np.outer(axis, axis))
            else:  # parts with no bone beyond them (head, toes, fingertips, eyes) are only moved in parallel
                p, a, m = at.get(n, at["head"]), gj[n], np.eye(3)
            out += w[:, i : i + 1] * ((v - a) @ m.T + p)
        self.v, self.names = out, names
        order = {n: i for i, n in enumerate(sk.names)}
        self.w = np.zeros((len(v), len(sk.names)))
        fold = [order[n if n in order else n.replace("Tip", "Distal")] for n in names]
        for i, k in enumerate(fold):
            self.w[:, k] += w[:, i]
        # Forearm twist: in the same ratio as the helper bones of the reference, the skin follows the rotation of the hand more, the closer it is to the wrist
        share = {str(n): z["twist_weights"][:, i] for i, n in enumerate(z["twist_names"])}
        for s in SIDES:
            low = order[s + "LowerArm"]
            for k in (1, 2, 3):
                part = np.minimum(share[f"{s}_elbow_twist_{k}"], self.w[:, low])
                self.w[:, order[f"{s}LowerArmTwist{k}"]] += part
                self.w[:, low] -= part
        self.tree = cKDTree(out)

    def weights(self, m, only=None, smooth=8, near=6):
        """Copy the weights of the vertices of a surface from the nearest places of the reference and smooth them. only: the numbers of the bones that may be used."""
        w = self.w
        tree, rows = self.tree, np.arange(len(w))
        if only is not None:
            rows = np.flatnonzero(w[:, only].sum(1) > 0.5)
            tree = cKDTree(self.v[rows])
        d, i = tree.query(m.v, near)
        k = 1 / np.maximum(d, 1e-4) ** 2
        out = np.einsum("ij,ijk->ik", k / k.sum(1, keepdims=True), w[rows][i])
        if only is not None:
            mask = np.zeros(w.shape[1])
            mask[only] = 1
            out *= mask
        ring = adjacency(len(m.v), edges_of(m.f))
        for _ in range(smooth):
            out = 0.5 * out + 0.5 * (ring @ out)
        return out / out.sum(1, keepdims=True)


def lattice_points(lo, size, step):
    return (np.stack(np.meshgrid(*[np.arange(k) for k in size], indexing="ij"), -1) * step + lo).reshape(-1, 3)


def distances(v, f, q):
    """The approximate distance from the surface to the points q (positive outside)."""
    c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    a, b, d = (v[f[:, k]] for k in range(3))
    p = np.concatenate([(a + b + d) / 3, (a + b) / 2, (b + d) / 2, (d + a) / 2])
    n = np.tile(unit(c), (4, 1))
    near, i = cKDTree(p).query(q, 6, workers=4)
    side = ((q[:, None] - p[i]) * n[i] / np.maximum(near, 1e-4)[..., None]).sum((1, 2))
    return near[:, 0] * np.where(side < 0, -1, 1)


def measured(shape, own, name, base, more):
    """What shape.measure calculates from the contents of the reference base, or the kept result of the same calculation. A class that was made from own (Bare or BareHand) may calculate in another way, so its results are not kept."""
    data = Path(base).read_bytes()
    make = lambda: shape.measure(np.load(io.BytesIO(data)), *more)
    constants = {k: v for k, v in vars(own).items() if k.isupper()}
    return kept(f"{name} ({Path(base).name})", (data, constants, more), make) if type(shape) is own else make()


class Bare:
    """The distance from the surface of the body reference (positive outside, m). It is kept as a grid, and the fine bumps of the body are smoothed."""

    STEP = 0.005

    def __init__(self, base, lo=(-0.36, 0.0, -0.13), hi=(0.36, 1.41, 0.145), soft=1.4):
        self.lo = np.array(lo)
        self.grid = measured(self, Bare, "distances from the body", base, (self.lo, np.array(hi), soft))

    def measure(self, z, lo, hi, soft):
        v, f = z["vertices"].astype(float), z["triangles"]
        size = np.round((hi - lo) / self.STEP).astype(int) + 1
        s = distances(v, f, lattice_points(lo, size, self.STEP)).reshape(size)
        # Small differences between the left and right of the body come from uneven drawing in the design sheets, so average them
        return gaussian_filter((s + s[::-1]) / 2, soft)

    def __call__(self, p):
        return map_coordinates(self.grid, ((p - self.lo) / self.STEP).T, order=1, mode="nearest")


class BareHand:
    """The hand reference (left, build pose). The surface of the reference is coarse and has creases at the finger bases. So it is read as distances smoothed on a grid, and as tubes that make the cross sections of the fingers smooth curves.

    When called, it returns the distance from the surface (positive outside, m): the smoothed distance for the palm, the tube for the fingers, and a value between them for the finger bases.
    """

    STEP = 0.001
    START = (0.10, 0.28)  # the section where the palm distance changes to the finger tube (ratio to the finger length)

    def __init__(self, base, soft=1.0):
        vars(self).update(measured(self, BareHand, "distances from the hand", base, (soft,)))

    def measure(self, z, soft):
        """Everything this object holds."""
        self.v, self.w = z["skin/v"].astype(float), z["skin/w"].astype(float)
        self.names = [str(n) for n in z["names"]]
        self.at = dict(zip(self.names, z["joints"]))
        self.lo = self.v.min(0) - 0.012
        # The fine grid is measured only near the surface, and places away from it are filled with the values of a grid 4 times coarser
        rough = np.ceil((self.v.max(0) + 0.012 - self.lo) / self.STEP / 4).astype(int) + 1
        far = distances(self.v, z["skin/f"], lattice_points(self.lo, rough, self.STEP * 4)).reshape(rough)
        size = (rough - 1) * 4 + 1
        cells = lattice_points(self.lo, size, self.STEP)
        s = map_coordinates(far, ((cells - self.lo) / (self.STEP * 4)).T, order=1, mode="nearest")
        close = np.abs(s) < 0.005
        s[close] = distances(self.v, z["skin/f"], cells[close])
        self.grid = gaussian_filter(s.reshape(size), soft)
        self.tree = cKDTree(self.v)
        nail, share = z["nail/v"].astype(float), z["nail/w"]
        self.nails, self.tubes = {}, {}  # nails: the angle of the middle of the nail, from up of the cross section
        for f, js in FINGERS.items():
            a, b = self.at[f"left{f}Proximal"], self.at[f"left{f}Tip"]
            d = unit(b - a)
            mine = nail[share[:, [k for k, n in enumerate(self.names) if n.startswith(f"left{f}")]].sum(1) > 0.5]
            # The direction in which the nail plate is thinnest is the direction the front of the nail faces
            up = np.linalg.svd(mine - mine.mean(0))[2][2]
            up = unit(up - (up @ d) * d)
            up = up if up @ (mine.mean(0) - a - d * ((mine.mean(0) - a) @ d)) > 0 else -up
            q = self.tubes[f] = self.tube(a, d, up, np.linalg.norm(b - a))
            # Place it where the direction of the tube surface matches the direction of the front of the reference nail (the angle around the finger, from up)
            t = np.clip((mine.mean(0) - a) @ d / q["long"], 0, 0.88)
            angle = np.radians(np.arange(-60, 61, 2.0))
            face = unit(gradient(lambda p: self.finger(f, p)[0], self.on(f, np.full(len(angle), t), angle)))
            self.nails[f] = angle[np.argmax(face @ up)]
        # The narrow gaps between the finger bases are too fine for the cells of the surface. Smooth them widely with the distances around them, to make shallow valleys
        wide = gaussian_filter(self.grid, 0.0024 / self.STEP)
        near = cKDTree(self.webs()).query(cells)[0].reshape(size)
        self.grid += (wide - self.grid) * smoothstep(0.011, 0.005, near)
        return vars(self)

    def palm(self, p):
        return map_coordinates(self.grid, ((p - self.lo) / self.STEP).T, order=1, mode="nearest")

    def tube(self, a, d, up, long):
        """Read a finger as cross sections around the axis a + s·d. Turns the offset of the middle and the radius in each direction into cubic curves along the axis."""
        side = np.cross(d, up)
        s = np.linspace(0.26, 0.86, 25) * long
        angle = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        way = np.cos(angle)[:, None] * up + np.sin(angle)[:, None] * side

        def reach(center):
            lo, hi = np.zeros((len(s), len(angle))), np.full((len(s), len(angle)), 0.013)
            # So that it does not reach the next finger, search from the inside out for the first place that leaves the surface
            r = np.linspace(0, 0.013, 53)
            out = self.palm((center[:, None, None] + r[None, None, :, None] * way[None, :, None]).reshape(-1, 3)).reshape(len(s), len(angle), len(r)) > 0
            k = np.where(out.any(2), out.argmax(2), len(r) - 1)
            lo, hi = r[np.maximum(k - 1, 0)], r[k]
            for _ in range(12):
                m = (lo + hi) / 2
                inside = self.palm((center[:, None] + m[..., None] * way[None]).reshape(-1, 3)).reshape(m.shape) < 0
                lo, hi = np.where(inside, m, lo), np.where(inside, hi, m)
            return (lo + hi) / 2

        center = a + s[:, None] * d
        for _ in range(4):
            r = reach(center)
            x, y = (r * np.cos(angle)), (r * np.sin(angle))
            center = center + (x.max(1) + x.min(1))[:, None] / 2 * up + (y.max(1) + y.min(1))[:, None] / 2 * side
        off = np.stack([(center - a) @ up, (center - a) @ side], 1)
        t = s / long
        terms = [np.ones_like(angle), np.cos(angle), np.sin(angle), np.cos(2 * angle), np.sin(2 * angle), np.cos(3 * angle), np.sin(3 * angle)]
        shape = np.linalg.lstsq(np.stack(terms, 1), reach(center).T, rcond=None)[0].T
        return {"a": a, "d": d, "up": up, "side": side, "long": long, "off": np.polyfit(t, off, 2), "shape": np.polyfit(t, shape, 3)}

    def finger(self, f, p):
        """(distance from the surface of the finger tube, position along the axis). The fingertip is closed with a round shape 1.3 times as long as the radius."""
        q = self.tubes[f]
        s = (p - q["a"]) @ q["d"] / q["long"]
        cap = 1.3 * self.radius(f, 0.88) / q["long"]
        t = np.clip(s, self.START[0], 1 - cap)
        up, side = (np.polyval(q["off"][:, k], t) for k in (0, 1))
        x, y = (p - q["a"]) @ q["up"] - up, (p - q["a"]) @ q["side"] - side
        c = [np.polyval(q["shape"][:, k], t) for k in range(7)]
        far = np.maximum(np.hypot(x, y), 1e-9)
        # Get the angles from the multiple-angle formulas of cos and sin
        u, v = x / far, y / far
        r = c[0] + c[1] * u + c[2] * v + c[3] * (2 * u * u - 1) + c[4] * 2 * u * v + c[5] * (4 * u**3 - 3 * u) + c[6] * (3 * v - 4 * v**3)
        return (np.hypot(far / r, np.maximum(0, s - t) / cap) - 1) * r, s

    def on(self, f, t, angle):
        """Points on the surface of the finger tube. t: the ratio of the length. angle: the angle around the finger, from the front side of the nail."""
        q = self.tubes[f]
        cap = 1.3 * self.radius(f, 0.88) / q["long"]
        k = np.minimum(t, 1 - cap)
        turns = [np.ones_like(angle), np.cos(angle), np.sin(angle), np.cos(2 * angle), np.sin(2 * angle), np.cos(3 * angle), np.sin(3 * angle)]
        r = sum(np.polyval(q["shape"][:, i], k) * x for i, x in enumerate(turns)) * np.sqrt(np.clip(1 - ((t - k) / cap) ** 2, 0, 1))
        x, y = np.polyval(q["off"][:, 0], k) + r * np.cos(angle), np.polyval(q["off"][:, 1], k) + r * np.sin(angle)
        return q["a"] + (t * q["long"])[..., None] * q["d"] + x[..., None] * q["up"] + y[..., None] * q["side"]

    def radius(self, f, t):
        """The average radius (m) at the ratio t of the finger length."""
        return float(np.polyval(self.tubes[f]["shape"][:, 0], t))

    def __call__(self, p):
        best, t = np.full(len(p), np.inf), np.zeros(len(p))
        for f in self.tubes:
            d, s = self.finger(f, p)
            near = d < best
            best, t = np.where(near, d, best), np.where(near, smoothstep(*self.START, s), t)
        return self.palm(p) * (1 - t) + np.where(t > 0, best, 0) * t

    def webs(self):
        """The places between the bases of neighboring fingers (3, 3)."""
        roots = [self.at[f"left{f}Proximal"] + self.tubes[f]["d"] * self.tubes[f]["long"] * 0.15 for f in ("Index", "Middle", "Ring", "Little")]
        return (np.array(roots[1:]) + roots[:-1]) / 2

    def weights(self, m, sk, fore, smooth=3, near=6):
        """The weights of the vertices of a surface. From the wrist out, copy the weights of the reference hand. The rest uses the forearm weights fore."""
        d, i = self.tree.query(m.v, near)
        k = 1 / np.maximum(d, 1e-4) ** 2
        w = np.einsum("ij,ijk->ik", k / k.sum(1, keepdims=True), self.w[i])
        w[(m.v - self.at["leftHand"]) @ unit(self.at["leftHand"] - self.at["leftLowerArm"]) < -0.06] = 0
        out = np.zeros((len(m.v), len(sk.names)))
        for k, n in enumerate(self.names):
            if n != "leftLowerArm":
                out[:, sk.index(n.replace("Tip", "Distal"))] += w[:, k]
        ring = adjacency(len(m.v), edges_of(m.f))
        for _ in range(smooth):
            out = 0.5 * out + 0.5 * (ring @ out)
        # The surface between two finger bases spans both fingers. If the border is not widened, it folds over when the fingers come together
        soft = smoothstep(0.010, 0.004, cKDTree(self.webs()).query(m.v)[0])[:, None]
        for _ in range(12):
            out = out + 0.5 * soft * (ring @ out - out)
        return out + (1 - out.sum(1, keepdims=True)) * fore
