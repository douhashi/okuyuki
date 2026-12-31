# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Measures whether the lines and shading drawn on the cloth look torn when the elbow bends. Reports the stretch of the texture on the surface and the bends of the drawn lines as numbers.

Usage: ningyo run tools/sculpt/bend_check.py <model.vrm> <settings JSON> <result.json>
From the T-pose, it bends the left and right elbows by the angles in BENDS. It measures only the faces that are moved by both the upper arm and the forearm.
For line bends, it imagines lines drawn on the surface around the arm, as if slicing it. It bends the arm and measures how much the change of direction between neighboring segments has increased from before the bend.
A smooth stretch does not increase it. If a triangle stretches differently from the ones next to it, the line becomes jagged and the value increases.
If a value is outside the limits (bend in limits.json), it exits with 1.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from pierce import globals_of
from quality import Glb, judge, limits

BENDS = (90, 130)
STEP = 0.004  # spacing of the slices (m)


def sleeves(glb, side):
    """For each material: (vertices in the T-pose, faces, ratio moved by the forearm). Only the faces that are moved by both the upper arm and the forearm."""
    nodes, human = glb.g["nodes"], glb.g["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"]
    world = globals_of(nodes)
    under = lambda i: {i}.union(*[under(c) for c in nodes[i].get("children", [])])
    fore = under(human[f"{side}LowerArm"]["node"])
    upper = under(human[f"{side}UpperArm"]["node"]) - fore
    skins = {n["name"]: glb.g["skins"][n["skin"]] for n in nodes if "mesh" in n and "skin" in n}
    for node, name, v, f, _, (joint, weight), *_ in glb.parts():
        skin = skins[node]
        bind = glb.read(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
        move = np.stack([world[j] for j in skin["joints"]]) @ bind
        at = np.einsum("ij,ijkl,il->ik", weight.astype(float), move[joint.astype(int)], np.c_[v, np.ones(len(v))])[:, :3]
        share = lambda bones: (weight * np.isin(np.array(skin["joints"])[joint.astype(int)], list(bones))).sum(1).astype(float)
        a, b = share(upper), share(fore)
        # Join the vertices that were split for the texture back into one by position
        _, first, back = np.unique(np.round(v * 1e5).astype(int), axis=0, return_index=True, return_inverse=True)
        f = back.reshape(-1)[f]
        a, b, at = a[first], b[first], at[first]
        both = (np.minimum(a, b) > 0.03)[f].all(1)
        if both.sum() > 50:
            yield name, at, f[both], b


def turning(v, f, level):
    """For neighboring segments of the slice lines: (change of direction (degrees), length). The lines pass where level is a multiple of STEP."""
    out = []
    edges = np.sort(np.stack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], 1), 2)  # (faces, 3 edges, 2)
    for at in np.arange(np.ceil(level[f].min() / STEP), level[f].max() / STEP) * STEP + 1e-7:
        a, b = level[edges[..., 0]], level[edges[..., 1]]
        cut = (a < at) != (b < at)
        rows = np.flatnonzero(cut.sum(1) == 2)
        if len(rows) < 8:
            continue
        pick = np.argsort(~cut[rows], 1, kind="stable")[:, :2]
        e = edges[rows[:, None], pick]
        t = ((at - level[e[..., 0]]) / (level[e[..., 1]] - level[e[..., 0]]))[..., None]
        p = v[e[..., 0]] * (1 - t) + v[e[..., 1]] * t  # (segments, both ends, 3)
        key = (e[..., 0] * len(v) + e[..., 1]).ravel()
        order = np.argsort(key, kind="stable")
        same = np.flatnonzero(key[order][1:] == key[order][:-1])
        i, j = order[same], order[same + 1]
        d = lambda k: p[k // 2, 1 - k % 2] - p[k // 2, k % 2]  # direction going out from the shared point
        one, two = d(i), d(j)
        long = np.minimum(np.linalg.norm(one, axis=1), np.linalg.norm(two, axis=1))
        out.append((one, two, long))
    one, two, long = (np.concatenate(q) for q in zip(*out))
    cos = -(one * two).sum(1) / np.maximum(np.linalg.norm(one, axis=1) * np.linalg.norm(two, axis=1), 1e-15)
    return np.degrees(np.arccos(np.clip(cos, -1, 1))), long


def stretched(v, now, f):
    """For each face, the ratio in the direction that stretches most, and the original area."""

    def flat(p):
        a, b = p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]
        x = np.linalg.norm(a, axis=1)
        y = (a * b).sum(1) / np.maximum(x, 1e-12)
        return x, y, np.sqrt(np.maximum((b * b).sum(1) - y * y, 1e-16))

    (x, y, z), (x_, y_, z_) = flat(v), flat(now)
    x = np.maximum(x, 1e-9)
    m = np.stack([np.stack([x_ / x, (y_ - y * x_ / x) / z], -1), np.stack([0 * x, z_ / z], -1)], 1)
    return np.linalg.svd(m, compute_uv=False)[:, 0], x * z / 2


def percentile(value, weight, q):
    order = np.argsort(value)
    return float(value[order][np.searchsorted(np.cumsum(weight[order]) / weight.sum(), q)])


def main(source, config, result):
    glb, out = Glb(source), {}
    nodes, human = glb.g["nodes"], glb.g["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"]
    world = globals_of(nodes)
    worst = {}
    for side, turn in (("left", -1), ("right", 1)):
        shoulder, elbow = (world[human[side + b]["node"]][:3, 3] for b in ("UpperArm", "LowerArm"))
        along = (elbow - shoulder) / np.linalg.norm(elbow - shoulder)
        for name, v, f, share in sleeves(glb, side):
            level = (v - shoulder) @ along
            rest, long = turning(v, f, level)
            before = percentile(rest, long, 0.95)
            for bend in BENDS:
                r = Rotation.from_euler("y", turn * bend, degrees=True).as_matrix()
                now = v * (1 - share[:, None]) + ((v - elbow) @ r.T + elbow) * share[:, None]
                angle, _ = turning(now, f, level)
                grow, area = stretched(v, now, f)
                for what, value in (("texture stretch (95% ratio)", percentile(grow, area, 0.95)), ("line bend increase (95% deg)", percentile(angle, long, 0.95) - before)):
                    key = f"elbow {bend} deg / {name} / {what}"
                    worst[key] = max(worst.get(key, (-9, "")), (value, side))
    out.update(worst)
    Path(result).write_text(json.dumps({k: v[0] for k, v in out.items()}, ensure_ascii=False, indent=2))
    return judge(out, limits("bend", json.loads(Path(config).read_text())))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
