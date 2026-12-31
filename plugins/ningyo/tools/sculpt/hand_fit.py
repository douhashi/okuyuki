# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "triangle==20250106", "numba==0.62.1"]
# ///
"""Fits the shared hand reference (the left hand that hand.py cut out of Vita) to the direction and size of the character's arm, and makes the hand reference of the character.

Usage: ningyo run tools/sculpt/hand_fit.py <settings JSON> <Python file of the bones (build() returns the bones)> <shared hand reference.glb> <output.npz> <comparison image.png>
hand in the settings: length (from the wrist to the middle fingertip, m) and spread (for each finger, the angle by which it opens toward the thumb. It widens the gaps between neighboring fingers, which makes the surface easier to build. In the T-pose the fingers return to the original parallel position).
The finger thickness and the hand width change by the same ratio as the length. The surface of the shared reference is coarse, so it is divided finely into a curved surface and smoothed.
skeleton.py decides the finger bones with planted in this file. This tool also checks that those bones are in the same places as the bones of the reference.
"""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from places import common
from quality import Glb, judge, limits
from vrm import FINGERS, arc, t_pose, turn

FINE = 2  # how many times the faces are divided
SKIN, NAIL = (215, 222, 240), (170, 170, 235)  # colors of the image (blue, green, red)
MIDDLE = np.array([0.060, 0, 0.005])  # the middle of the image, as a position from the wrist (T-pose)


def taught(path):
    """The shared hand reference. {"names": bone names, "parent": parent numbers, "at": bone positions, part name: (vertices, faces, weights)}"""
    glb = Glb(common(path))
    joints = glb.g["skins"][0]["joints"]
    nodes = [glb.g["nodes"][j] for j in joints]
    out = {"names": [n["name"] for n in nodes], "parent": [-1] * len(nodes)}
    at = np.array([n["translation"] for n in nodes], float)
    for k, n in enumerate(nodes):  # a parent always comes first
        for c in n.get("children", []):
            out["parent"][joints.index(c)] = k
            at[joints.index(c)] += at[k]
    for node in glb.g["nodes"]:
        if "mesh" in node:
            p = glb.g["meshes"][node["mesh"]]["primitives"][0]
            a = p["attributes"]
            v, w = glb.read(a["POSITION"]).astype(float), np.zeros((glb.g["accessors"][a["POSITION"]]["count"], len(nodes)))
            np.add.at(w, (np.arange(len(v))[:, None], glb.read(a["JOINTS_0"])), glb.read(a["WEIGHTS_0"]))
            out[node["name"]] = v, glb.read(p["indices"]).reshape(-1, 3).astype(int), w / w.sum(1, keepdims=True)
    return out | {"at": at}


def planted(hand, shoulder, elbow, wrist, setting):
    """Return, for each bone, the matrix that moves the reference hand to the character's arm (left). {bone name: 4×4}

    Keeping the direction of the reference in the T-pose, it scales the hand down from the wrist, opens the fingers and lowers the hand to the direction of the arm in the design sheets. It is the reverse of t_pose, so in the T-pose the hand returns to the same as the reference.
    """
    names, at = hand["names"], dict(zip(hand["names"], hand["at"]))
    out = np.array([1.0, 0, 0])
    first = arc(np.subtract(elbow, shoulder), out)
    down = (arc(first @ np.subtract(wrist, elbow), out) @ first).T
    size = setting["length"] / (at["leftMiddleTip"] - at["leftHand"])[0]
    moves = {}
    for n in names:
        finger = next((f for f in FINGERS if f in n), None)
        # A finger opens around its base root, and is then scaled down from the wrist
        root = at[f"left{finger}Proximal"] if finger and "Metacarpal" not in n else at["leftHand"]
        r = turn((0, 1, 0), -setting["spread"].get(finger, 0) if finger and "Metacarpal" not in n else 0)
        m = np.eye(4)
        m[:3, :3] = size * down @ r
        m[:3, 3] = np.asarray(wrist) + size * down @ (root - at["leftHand"] - r @ root)
        moves[n] = m
    return moves


def joints(hand, moves):
    """The bone positions after the move {name: position}. A fingertip is <finger>Tip."""
    return {n: (moves[n] @ np.r_[p, 1])[:3] for n, p in zip(hand["names"], hand["at"])}


def level(hand):
    """The direction from the wrist to the base of the middle finger in the T-pose reference."""
    at = dict(zip(hand["names"], hand["at"]))
    d = at["leftMiddleProximal"] - at["leftHand"]
    return d / np.linalg.norm(d)


def skinned(v, w, moves):
    """Move the vertices v with the matrix of each bone, moves (number of bones, 4, 4)."""
    return np.einsum("ij,jkl,il->ik", w, moves, np.c_[v, np.ones(len(v))])[:, :3]


