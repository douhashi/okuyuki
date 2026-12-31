# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""For pairs of parts that must not touch (such as a lining and the leg inside it), counts the intersections between their faces and shows where they are.

Usage: ningyo run tools/sculpt/pierce.py <model.vrm> <settings JSON>
Write the pairs in body.apart of the settings, by material name (example: [["ShortsInner", "Leggings"], ["HoodieInner", "Shorts"]]).
It measures both in the build pose (the vertices as they are) and in the pose with the bones in the T-pose. If a material is not in the model or there is even one intersection, it exits with 1.
Coordinates are in m, as positions in each pose. Places where faces only touch and do not pass through each other are not counted.
"""

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
import places  # noqa: F401 it sets the location of the cache, so import it before numba
import numba
import numpy as np
from quality import Glb

CELL = 0.03  # size within which intersections are grouped as one place (m)
PLACES = 5  # how many places to print for each pair


def globals_of(nodes):
    """Compute, for each node, the matrix of the position where the bone is placed."""
    out = [None] * len(nodes)

    def walk(i, above):
        n = nodes[i]
        if "matrix" in n:
            own = np.array(n["matrix"], float).reshape(4, 4).T
        else:
            x, y, z, w = n.get("rotation", (0, 0, 0, 1))
            own = np.eye(4)
            own[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * n.get("scale", (1, 1, 1))
            own[:3, 3] = n.get("translation", (0, 0, 0))
        out[i] = above @ own
        for c in n.get("children", []):
            walk(c, out[i])

    for i in set(range(len(nodes))) - {c for n in nodes for c in n.get("children", [])}:
        walk(i, np.eye(4))
    return out


def surfaces(glb, names):
    """{pose: {material name: triangles (m, 3, 3)}}"""
    nodes = glb.g["nodes"]
    world = globals_of(nodes)
    skin = {n["name"]: glb.g["skins"][n["skin"]] for n in nodes if "mesh" in n and "skin" in n}
    out = {"build pose": {}, "T-pose": {}}
    for node, name, v, f, _, (joints, weights), *_ in glb.parts():
        if name not in names:
            continue
        v = v.astype(float)
        bind = glb.read(skin[node]["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
        move = np.stack([world[j] for j in skin[node]["joints"]]) @ bind
        posed = np.einsum("ij,ijkl,il->ik", weights.astype(float), move[joints], np.c_[v, np.ones(len(v))])[:, :3]
        for pose, at in zip(out, (v, posed)):
            out[pose].setdefault(name, []).append(at[f])
    return {pose: {name: np.concatenate(t) for name, t in parts.items()} for pose, parts in out.items()}


@numba.njit(cache=True)
def through(p, q, t, hit):
    """Whether the segment pq passes through the triangle t. If it does, put the point into hit."""
    e1, e2, d, s = t[1] - t[0], t[2] - t[0], q - p, p - t[0]
    h = np.cross(d, e2)
    a = (e1 * h).sum()
    if abs(a) < 1e-15:
        return False
    u = (s * h).sum() / a
    if u < 0 or u > 1:
        return False
    g = np.cross(s, e1)
    v = (d * g).sum() / a
    if v < 0 or u + v > 1:
        return False
    k = (e2 * g).sum() / a
    if k <= 1e-6 or k >= 1 - 1e-6:
        return False
    hit[:] = p + k * d
    return True


@numba.njit(cache=True)
def crossings(a, b, lo_a, hi_a, lo_b, hi_b, reach):
    """The points where pairs of faces intersect. b is in increasing order of its lower end. reach is the largest vertical length of the faces of b."""
    out = []
    hit = np.zeros(3)
    for i in range(len(a)):
        start = np.searchsorted(lo_b[:, 1], lo_a[i, 1] - reach)
        for j in range(start, len(b)):
            if lo_b[j, 1] > hi_a[i, 1]:
                break
            if hi_b[j, 1] < lo_a[i, 1] or lo_b[j, 0] > hi_a[i, 0] or hi_b[j, 0] < lo_a[i, 0] or lo_b[j, 2] > hi_a[i, 2] or hi_b[j, 2] < lo_a[i, 2]:
                continue
            for k in range(3):
                if through(a[i, k], a[i, (k + 1) % 3], b[j], hit) or through(b[j, k], b[j, (k + 1) % 3], a[i], hit):
                    out.append((hit[0], hit[1], hit[2]))
                    break
    return out


def meet(a, b):
    b = b[np.argsort(b[:, :, 1].min(1))]
    a, b = np.ascontiguousarray(a), np.ascontiguousarray(b)
    lo, hi = b.min(1), b.max(1)
    return np.array(crossings(a, b, a.min(1), a.max(1), lo, hi, (hi - lo)[:, 1].max())).reshape(-1, 3)


def places(p):
    """The intersection points, grouped with those nearby, as [(count, middle)]. Largest count first."""
    _, back = np.unique(np.floor(p / CELL).astype(int), axis=0, return_inverse=True)
    back = back.ravel()
    return sorted(((int((back == k).sum()), p[back == k].mean(0).round(3).tolist()) for k in range(back.max() + 1)), reverse=True)


def main(model, config):
    pairs = json.loads(Path(config).read_text())["body"].get("apart", [])
    if not pairs:
        print("✗ body.apart of the settings has no pairs that must not touch")
        return True
    bad = False
    for pose, parts in surfaces(Glb(model), {n for pair in pairs for n in pair}).items():
        for a, b in pairs:
            missing = [n for n in (a, b) if n not in parts]
            if missing:
                print(f"✗ {pose} / {a} + {b}: the model does not have these materials ({', '.join(missing)})")
                bad = True
                continue
            hits = meet(parts[a], parts[b])
            bad |= len(hits) > 0
            print(f"{'✗' if len(hits) else ' '} {pose} / {a} + {b} / intersections: {len(hits)} (limit 0)", *(f"{at}×{n}" for n, at in (places(hits)[:PLACES] if len(hits) else [])))
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
