# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "triangle==20250106", "numba==0.62.1"]
# ///
"""Solves the body shape parameters of GNM Body by Google to fit the turnaround, and makes the body reference of the model (a human body without clothes and hair).

Usage: ningyo run tools/sculpt/fit.py <settings JSON> <Python file of the bones (build() returns the bones)> <output.npz>
What it fits: the bone positions, the neck width, and the outlines of the body parts listed in body.fit of the settings. Where there is only skin or thin cloth, it fits the outline exactly. Where clothes hide the body, it stays inside by the thickness of the clothes.
The body shape components (principal components) are weighted, so that they do not go too far from the variation of human bodies.
It does not make the face. A human face and an anime face have different shapes, so face_fit.py makes the head reference from the head cut out of Vita.
If the error after fitting is outside the limits, it exits with 1.
"""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from drawing import Drawing
from gnm_reference import fetch, skinned as taught, vrm_name
from outline import aims, outside
from quality import verdict
from vrm import FINGERS, SIDES, arc

# Limits after fitting
LIMITS = {"bone offset (mean mm)": 5.0, "outline error (mean mm)": 3.0, "body shape component (multiple of human variation)": 3.0}
TURNS = 30  # upper limit of the repetitions
SETTLE = 11  # how many times the ends compared with the outline are chosen again. If they are chosen again every time, they go back and forth between a few ends and do not converge
STILL = 0.01  # when the body shape components move less than this, they count as converged
CHILD = {"hips": "spine", "spine": "chest", "chest": "upperChest", "upperChest": "neck", "neck": "head"}
for _s in SIDES:
    CHILD |= {_s + a: _s + b for a, b in [("Shoulder", "UpperArm"), ("UpperArm", "LowerArm"), ("LowerArm", "Hand"), ("Hand", "MiddleProximal"), ("UpperLeg", "LowerLeg"), ("LowerLeg", "Foot"), ("Foot", "Toes")]}
    for _f, _js in FINGERS.items():
        CHILD |= {_s + _f + a: _s + _f + b for a, b in zip(_js, [*_js[1:], "Tip"])}


def table(gaps, parts):
    """For each body part, print the mean and largest error and where the largest one is. gaps is [(point to fit, error in mm)], and parts has what to print for a part without points."""
    for part in parts:
        mine = [(g, a) for a, g in gaps if a.part == part]
        if not mine:
            print(f"    {part}: {parts[part]}")
            continue
        most, a = max(mine, key=lambda q: q[0])
        where = ("left-right", "up-down", "front-back")[a.axis]
        place = f"height {a.at:.2f}m" if a.by == 1 else f"{a.at:+.2f}m from the middle"
        print(f"    {part}: mean {np.mean([g for g, _ in mine]):.1f}mm, max {most:.1f}mm ({place}, {where})")


