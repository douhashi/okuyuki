# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Cuts only the head out of the Vita VRM and makes the shared head and expression reference (GLB).

Usage: ningyo run tools/sculpt/head.py <Vita VRM> <output.glb>
What is kept: the parts of the face (skin, sclera, iris, lashes, eyebrows, mouth and so on), the back of the head, and the movement of each expression. The body, clothes, hair and textures are not included.
The parts are split into nodes, and the expressions become morph targets with the same names as in the VRM. You can open and move it as it is in Blender and similar tools.
"""

import json
import struct
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from quality import Glb

# The material names of the original VRM and the part names
PARTS = {"FaceMouth": "mouth", "EyeIris": "iris", "EyeHighlight": "highlight", "Face_00": "skin", "EyeWhite": "sclera", "FaceBrow": "brow", "FaceEyelash": "lash", "FaceEyeline": "eyeline"}
BACK = "back_of_head"  # the part of the body surface that is attached to the head bone
COLOR = {"nail": (0.95, 0.72, 0.70), "skin": (0.98, 0.86, 0.80), BACK: (0.98, 0.86, 0.80), "iris": (0.35, 0.45, 0.75), "highlight": (1, 1, 1), "sclera": (0.97, 0.97, 1), "mouth": (0.75, 0.40, 0.42)}


def tidy(v, f, moves):
    """Join vertices at the same position. Discard vertices that are not used."""
    used = np.unique(f)
    _, first, back = np.unique(np.round(v[used] * 1e6).astype(int), axis=0, return_index=True, return_inverse=True)
    order = np.zeros(len(v), int)
    order[used] = back.ravel()
    pick = used[first]
    f = order[f]
    return v[pick], f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])], {e: d[pick] for e, d in moves.items()}


def cut(glb):
    """[(part name, vertices, faces, movement of each expression)]"""
    g = glb.g
    vrm = g["extensions"]["VRMC_vrm"]
    preset = vrm["expressions"]["preset"]
    face = next(b["node"] for e in preset.values() for b in e.get("morphTargetBinds", []))
    for piece in g["meshes"][g["nodes"][face]["mesh"]]["primitives"]:
        name = next(v for k, v in PARTS.items() if k in g["materials"][piece["material"]]["name"])
        moves = {}
        for e, how in preset.items():
            binds = [b for b in how.get("morphTargetBinds", []) if b["node"] == face]
            if binds and e != "neutral":
                moves[e] = sum(glb.read(piece["targets"][b["index"]]["POSITION"]).astype(float) * b["weight"] for b in binds)
        yield name, *tidy(glb.read(piece["attributes"]["POSITION"]).astype(float), glb.read(piece["indices"]).reshape(-1, 3).astype(int), moves)
    # The back of the head is part of the skin surface of the body. The neck is covered by the body reference (GNM Body), so it is not included
    bone = vrm["humanoid"]["humanBones"]["head"]["node"]
    for node in g["nodes"]:
        if "mesh" not in node or node is g["nodes"][face]:
            continue
        joint = g["skins"][node["skin"]]["joints"].index(bone)
        for piece in g["meshes"][node["mesh"]]["primitives"]:
            if "Body_00_SKIN" not in g["materials"][piece["material"]]["name"]:
                continue
            a = piece["attributes"]
            f = glb.read(piece["indices"]).reshape(-1, 3).astype(int)
            share = ((glb.read(a["JOINTS_0"]) == joint) * glb.read(a["WEIGHTS_0"])).sum(1)
            yield BACK, *tidy(glb.read(a["POSITION"]).astype(float), f[(share[f] > 0.5).all(1)], {})


def permitted(meta):
    """Make sure that the VRM allows modification and redistribution, and return the source information to write into what is cut out."""
    assert meta["modification"] == "allowModificationRedistribution" and meta["allowRedistribution"], "do not use a VRM that does not allow modification and redistribution"
    return {k: meta[k] for k in ("name", "version", "authors", "licenseUrl", "modification", "allowRedistribution", "creditNotation") if k in meta}


def write(path, parts, note, by="tools/sculpt/head.py", bones=None):
    """Write a GLB with one node for each part. bones: {bone name: (parent name or None, position)}. If given, the fifth item of each part is attached as weights (n, number of bones) in that order."""
    blob, views, accessors = bytearray(), [], []

    def put(a, kind, target=None):
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes} | ({"target": target} if target else {}))
        blob.extend(a.tobytes())
        size = {"bufferView": len(views) - 1, "componentType": {"f4": 5126, "u4": 5125, "u2": 5123}[a.dtype.str[1:]], "count": len(a), "type": kind}
        accessors.append(size | ({"min": a.min(0).tolist(), "max": a.max(0).tolist()} if kind == "VEC3" else {}))
        return len(accessors) - 1

    nodes, meshes, materials = [], [], []
    for name, v, f, moves, *skin in parts:
        attributes = {"POSITION": put(v.astype(np.float32), "VEC3", 34962)}
        for w in skin:
            order = np.argsort(-w, axis=1, kind="stable")[:, :4]
            share = np.take_along_axis(w, order, 1)
            attributes |= {"JOINTS_0": put(np.where(share > 0, order, 0).astype(np.uint16), "VEC4", 34962), "WEIGHTS_0": put((share / share.sum(1, keepdims=True)).astype(np.float32), "VEC4", 34962)}
        piece = {"attributes": attributes, "indices": put(f.astype(np.uint32).ravel(), "SCALAR", 34963), "material": len(materials)}
        if moves:
            piece["targets"] = [{"POSITION": put(d.astype(np.float32), "VEC3")} for d in moves.values()]
        materials.append({"name": name, "doubleSided": True, "pbrMetallicRoughness": {"baseColorFactor": [*COLOR.get(name, (0.25, 0.2, 0.25)), 1], "metallicFactor": 0, "roughnessFactor": 1}})
        meshes.append({"name": name, "primitives": [piece]} | ({"weights": [0.0] * len(moves), "extras": {"targetNames": list(moves)}} if moves else {}))
        nodes.append({"name": name, "mesh": len(meshes) - 1} | ({"skin": 0} if skin else {}))
    roots, skins = list(range(len(nodes))), {}
    if bones:
        names, base = list(bones), len(nodes)
        at = {n: np.asarray(p, float) for n, (_, p) in bones.items()}
        for n, (up, _) in bones.items():
            children = [base + names.index(c) for c in names if bones[c][0] == n]
            nodes.append({"name": n, "translation": (at[n] - (at[up] if up else 0)).round(7).tolist()} | ({"children": children} if children else {}))
        roots += [base + k for k, n in enumerate(names) if bones[n][0] is None]
        inverse = np.tile(np.eye(4, dtype=np.float32), (len(names), 1, 1))
        inverse[:, 3, :3] = [-at[n] for n in names]  # columns first
        skins = {"skins": [{"joints": [base + k for k in range(len(names))], "inverseBindMatrices": put(inverse.reshape(-1, 16), "MAT4")}]}
    g = {"asset": {"version": "2.0", "generator": by, "extras": note}, "scene": 0, "scenes": [{"nodes": roots}], "nodes": nodes, "meshes": meshes, "materials": materials, **skins, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(g, ensure_ascii=False).encode()
    text += b" " * (-len(text) % 4)
    Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + blob)


def main(model, out):
    glb = Glb(model)
    note = permitted(glb.g["extensions"]["VRMC_vrm"]["meta"])
    parts = list(cut(glb))
    write(out, parts, {"source": note, "modified": "cut out the head only; removed the textures, hair and bones"})
    for name, v, f, moves in parts:
        moving = [e for e, d in moves.items() if np.abs(d).max() > 1e-6]
        print(f"{name}: vertices {len(v)}, faces {len(f)}, expressions that move it {len(moving)}")
    print(out, round(Path(out).stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
