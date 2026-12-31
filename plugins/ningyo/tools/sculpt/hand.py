# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Cuts the left hand (from the wrist out, plus part of the forearm for connecting it) out of the Vita VRM and makes the shared hand reference (GLB).

Usage: ningyo run tools/sculpt/hand.py <Vita VRM> <output.glb>
What is kept: the surfaces of the skin and nails, the bone positions and the skin weights. A marker bone for the length (<finger>Tip) is added at each fingertip. The textures, the sleeve and the other body parts are not included.
The bones and parts have the same names as in the VRM. You can open and bend it as it is in Blender and similar tools.
"""

import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from head import permitted, tidy, write
from pierce import globals_of
from quality import Glb
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from vrm import FINGERS

ARM = 0.09  # length of the forearm to keep (m)


def bones_of(glb):
    """{bone name: (parent, position)} and {node number: bone name}. Only the left side, from the elbow out."""
    human, world = glb.g["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"], globals_of(glb.g["nodes"])
    up = {"leftLowerArm": None, "leftHand": "leftLowerArm"}
    for f, js in FINGERS.items():
        up |= {f"left{f}{j}": f"left{f}{js[k - 1]}" if k else "leftHand" for k, j in enumerate(js)}
    return {n: (p, world[human[n]["node"]][:3, 3]) for n, p in up.items()}, {human[n]["node"]: n for n in up}


def cut(glb):
    """(parts, bones). Each part is (name, vertices, faces, {}, weights)."""
    bones, called = bones_of(glb)
    order = {n: k for k, n in enumerate(bones)}
    wrist = bones["leftHand"][1]
    for node in glb.g["nodes"]:
        for piece in glb.g["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
            if "Body_00_SKIN" not in glb.g["materials"][piece["material"]]["name"]:
                continue
            a = piece["attributes"]
            v, f = glb.read(a["POSITION"]).astype(float), glb.read(piece["indices"]).reshape(-1, 3).astype(int)
            joint, share = glb.read(a["JOINTS_0"]), glb.read(a["WEIGHTS_0"]).astype(float)
            w = np.zeros((len(v), len(bones)))
            for k, j in enumerate(glb.g["skins"][node["skin"]]["joints"]):
                # Only the faces beyond the elbow are kept, so what is attached to the upper arm is moved to the forearm
                w[:, order[called.get(j, "leftLowerArm")]] += ((joint == k) * share).sum(1)
            v, f, w = tidy(v, f[(v[f, 0] > wrist[0] - ARM).all(1)], {"w": w})
            w = w["w"]
            # The skin is one large connected surface, and the nails are separate plates, one for each finger
            edge = np.r_[f[:, :2], f[:, 1:]]
            group = connected_components(coo_matrix((np.ones(len(edge)), edge.T), (len(v),) * 2), directed=False)[1]
            skin = group == np.bincount(group[f[:, 0]]).argmax()
            parts = [(name, *tidy(v, f[skin[f[:, 0]] == flag], {"w": w})) for name, flag in (("skin", True), ("nail", False))]
            v, w = parts[0][1], parts[0][3]["w"]
            for finger, js in FINGERS.items():
                last = f"left{finger}{js[-1]}"
                at, way = bones[last][1], bones[last][1] - bones[f"left{finger}{js[-2]}"][1]
                way = way / np.linalg.norm(way)
                bones[f"left{finger}Tip"] = last, at + way * ((v[w[:, order[last]] > 0.5] - at) @ way).max()
            wide = lambda w: np.pad(w, ((0, 0), (0, len(bones) - w.shape[1])))
            return [(name, v, f, {}, wide(more["w"])) for name, v, f, more in parts], bones


def main(model, out):
    glb = Glb(model)
    note = permitted(glb.g["extensions"]["VRMC_vrm"]["meta"])
    parts, bones = cut(glb)
    write(out, parts, {"source": note, "modified": "cut out the left hand and part of the forearm only; removed the textures and added marker bones at the fingertips"}, "tools/sculpt/hand.py", bones)
    for name, v, f, *_ in parts:
        print(f"{name}: vertices {len(v)}, faces {len(f)}")
    print(f"wrist to middle fingertip: {(bones['leftMiddleTip'][1] - bones['leftHand'][1])[0] * 1000:.1f}mm")
    print(out, round(Path(out).stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