def subdivided(v, f, w):
    """Divide each face into 4 and move it toward a smooth curved surface (the method of Loop). The weights are divided in the same ratio."""
    n = len(v)
    x = np.c_[v, w]
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
    pair, which, count = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    which = which.reshape(3, -1).T
    far = np.zeros((len(pair), x.shape[1]))
    for k in range(3):
        np.add.at(far, which[:, k], x[f[:, (k + 2) % 3]])
    rim = count == 1
    middle = np.where(rim[:, None], x[pair].mean(1), x[pair].sum(1) * 3 / 8 + far / 8)
    # The original vertices: inside, move them toward the average of their neighbors. On the edge, use only the neighbors on the edge
    near, valence = np.zeros_like(x), np.zeros(n)
    for a, b in (pair.T, pair.T[::-1]):
        np.add.at(near, a, x[b])
        np.add.at(valence, a, 1)
    beta = (5 / 8 - (3 / 8 + np.cos(2 * np.pi / valence) / 4) ** 2) / valence
    old = x * (1 - valence * beta)[:, None] + near * beta[:, None]
    edge = np.zeros_like(x)
    for a, b in (pair[rim].T, pair[rim].T[::-1]):
        np.add.at(edge, a, x[b])
    on = np.unique(pair[rim])
    old[on] = x[on] * 3 / 4 + edge[on] / 8
    a, b, c = (n + which).T
    x = np.concatenate([old, middle])
    return x[:, :3], np.concatenate([np.stack(t, 1) for t in ((f[:, 0], a, c), (f[:, 1], b, a), (f[:, 2], c, b), (a, b, c))]), x[:, 3:]


TURNS = {"back": (0, 89.9), "palm": (0, -89.9), "thumb": (0, 0), "little": (180, 0), "tips": (90, 15), "slant": (-35, 45), "slant palm": (35, -45)}


def picture(columns, path, wide=4, scale=5200):
    """Draw the hands large and side by side. columns: [(title, direction, center, [parts for each row [(vertices, faces, color)]])]. The rows of the same title are placed one above the other, and the columns wrap after wide columns."""
    import cv2
    from compare import shade

    drawn = []
    for title, view, center, rows in columns:
        column = []
        for k, parts in enumerate(rows):
            im, near = None, None
            for v, f, color in parts:
                frame, z = shade(v, f, view, (-0.082, 0.078, 0.082, -0.078), scale, color, None, center)
                if im is None:
                    im, near = np.full_like(frame, 255), np.full(z.shape, -np.inf)
                front = z > near
                im[front], near[front] = frame[front], z[front]
            im = im.astype(np.uint8).copy()
            cv2.putText(im, title if len(rows) == 1 else f"{title} ({('model', 'reference')[k]})", (12, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (90, 60, 40), 2, cv2.LINE_AA)
            column.append(im)
        drawn.append(np.vstack(column))
    drawn += [np.full_like(drawn[0], 255)] * (-len(drawn) % wide)
    cv2.imwrite(str(path), np.vstack([np.hstack(drawn[k : k + wide]) for k in range(0, len(drawn), wide)]))


def main(config, bones, source, out, image):
    art = json.loads(Path(config).read_text())
    sys.path.insert(0, str(Path(bones).resolve().parent))
    spec = importlib.util.spec_from_file_location("bones", bones)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sk, tips = module.build()
    hand = taught(source)
    moves = planted(hand, sk.at["leftUpperArm"], sk.at["leftLowerArm"], sk.at["leftHand"], art["hand"])
    at = joints(hand, moves)
    mine = {n: sk.at[n] for n in sk.at if n in at} | {k.replace("Distal", "Tip"): p for k, p in tips.items() if k.startswith("left")}
    rest = t_pose(sk, tips, level=level(hand))
    back = np.stack([rest[n if n in rest else n.replace("Tip", "Distal")] for n in hand["names"]])
    move = np.stack([moves[n] for n in hand["names"]])
    data = {"names": np.array(hand["names"]), "joints": np.stack([at[n] for n in hand["names"]]), "rest": back}
    drawn = {}
    for part, key in (("skin", "skin"), ("nail", "nail")):
        v, f, w = hand[part]
        if part == "skin":
            for _ in range(FINE):
                v, f, w = subdivided(v, f, w)
        v = skinned(v, w, move)
        data |= {f"{key}/v": v.astype(np.float32), f"{key}/f": f.astype(np.int32), f"{key}/w": w.astype(np.float32)}
        drawn[key] = skinned(v, w, back), f
    np.savez_compressed(out, **data)
    wrist = (back[1] @ np.r_[data["joints"][1], 1])[:3]
    long = drawn["skin"][0][:, 0].max() - wrist[0]
    values = {
        "hand reference / hand length ÷ head bone height": long / sk.at["head"][1],
        "hand reference / bone offset (max mm)": max(np.linalg.norm(mine[n] - at[n]) for n in at if n != "leftLowerArm") * 1000,
    }
    print(f"wrist to middle fingertip: {long * 1000:.1f}mm")
    bad = judge(values, limits("hand", art))
    parts = [(*drawn["skin"], SKIN), (*drawn["nail"], NAIL)]
    picture([(title, view, wrist + MIDDLE, [parts]) for title, view in TURNS.items()], image)
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:6]))
