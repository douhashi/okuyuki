# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Compares the left hand of the finished model with the hand reference (the output of hand_fit.py). Reports the size, the thickness and bend of the fingers, the gaps, the nails, the bones, and the flaws when the fingers bend, as numbers and an image.

Usage: ningyo run tools/sculpt/hand_check.py <model.vrm> <hand reference.npz> <settings JSON> <result.json> <comparison image.png>
Both are compared with the bones in the T-pose and the wrists matched, because what the consuming app shows is not the build pose but the shape after the bones have moved it.
The surface of the hand is chosen from the materials attached to the bone at the tip of the index finger. The nails must be in a separate node (Nails). For the right hand, it only checks whether the shape is the mirror image of the left hand.
In the image, the model is on top and the reference below. If a value is outside the limits (hand in limits.json), it exits with 1.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from compare import Surface, normals, pick, shade, solid, weld
from hand_fit import MIDDLE, NAIL, SKIN, TURNS, picture, skinned
from pierce import globals_of
from quality import Glb, judge, lab, limits, outline
from vrm import FINGERS

FOUR = ("Index", "Middle", "Ring", "Little")
NAMES = {"Thumb": "thumb", "Index": "index finger", "Middle": "middle finger", "Ring": "ring finger", "Little": "little finger"}
GRIP = {"Proximal": 68, "Intermediate": 88, "Distal": 48}  # the joint angles when the bend is 1 (same as tools/motion/rig.ts)
# The bend of the fingers (index finger to little finger) and of the thumb. They correspond to curl and thumb in the motion settings
POSES = {"fist": ((0.92, 0.95, 0.97, 0.98), 0.85), "pinch": ((0.50, 0.30, 0.24, 0.20), 0.55), "count": ((0.0, 0.05, 0.95, 0.96), 0.85)}
AROUND = [(a, e) for e in (0, 30, -30) for a in range(0, 360, 45)] + [(0, 89.9), (0, -89.9)]


class Hand:
    """A hand in the T-pose. skin and nail are (vertices, faces, weights). The weights are in the order of names."""

    def __init__(self, names, at, skin, nail):
        self.names, self.at, self.skin, self.nail = names, at, skin, nail
        self.v, self.f, self.w = skin

    def finger(self, name):
        return [k for k, n in enumerate(self.names) if name in n and "Metacarpal" not in n]

    def share(self, name):
        return self.w[:, self.finger(name)].sum(1)

    def axis(self, name):
        """The base of a finger and the direction toward its tip."""
        a = self.at[self.names.index(f"left{name}Proximal")]
        d = self.at[self.names.index(f"left{name}Distal")] - a
        return a, d / np.linalg.norm(d)

    def posed(self, curls, thumb):
        """The bent fingers as (skin vertices, nail vertices, bone positions)."""
        turn = {"leftThumbMetacarpal": (18 * thumb, 12 + 6 * thumb, -6 - 14 * thumb), "leftThumbProximal": (0, 4 + 30 * thumb, 0), "leftThumbDistal": (0, 46 * thumb, 0)}
        turn |= {f"left{f}{j}": (0, 0, -most * c) for f, c in zip(FOUR, curls) for j, most in GRIP.items()}
        world = {n: np.eye(4) for n in ("leftLowerArm", "leftHand")}
        for f, js in FINGERS.items():
            up = "leftHand"
            for j in js:
                n = f"left{f}{j}"
                m, p = np.eye(4), self.at[self.names.index(n)]
                m[:3, :3] = Rotation.from_euler("XYZ", turn[n], degrees=True).as_matrix()
                m[:3, 3] = p - m[:3, :3] @ p
                world[n] = world[up] @ m
                up = n
        move = np.stack([world[n] for n in self.names])
        return skinned(self.v, self.w, move), skinned(self.nail[0], self.nail[2], move), {n: (world[n] @ np.r_[p, 1])[:3] for n, p in zip(self.names, self.at)}