def main(config, bones, out):
    sys.path.insert(0, str(Path(bones).resolve().parent))
    spec = importlib.util.spec_from_file_location("bones", bones)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sk, tips = module.build()
    body = fetch("gnm_body.npz")
    names = [vrm_name(str(j)) for j in body["joint_names"]]
    index = {n: i for i, n in enumerate(names)}
    want = {n: np.array(sk.at[n]) for n in names if n in sk.at} | {k.replace("Distal", "Tip"): v for k, v in tips.items()}
    parent = body["joint_parent_indices"]
    kinds = [str(n) for n in body["identity_names"]]
    use = np.array([i for i, n in enumerate(kinds) if n.startswith(("skel", "body", "hand"))])
    skin, tri = taught(body)
    v0, j0 = body["template_vertex_positions"][skin].astype(float), body["template_joint_positions"].astype(float)
    bv, bj = body["vertex_identity_basis"][use][:, skin].astype(np.float32), body["joint_identity_basis"][use].astype(float)
    w = body["skinning_weights"][:, skin].T.astype(np.float32)
    sides = np.unique(np.sort(tri[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    drawing = Drawing(config)
    art = json.loads(Path(config).read_text())["body"]
    goals = list(aims(drawing, want, art["fit"]))

    size = (want["neck"][1] - want["leftFoot"][1]) / (j0[index["neck"], 1] - j0[index["leftFoot"], 1])
    x = np.zeros(len(use))
    shift = np.zeros(3)
    bone = lambda n: int(np.flatnonzero(np.array(names) == n)[0])
    legs = {s: w[:, [bone(s + b) for b in ("UpperLeg", "LowerLeg")]].sum(1) > 0.6 for s in SIDES}
    arms = {s: w[:, [bone(s + b) for b in ("UpperArm", "LowerArm")]].sum(1) > 0.6 for s in SIDES}
    torso = w[:, [bone(b) for b in ("hips", "spine", "chest", "upperChest")]].sum(1) > 0.6
    picks = {"torso": torso, "neck": w[:, bone("neck")] > 0.6} | {f"{k} {s}": m for s in SIDES for k, m in (("legs", legs[s]), ("arms", arms[s]), ("shoulders", torso | arms[s]))}
    nets = {k: sides[m[sides].all(1)] for k, m in picks.items()}  # the edges of the surface for each set

    def turns(j):
        """For each bone, the rotation that matches only its direction."""
        r = np.tile(np.eye(3), (len(names), 1, 1))
        for i, n in enumerate(names):
            c = CHILD.get(n)
            if c in index and n in want and c in want:
                r[i] = arc(j[index[c]] - j[i], want[c] - want[n])
            elif parent[i] >= 0:
                r[i] = r[parent[i]]
        return r

    def chain(j, r):
        """The bone positions after the rotation r is applied. j is (..., bones, 3), and the result is linear in j."""
        at = np.zeros_like(j)
        for i in range(len(names)):
            p = parent[i]
            at[..., i, :] = j[..., i, :] if p < 0 else at[..., p, :] + (j[..., i, :] - j[..., p, :]) @ r[p].T
        return at

    def skinned(j, v, r, at, pick):
        """The positions of the vertices pick after they move with the bones. v is (..., vertices, 3) for pick only, and the result is linear in j, v and at."""
        mine = w[pick].astype(float)
        spin = np.einsum("ni,idk->ndk", mine, r)
        return np.einsum("ndk,...nk->...nd", spin, v) + mine @ (at - np.einsum("idk,...ik->...id", r, j))

    def edge(now, a):
        """The end point of the cross section cut by the plane at the height of the point to fit a (for the arms and shoulders, at the distance from the middle). (the vertices at both ends of the edge, the ratio toward the second one). None if the cross section is too small.

        If the end were chosen from vertices near the plane, it would jump when the body shape moves only slightly. So it is measured where the edges of the surface cross the plane.
        """
        net = nets[a.pick]
        off = now[net, a.by] - a.at
        cut = np.flatnonzero((off[:, 0] < 0) != (off[:, 1] < 0))
        if len(cut) < 4:
            return None
        net, off = net[cut], off[cut]
        t = off[:, 0] / (off[:, 0] - off[:, 1])
        far = np.argmax(a.sign * (now[net[:, 0], a.axis] * (1 - t) + now[net[:, 1], a.axis] * t))
        return *net[far], t[far]

    def place(now, e, axis):
        """The position of the end point e."""
        return now[e[0], axis] * (1 - e[2]) + now[e[1], axis] * e[2]

    def apart(now, ends):
        """Of the ends for each point to fit, the ones to fit. Leaves out places that are inside the clothes."""
        return [(e, a) for e, a in zip(ends, goals) if e is not None and (not a.inside or a.sign * (place(now, e, a.axis) - a.target) > 0)]

    for turn in range(TURNS):
        j = (j0 + np.tensordot(x, bj, 1)) * size
        v = (v0 + np.tensordot(x, bv, 1)) * size
        r = turns(j)
        at = chain(j, r)
        now = skinned(j, v, r, at, slice(None)) + shift
        at = at + shift
        if turn < SETTLE:
            ends = [edge(now, a) for a in goals]
        pins = apart(now, ends)

        # Linear least squares. Unknowns: the body shape components, the overall size and the position
        rows, rest = [], []
        slide = np.eye(3)[:, None]
        grown = chain(bj * size, r)
        lines = np.concatenate([grown, [(at - shift) / size], np.tile(slide, (1, len(names), 1))])
        for n, p in want.items():
            if n not in index or n.endswith("Eye"):
                continue
            i = index[n]
            weight = 8 if n == "head" or any(f in n for f in FINGERS) else 40
            rows.append(lines[:, i].T * weight)
            rest.append((p - at[i]) * weight)
        pick, where = np.unique(np.array([e[:2] for e, _ in pins], int), return_inverse=True)  # int, because an empty list becomes an array of floats
        moved = np.concatenate([skinned(bj * size, bv[:, pick] * size, r, grown, pick), [(now[pick] - shift) / size], np.tile(slide, (1, len(pick), 1))])
        for (p, q), (e, a) in zip(where.reshape(-1, 2), pins):
            rows.append((moved[:, p, a.axis] * (1 - e[2]) + moved[:, q, a.axis] * e[2])[None] * a.weight)
            rest.append([(a.target - place(now, e, a.axis)) * a.weight])
        a, b = np.concatenate(rows), np.concatenate(rest)
        # Weights: the values of the components are measured in human variation (1 is the standard deviation)
        prior = np.array([0.08 if kinds[u].startswith("skel") else 0.10 for u in use])
        a = np.concatenate([a, np.diag(np.r_[prior, 1e-3, 1e-3, 1e-3, 1e-3])])
        b = np.concatenate([b, np.r_[-prior * x, np.zeros(4)]])
        d = np.linalg.lstsq(a, b, rcond=None)[0]
        x, size, shift = x + d[: len(use)], size + d[len(use)], shift + d[len(use) + 1 :]
        step = np.abs(d[: len(use)]).max()
        if step < STILL:
            end = f"converged after {turn + 1} rounds (last movement of the body shape components {step:.4f})"
            break
    else:
        end = f"did not converge and stopped at the upper limit of {TURNS} rounds (the body shape components still moved by {step:.3f} in the last round. They count as converged below {STILL})"

    miss = {n: float(np.linalg.norm(at[index[n]] - p)) * 1000 for n, p in want.items() if n in index and not n.endswith("Eye") and n != "head"}
    large = {n: m for n, m in miss.items() if not any(f in n for f in FINGERS)}
    off = lambda found: [(a, abs(place(now, e, a.axis) - a.target) * 1000) for e, a in found]
    ends = [edge(now, a) for a in goals]  # measured at the ends of the finished shape, not at the fixed ends
    gaps = off(apart(now, ends))
    parts = dict.fromkeys((a.part for a in goals), "it is inside the clothes")
    for part in (*art["fit"], "neck"):  # the neck is always fitted, even if it is not in the settings
        parts.setdefault(part, "no outline could be read from the turnaround to compare")
    if gaps:
        gap = [g for _, g in gaps]
        worst, mean = f"max {max(gap):.1f}mm", np.mean(gap)
    else:
        worst, mean = "could not be measured", (np.nan, f"no points to compare: {', '.join(parts)}")
    print(f"{end}. Size {size:.4f}. Bone offset: max {max(large.values()):.1f}mm ({max(large, key=large.get)}). Outline error: {worst}")
    most = max(float(np.abs(x[[kinds[u].startswith(k) for u in use]]).max()) for k in ("body", "skel"))
    bad = verdict({"bone offset (mean mm)": np.mean(list(large.values())), "outline error (mean mm)": mean, "body shape component (multiple of human variation)": most}, LIMITS)
    print("  outline error of each body part")
    table(gaps, parts)
    wide = {a.part for e, a in zip(ends, goals) if e is not None and a.axis == 0}  # a part inside the clothes counts too, because its width was compared
    if unused := [part for part in ("torso", "legs") if part in art["fit"] and part not in wide]:
        print(f"  no left-right width to fit: {', '.join(unused)} (the width of the body there is a guess. For torso, write widths measured by hand in body.fit. For legs, correct the range)")
    if beyond := off([(e, a) for a in outside(drawing, want, art["fit"], art["parts"]) if (e := edge(now, a)) is not None]):
        print("  error where skin or thin cloth is visible but not in the ranges of body.fit (not included in the mean above or in the limits)")
        table(beyond, dict.fromkeys(a.part for a, _ in beyond))
    np.savez_compressed(out, vertices=now.astype(np.float32), triangles=tri.astype(np.int32), joints=at.astype(np.float32), joint_names=np.array(names), weights=np.round(w, 4), parameters=x.astype(np.float32), parameter_names=np.array([kinds[u] for u in use]), scale=np.float32(size))
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
