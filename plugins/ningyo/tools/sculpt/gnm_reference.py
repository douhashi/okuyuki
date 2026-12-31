# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6"]
# ///
"""Makes the shared human body reference. Reads GNM Body by Google (Apache 2.0) and writes the bone positions, the skin weights, the distribution of twist and the expression movements under the VRM bone names.

Usage: ningyo run tools/sculpt/gnm_reference.py reference/gnm/gnm.npz
It is not used to copy the shape. It is used to learn where to place the bones, how much the skin follows each bone, and which parts of the face move by how much.
The triangles that form the surface are written to faces.npz in the same folder.
The original data (about 80MB) is saved in ~/.cache/ningyo/ and read from there the next time.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

import numpy as np

COMMIT = "69a73d4e70c0daacdb2af9e71cc8e52260868781"
SOURCES = {
    "gnm_body.npz": "https://huggingface.co/google/gnm-v4/resolve/8d61589a34a9d2edbaf29a36bf280421f3aab632/v4_0/gnm_body.npz",
    "expression_decoder_model.npz": f"https://raw.githubusercontent.com/google/GNM/{COMMIT}/gnm/shape/data/semantic_sampler/expression_decoder_model.npz",
}
# The kinds of expressions in GNM (in the order of Expression in semantic_sampler.py)
EXPRESSIONS = "surprise disgust suck compress stretch happy squint platysma blow funneler smile corners_down pucker wink_left wink_right mouth_left mouth_right lips_in snarl tongue".split()
CENTER = {"hips": "hips", "spine_1": "spine", "spine_2": "chest", "spine_3": "upperChest", "neck": "neck", "head": "head"}
SIDE = {"eye": "Eye", "shoulder": "Shoulder", "arm": "UpperArm", "elbow": "LowerArm", "hand": "Hand", "leg": "UpperLeg", "knee": "LowerLeg", "foot": "Foot", "toe_base": "Toes"}
FINGERS = {"thumb": ("Thumb", ["Metacarpal", "Proximal", "Distal", "Tip"])} | {
    f: (n, ["Proximal", "Intermediate", "Distal", "Tip"]) for f, n in (("index", "Index"), ("middle", "Middle"), ("ring", "Ring"), ("pinky", "Little"))
}


def fetch(name):
    path = Path.home() / ".cache/ningyo" / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        urllib.request.urlretrieve(SOURCES[name], part)
        part.rename(path)
    print(name, hashlib.sha256(path.read_bytes()).hexdigest())
    return np.load(path, allow_pickle=False)


def vrm_name(joint):
    if joint in CENTER:
        return CENTER[joint]
    side, rest = joint.split("_", 1)
    if rest in SIDE:
        return side + SIDE[rest]
    _, finger, number = rest.split("_")
    name, parts = FINGERS[finger]
    return side + name + parts[int(number) - 1]


def decode(model, kind):
    """The average movement for each kind of expression (383 strengths)."""
    x = np.zeros(int(model["latent_dim"]) + int(model["condition_dim"]), np.float32)
    x[int(model["latent_dim"]) + kind] = 1
    layers = len(model["activations"])
    for i in range(layers):
        x = x @ model[f"kernel_{i}"] + model[f"bias_{i}"]
        if i < layers - 1:
            x = np.maximum(x, 0)
    return x


def skinned(body):
    """The numbers of the vertices used for the reference (the skin of the body, without the eyeballs and the inside of the mouth), and the triangles made only of them."""
    groups = {str(n): body["vertex_groups"][i] > 0.5 for i, n in enumerate(body["vertex_group_names"])}
    skin = np.flatnonzero(groups["skin"] & ~groups["mouth_sock"])
    order = np.full(body["template_vertex_positions"].shape[0], -1)
    order[skin] = np.arange(len(skin))
    tri = order[body["triangles"]]
    return skin, tri[(tri >= 0).all(1)]


def main(out):
    body, decoder = fetch("gnm_body.npz"), fetch("expression_decoder_model.npz")
    groups = {str(n): body["vertex_groups"][i] > 0.5 for i, n in enumerate(body["vertex_group_names"])}
    skin, tri = skinned(body)
    joints = [vrm_name(str(j)) for j in body["joint_names"]]
    rig = [str(j) for j in body["deformation_rig/joint_names"]]
    twist = {j: float(f) for j, f in zip(rig, body["deformation_rig/twist_fractions"]) if "twist" in j}
    basis = body["expression_basis"]
    moves = np.stack([np.tensordot(decode(decoder, k), basis, 1)[skin] for k in range(len(EXPRESSIONS))])
    np.savez_compressed(
        out,
        joint_names=np.array(joints),
        joints=body["template_joint_positions"],
        vertices=body["template_vertex_positions"][skin],
        weights=np.round(body["skinning_weights"][:, skin].T, 4),
        # The twist helper bones (at 1/4, 1/2 and 3/4 of the arms and legs) and their weights
        twist_names=np.array(list(twist)),
        twist_fractions=np.array(list(twist.values()), np.float32),
        twist_weights=np.round(body["deformation_rig/skinning_weights"][[rig.index(j) for j in twist]][:, skin].T, 4),
        regions=np.array([n for n in groups if n.endswith("_region")]),
        region_masks=np.stack([groups[n][skin] for n in groups if n.endswith("_region")]),
        expression_names=np.array(EXPRESSIONS),
        expressions=moves.astype(np.float32),
    )
    np.savez_compressed(Path(out).with_name("faces.npz"), triangles=tri.astype(np.uint16))
    print(out, len(skin), "vertices", len(joints), "bones", twist)


if __name__ == "__main__":
    main(sys.argv[1])