def reference(path):
    z = np.load(path)
    names = [str(n) for n in z["names"]]
    keep = [k for k, n in enumerate(names) if not n.endswith("Tip")]
    at = np.einsum("kij,kj->ki", z["rest"], np.c_[z["joints"], np.ones(len(names))])[:, :3]
    part = lambda k: (skinned(z[f"{k}/v"].astype(float), z[f"{k}/w"].astype(float), z["rest"]), z[f"{k}/f"], z[f"{k}/w"][:, keep].astype(float))
    return Hand([names[k] for k in keep], at[keep], part("skin"), part("nail"))


def model(glb, names, side):
    """One hand of the VRM. If side is right, it is returned mirrored."""
    nodes, human = glb.g["nodes"], glb.g["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"]
    world = globals_of(nodes)
    flip = np.array([1 if side == "left" else -1, 1, 1])
    place = {human[n.replace("left", side)]["node"]: k for k, n in enumerate(names)}
    above = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    found = {"skin": [], "nail": []}
    for node in nodes:
        if "mesh" not in node or "skin" not in node:
            continue
        skin = glb.g["skins"][node["skin"]]
        bind = glb.read(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
        move = np.stack([world[j] for j in skin["joints"]]) @ bind
        # the twist helper bones of the forearm count as the forearm
        column = np.array([place.get(j, place.get(above.get(j), -1) if above.get(j) == human[f"{side}LowerArm"]["node"] else -1) for j in skin["joints"]])
        for p in glb.g["meshes"][node["mesh"]]["primitives"]:
            a = p["attributes"]
            joint, share = glb.read(a["JOINTS_0"]), glb.read(a["WEIGHTS_0"]).astype(float)
            w = np.zeros((len(joint), len(names) + 1))
            np.add.at(w, (np.arange(len(w))[:, None], column[joint]), share)
            if w[:, names.index("leftIndexDistal")].max() < 0.5:
                continue
            v = glb.read(a["POSITION"]).astype(float)
            v = np.einsum("ij,ijkl,il->ik", share, move[joint], np.c_[v, np.ones(len(v))])[:, :3] * flip
            f = glb.read(p["indices"]).reshape(-1, 3).astype(int)
            f = f[(w[f, -1] < 0.5).all(1)]
            if side == "right":
                f = f[:, ::-1]
            v, f, first = weld(v, f)
            used, back = np.unique(f, return_inverse=True)
            w = w[first[used], :-1]
            found["nail" if node["name"] == "Nails" else "skin"].append((v[used], back.reshape(-1, 3), w / w.sum(1, keepdims=True)))
    if not found["skin"] or not found["nail"]:
        sys.exit("✗ there is no surface for the hand or the nails. Put the nails in a separate node, Nails")
    at = np.stack([world[human[n.replace("left", side)]["node"]][:3, 3] for n in names]) * flip
    return Hand(names, at, found["skin"][0], found["nail"][0])


def cut(v, f, at, way):
    """The points on the line where a plane cuts the surface."""
    s = (v - at) @ way
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    e = e[(s[e[:, 0]] < 0) & (s[e[:, 1]] >= 0)]
    t = (s[e[:, 0]] / (s[e[:, 0]] - s[e[:, 1]]))[:, None]
    return v[e[:, 0]] * (1 - t) + v[e[:, 1]] * t


def slices(hand, name):
    """Cross sections of a finger, cut every 1mm. 3 columns: position, width and thickness (mm), and middle. The finger base and the rounded fingertip are left out."""
    a, d = hand.axis(name)
    f = hand.f[(hand.share(name)[hand.f] > 0.5).all(1)]
    s = (hand.v[np.unique(f)] - a) @ d
    end = s.max()
    side = np.cross(d, [0, 1, 0]) if name != "Thumb" else np.cross(d, [0.3, 0, -1])
    side /= np.linalg.norm(side)
    up = np.cross(side, d)
    rows = []
    for t in np.arange(0.30 * end, end - 0.007, 0.001):
        p = cut(hand.v, f, a + d * t, d) - a - d * t
        if len(p) < 6:
            continue
        x, y = p @ side, p @ up
        rows.append((t, np.ptp(x) * 1000, np.ptp(y) * 1000, *((x.max() + x.min()) / 2 * side + (y.max() + y.min()) / 2 * up)))
    return np.array(rows), end


def smooth_gap(s, q, degree=3):
    """The deviation from a smooth curve."""
    return np.abs(q - np.polyval(np.polyfit(s - s.mean(), q, degree), s - s.mean())).max()


def fingers(mine, theirs, out):
    """The thickness, bend and bone alignment of each finger. Returns the worst finger together with its name."""
    worst = {}

    def note(name, value, where):
        if name not in worst or value > worst[name][0]:
            worst[name] = float(value), where

    for name in FINGERS:
        (p, end), (q, far) = slices(mine, name), slices(theirs, name)
        j = NAMES[name]
        s = p[:, 0]
        for k, what in ((1, "width"), (2, "thickness")):
            note("finger unevenness (deviation from a smooth curve mm)", smooth_gap(s, p[:, k]), f"{j} {what}")
            note("finger bulge (thickness regained toward the tip mm)", (p[:, k] - np.minimum.accumulate(p[:, k])).max(), f"{j} {what}")
            want = np.interp(s / end, q[:, 0] / far, q[:, k])
            note("finger thickness difference (relative to the reference)", np.abs(p[:, k] / want - 1).max(), f"{j} {what}")
        # The center line: whether it is straight, and whether it has the same direction as the reference
        middle = p[:, 3:] * 1000
        note("finger kink (center line deviation from straight mm)", max(smooth_gap(s, middle[:, k], 1) for k in range(3)), j)
        lean = lambda r: np.array([np.polyfit(r[:, 0], r[:, k], 1)[0] for k in (3, 4, 5)])
        note("finger direction difference (deg)", np.degrees(np.linalg.norm(lean(p) + mine.axis(name)[1] - lean(q) - theirs.axis(name)[1])), j)
        note("finger length difference (relative to the reference)", abs(end / far - 1), j)
        a, d = mine.axis(name)
        for n in FINGERS[name][1:]:
            at = mine.at[mine.names.index(f"left{name}{n}")]
            t = (at - a) @ d
            if t < s[0]:
                continue
            row = np.array([np.interp(t, s, p[:, k]) for k in range(6)])
            off = np.linalg.norm(at - a - d * t - row[3:]) * 1000 / (min(row[1], row[2]) / 2)
            note("bone offset from the finger center (ratio to the radius)", off, f"{j} {n}")
    for k, v in worst.items():
        out[k] = v


def gaps(mine, out):
    """The gaps between the fingers, and the number of connected surfaces."""
    s = {f: (mine.v - mine.axis(f)[0]) @ mine.axis(f)[1] / ((mine.v[mine.share(f) > 0.5] - mine.axis(f)[0]) @ mine.axis(f)[1]).max() for f in FOUR}
    tips = {f: np.flatnonzero((mine.share(f) > 0.5) & (s[f] > 0.35)) for f in FOUR}
    near = {f"{NAMES[a]} and {NAMES[b]}": cKDTree(mine.v[tips[a]]).query(mine.v[tips[b]])[0].min() * 1000 for a, b in zip(FOUR, FOUR[1:])}
    k = min(near, key=near.get)
    out["finger gap (narrowest mm)"] = near[k], k
    kept = np.zeros(len(mine.v), int)
    for i, f in enumerate(FOUR):
        kept[tips[f]] = i + 1
    f = mine.f[(kept[mine.f] > 0).all(1)]
    e = np.r_[f[:, :2], f[:, 1:]]
    group = connected_components(coo_matrix((np.ones(len(e)), e.T), (len(kept),) * 2), directed=False)[1]
    pairs = {(group[i], kept[i]) for i in np.unique(f)}
    out["joined fingers and fragments (difference from 4 pieces)"] = float(abs(len({g for g, _ in pairs}) - 4) + len(pairs) - len({g for g, _ in pairs}))
    # Surface creases: if the surface between finger bases is chipped like teeth, neighboring faces fold sharply
    c = np.cross(mine.v[mine.f[:, 1]] - mine.v[mine.f[:, 0]], mine.v[mine.f[:, 2]] - mine.v[mine.f[:, 0]])
    size = np.linalg.norm(c, axis=1)
    c /= np.maximum(size[:, None], 1e-15)
    e = np.sort(np.concatenate([mine.f[:, [0, 1]], mine.f[:, [1, 2]], mine.f[:, [2, 0]]]), 1)
    face = np.tile(np.arange(len(mine.f)), 3)
    order = np.lexsort(e.T[::-1])
    e, face = e[order], face[order]
    # collapsed, invisible faces of less than 0.02mm² are not counted
    pair = np.flatnonzero((e[1:] == e[:-1]).all(1) & (size[face[1:]] > 4e-8) & (size[face[:-1]] > 4e-8))
    angle = np.degrees(np.arccos(np.clip((c[face[pair]] * c[face[pair + 1]]).sum(1), -1, 1)))
    k = np.argmax(angle)
    out["surface crease (sharpest deg)"] = angle[k], [round(float(x), 3) for x in mine.v[e[pair[k], 0]]]


def girth(hand, x):
    """The width and thickness of the hand (m), cut at the position x from the wrist. Without the thumb."""
    f = hand.f[(hand.share("Thumb")[hand.f] < 0.3).all(1)]
    p = cut(hand.v, f, hand.at[1] + np.array([x, 0, 0]), np.array([1.0, 0, 0]))
    return np.ptp(p[:, 2]), np.ptp(p[:, 1])


def bent(mine, theirs, out):
    """Flipped faces and squashed joints when the fingers are bent. Lists them next to the values of the reference bent in the same way."""
    normal = lambda v, f: np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]) / 2

    def measure(hand, pose):
        v, _, at = hand.posed(*pose)
        now = normal(v, hand.f)
        # Faces that point opposite to the normal turned by the weights of the face
        step = 1e-3
        tip, *_ = Hand(hand.names, hand.at, (hand.v + step * normals(hand.v, hand.f), hand.f, hand.w), hand.nail).posed(*pose)
        outward = (tip - v)[hand.f].sum(1)
        over = np.linalg.norm(now[(now * outward).sum(1) < 0], axis=1).sum() * 1e6
        thin = 9.0, ""
        for f, js in FINGERS.items():
            for a, b in zip(js, js[1:]):
                n, up = f"left{f}{b}", f"left{f}{a}"
                p, q = hand.at[hand.names.index(n)], hand.at[hand.names.index(up)]
                d = (p - q) / np.linalg.norm(p - q)
                s = (hand.v - p) @ d
                ring = (np.abs(s) < 0.004) & (hand.share(f) > 0.5)
                if ring.sum() < 6:
                    continue
                # The size of the ring around a joint. When it bends, the volume inside the ring gets smaller
                keep = np.linalg.norm(v[ring] - v[ring].mean(0), axis=1).mean() / np.linalg.norm(hand.v[ring] - hand.v[ring].mean(0), axis=1).mean()
                if keep < thin[0]:
                    thin = float(keep), f"{NAMES[f]} {b}"
        return over, thin

    for name, pose in POSES.items():
        over, thin = measure(mine, pose)
        base, slim = measure(theirs, pose)
        out[f"{name} / flipped area (mm²)"] = over, f"reference {base:.1f}"
        out[f"{name} / joint thickness kept (thinnest point)"] = thin[0], f"{thin[1]} (reference {slim[0]:.2f})"


def main(source, path, config, result, image):
    art = json.loads(Path(config).read_text())
    glb = Glb(source)
    theirs = reference(path)
    mine, other = (model(glb, theirs.names, s) for s in ("left", "right"))
    head = globals_of(glb.g["nodes"])[glb.g["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"]["head"]["node"]][1, 3]
    shift = theirs.at[1] - mine.at[1]
    long = lambda h: (h.v[h.share("Middle") > 0.5][:, 0] - h.at[1][0]).max()
    knuckle = lambda h: h.at[h.names.index("leftMiddleProximal")][0] - h.at[1][0]
    out = {"hand length ÷ head bone height": long(mine) / head}
    wide = lambda h: girth(h, knuckle(h) * 0.88)
    out["hand width ÷ length (relative to the reference)"] = (wide(mine)[0] / long(mine)) / (wide(theirs)[0] / long(theirs))
    out["hand thickness ÷ length (relative to the reference)"] = (wide(mine)[1] / long(mine)) / (wide(theirs)[1] / long(theirs))
    # Narrowing at the wrist: the smallest width within 3cm around the wrist ÷ the hand width
    neck = lambda h: min(girth(h, x)[0] for x in np.arange(-0.020, 0.011, 0.002)) / wide(h)[0]
    out["wrist width ÷ hand width (relative to the reference)"] = neck(mine) / neck(theirs)
    ring = np.array([girth(mine, x) for x in np.arange(-0.045, 0.016, 0.001)]) * 1000
    out["sudden wrist thickness change (mm per mm)"] = np.abs(np.diff(ring, axis=0)).max()
    # Surface error: from the wrist out, in both directions
    a, b = Surface(mine.v + shift, mine.f), Surface(theirs.v, theirs.f)
    past = lambda s: np.flatnonzero(s.v[:, 0] > theirs.at[1][0])
    q, r = a.v[past(a)[pick(past(a), 5000)]], b.v[past(b)[pick(past(b), 5000)]]
    d = np.concatenate([np.abs(b.signed(q)[0]), np.abs(a.signed(r)[0])]) * 1000
    out |= {"distance from the reference surface (mean mm)": d.mean(), "distance from the reference surface (95% mm)": np.percentile(d, 95)}
    fingers(mine, theirs, out)
    gaps(mine, out)
    s, i = b.signed(a.v)
    inner = np.flatnonzero(a.v[:, 0] > theirs.at[1][0] - 0.03)
    inner = inner[pick(inner, 4000)]
    extra = a.dent(a.v[inner], a.n[inner]) - np.maximum(0, b.dent(b.p[i[inner]], b.m[i[inner]]))
    k = inner[np.argmax(extra)]
    out["dent (99.5% mm)"] = np.percentile(extra, 99.5), [round(float(x), 3) for x in a.v[k] - shift]
    # Nails: for each finger, the direction of the front (around the axis of the finger) and the lift from the skin
    def way(h, f):
        c, d = facing(h, f), h.axis(f)[1]
        c -= (c @ d) * d
        return c / np.linalg.norm(c)

    lean = {}
    for f in FINGERS:
        dot = way(mine, f) @ way(theirs, f)
        lean[NAMES[f]] = np.degrees(np.arccos(np.clip(dot, -1, 1)))
    k = max(lean, key=lean.get)
    out["nail direction difference (deg)"] = lean[k], k
    out["nail distance from the skin (max mm)"] = np.abs(Surface(mine.v, mine.f).signed(mine.nail[0])[0]).max() * 1000
    rim, middle = tint(glb)
    out["nail edge to skin color difference (ΔE)"], out["nail middle to skin color difference (ΔE)"] = rim, middle
    line = {}
    for view in AROUND:
        two = [solid(shade(v, f, view, (-0.09, 0.09, 0.09, -0.09), 2000, pivot=theirs.at[1] + MIDDLE)[1]) for v, f in (hand_only(mine, shift), hand_only(theirs, 0))]
        line[f"yaw {view[0]}°, pitch {view[1]:.0f}°"] = outline(*two, 0.5)[1]
    k = max(line, key=line.get)
    out["outline error (95% mm in the worst view)"] = line[k], k
    bent(mine, theirs, out)
    out["left-right hand difference (max mm)"] = np.abs(Surface(other.v, other.f).signed(mine.v)[0]).max() * 1000

    print(f"wrist to middle fingertip {long(mine) * 1000:.1f}mm (reference {long(theirs) * 1000:.1f}mm), hand width {wide(mine)[0] * 1000:.1f}mm (reference {wide(theirs)[0] * 1000:.1f}mm), faces {len(mine.f)}")
    bad = judge(out, limits("hand", art))
    plain = lambda v: [float(v[0]), v[1]] if isinstance(v, tuple) else float(v)
    Path(result).write_text(json.dumps({k: plain(v) for k, v in out.items()}, ensure_ascii=False, indent=2) + "\n")

    def both(pose=None):
        rows = []
        for h, move in ((mine, shift), (theirs, 0)):
            v, n, _ = h.posed(*pose) if pose else (h.v, h.nail[0], None)
            rows.append([(v + move, h.f, SKIN), (n + move, h.nail[1], NAIL)])
        return rows

    center = theirs.at[1] + MIDDLE
    columns = [(title, view, center, both()) for title, view in TURNS.items()]
    columns += [(f"{word} {view[0]},{view[1]}", view, center - (0.015, 0.01, 0), both(POSES[name])) for name, word, views in (("fist", "fist", ((0, 0), (0, 89.9), (60, -40), (60, 30))), ("pinch", "pinch", ((0, 0), (50, 30))), ("count", "count", ((20, 60), (40, -40)))) for view in views]
    picture(columns, image, 5)
    return bad


def tint(glb):
    """The color difference between the nails (edge, middle) and the skin directly below. Compares the colors of lit places (material color × texture)."""

    def colors(uv, material):
        look = material["pbrMetallicRoughness"]
        flat = np.array(look.get("baseColorFactor", [1, 1, 1, 1])[:3])
        im = np.full((1, 1, 3), 255.0)
        if "baseColorTexture" in look:
            im = glb.image(look["baseColorTexture"]["index"])[..., :3].astype(float)
        h, w = im.shape[:2]
        q = im[np.clip((uv[:, 1] * h).astype(int), 0, h - 1), np.clip((uv[:, 0] * w).astype(int), 0, w - 1)]
        q = np.where(flat[::-1] <= 0.0031308, flat[::-1] * 12.92, 1.055 * flat[::-1] ** (1 / 2.4) - 0.055) * q
        return lab(q[None])[0]

    parts = list(glb.parts())
    skin = [p for p in parts if p[0] != "Nails"]  # the point nearest to a nail is the skin of the finger
    v, c = np.concatenate([p[2] for p in skin]), np.concatenate([colors(p[4], p[7]) for p in skin])
    edge, inner = [], []
    for _, _, p, f, uv, _, _, material in (p for p in parts if p[0] == "Nails"):
        e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
        pair, count = np.unique(e, axis=0, return_counts=True)
        far = cKDTree(p[np.unique(pair[count == 1])]).query(p)[0]
        gap = np.linalg.norm(colors(uv, material) - c[cKDTree(v).query(p)[1]], axis=1)
        edge.append(gap[far < 1e-6])
        inner.append(gap[far > 0.0015])
    return float(np.median(np.concatenate(edge))), float(np.median(np.concatenate(inner)))


def hand_only(hand, shift):
    """The surface from the wrist out."""
    return hand.v + shift, hand.f[(hand.v[hand.f, 0] > hand.at[1][0]).all(1)]


def facing(hand, finger):
    """The direction of the front of a nail plate. It is the direction in which the plate is thinnest, on the side away from the center of the finger."""
    v, _, w = hand.nail
    v = v[w[:, hand.finger(finger)].sum(1) > 0.5]
    a, d = hand.axis(finger)
    out = v.mean(0) - a
    out -= (out @ d) * d + slices(hand, finger)[0][-1, 3:]
    n = np.linalg.svd(v - v.mean(0))[2][2]
    return n if n @ out > 0 else -n


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:6]))
