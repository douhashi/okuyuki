# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "triangle==20250106", "numba==0.62.1"]
# ///
"""Assembles the parts and exports them to a VRM.

Change only values: NAME (the display name stored in the VRM), and the colors, shading and outline thickness of the materials. When you add a part, add one line to head, locks or dressed.
Do not touch (computed): how the weights are copied, and the export.

head, locks and dressed are only run again when something they are made from has changed (docs/pipeline.md#reusing-the-parts-that-did-not-change of the tools). Pass them everything they need as arguments.
Rebuild with `ningyo model:build <name>`. Add `--fresh` to rebuild everything. To run this file directly, pass the path of the VRM to write.
"""

import copy
import os
import sys
from pathlib import Path

import numpy as np

# Location of the tools. The rule is in docs/tools.md#how-locations-are-passed of the tools
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(os.environ.get("NINGYO_ROOT") or Path(__file__).resolve().parents[3]) / "tools/sculpt"))

import reuse  # sets the location of the caches and watches which files are read, so import it before the modules below
import body
import dress_art
import face
import face_art
import hair
import skeleton
import swing
import terms
import vrm
from mannequin import Mannequin
from mesh import merge, mirrored, smoothstep

NAME = "Template"

FLAT = {"shift": 1.0, "toony": 1.0}  # no shading
FLESH = {"shade": (250, 220, 210), "shift": -0.05, "toony": 0.94, "outline": (0.0009, face_art.SKIN_LINE)}
CLOTH = {"shade": (214, 208, 214), "shift": -0.10, "toony": 0.92, "outline": (0.0009, (84, 84, 96))}
HAIR = {"shade": (214, 206, 214), "shift": -0.10, "toony": 0.88, "outline": (0.0009, (62, 54, 60))}


class Parts:
    """The parts that go into one node (material name, surface, expression movement), with their textures and materials."""

    def __init__(self):
        self.items, self.textures, self.looks = [], {}, {}

    def add(self, name, m, look, image=None, moves=None):
        if "uv" not in m.a:
            m.a["uv"] = np.full((len(m.v), 2), 0.5)
        if image is not None:
            self.textures[name] = image
            look = look | {"texture": name}
        self.looks[name] = look
        self.items.append((name, m, moves or {}))


def rigid(sk, m, bone):
    """A part that follows one bone as a whole."""
    m.a["W"] = np.zeros((len(m.v), len(sk.names)))
    m.a["W"][:, sk.index(bone)] = 1
    return m


def elbowed(sk, m, wide=0.070):
    """The left and right elbows. How the weight is split between the upper arm and the forearm is decided only by the position along the axis of the arm, changing smoothly over wide (m) to each side. If it is copied from the body reference, it changes over a short distance, and the lines and shading tear when the arm bends."""
    k = smoothstep(body.UPPER - wide, body.UPPER + wide, body.along(m.v)[0])
    for side in ("left", "right"):
        upper, fore = sk.index(f"{side}UpperArm"), sk.index(f"{side}LowerArm")
        both = m.a["W"][:, upper] + m.a["W"][:, fore]
        m.a["W"][:, upper], m.a["W"][:, fore] = both * (1 - k), both * k
    return m


def head(sk):
    """The parts of the face."""
    parts = Parts()

    def add(name, made, look, image=None, bone="head"):
        m, moves = made
        parts.add(name, rigid(sk, m, bone), look, image, moves)

    skin, moves = face.skin()
    add("Face", (skin, moves), FLESH, face_art.skin())
    add("Ear", face.both(face.ear(), {}), FLESH | {"color": face_art.SKIN})
    add("Lash", face.both(*face.lash()), FLAT | {"color": face_art.LASH, "double": True})
    add("Brow", face.brow(), FLAT | {"double": True}, face_art.brow())
    add("MouthLine", face.mouth_line(), FLAT | {"color": (98, 44, 40), "double": True})  # if this is lighter, the check cannot recognize it as a line
    inner = face.mouth_inside(skin, moves)
    add("MouthDeep", inner["MouthDeep"], FLAT | {"color": (143, 43, 38)})
    add("Tongue", inner["Tongue"], FLAT | {"color": (226, 112, 104)})
    add("Teeth", inner["Teeth"], FLAT | {"color": (255, 254, 252), "double": True})
    sclera, shade, iris, moves = face.eyeball()
    add("Sclera", face.both(sclera, shade), FLAT, face_art.sclera())
    image = face_art.iris()
    other = mirrored(iris)
    other.a["uv"] = other.a["uv"] * [-1, 1] + [1, 0]  # the highlights of the iris are on the same side in both eyes
    add("Eye", (iris, moves), FLAT, image, "leftEye")
    add("Eye", (other, {e: d * [-1, 1, 1] for e, d in moves.items()}), FLAT, image, "rightEye")
    return parts


def locks(sk):
    """Hair."""
    parts = Parts()
    cap, back = rigid(sk, hair.cap(), "head"), hair.back()
    back.a["W"] = swing.weights(sk, back)
    cap.a["along"] = np.zeros(len(cap.v))
    parts.add("Hair", merge([cap, back]), HAIR, hair.paint())
    over, moves = hair.brow_over()
    parts.add("HairBrow", rigid(sk, over, "head"), FLAT, face_art.brow(), moves)
    return parts


def dressed(sk, tips):
    """Body, clothes and shoes."""
    man, parts = Mannequin(sk, tips, body.BASE), Parts()
    ids = lambda *names: [k for k, n in enumerate(sk.names) if any(n.endswith(e) for e in names)]
    core = ids("hips", "spine", "chest", "upperChest", "neck")
    legs = ids("hips", "UpperLeg", "LowerLeg", "Foot", "Toes")

    def weighed(m, only, smooth=8):
        """From the body reference, copy the weights of the bones listed in the argument only."""
        m.a["W"] = man.weights(m, only, smooth)
        return m

    def pair(name, m, look, image=None):
        """The left part, and the mirrored right part."""
        other = mirrored(m)
        other.a["W"] = m.a["W"][:, sk.flip()]
        parts.add(name, m, look, image)
        parts.add(name, other, look, image)

    skin = FLESH | {"color": face_art.SKIN}
    parts.add("Skin", weighed(body.neck(), [*core, *ids("head")]), skin)
    shirt, image = dress_art.shirt(elbowed(sk, weighed(body.shirt(), core + ids("Shoulder", "UpperArm", "LowerArm"), 24)))  # smooth the armpit widely, so that no web of cloth stretches there when the arm is raised
    parts.add("Shirt", shirt, CLOTH | {"double": True}, image)
    parts.add("Pants", weighed(body.pants(), ids("hips", "spine", "UpperLeg", "LowerLeg")), CLOTH | {"color": dress_art.PANTS, "double": True})
    pair("Leg", weighed(body.legs(), legs), skin)
    pair("Shoe", weighed(body.shoe(), ids("LowerLeg", "Foot", "Toes")), CLOTH | {"color": dress_art.SHOE, "double": True})
    # Copy the weights from the wrist on from the hand reference
    arm, nails = body.arm(), body.nails()
    arm.a["W"] = body.bare_hand().weights(arm, sk, man.weights(arm, ids("leftShoulder", "leftUpperArm", "leftLowerArm", "Twist1", "Twist2", "Twist3"), 3))
    arm = elbowed(sk, arm)
    nails.a["W"] = body.bare_hand().weights(nails, sk, 0, 0)
    pair("Hand", arm, skin)
    pair("Nail", nails, {"shade": (248, 216, 210), "shift": -0.05, "toony": 0.94}, dress_art.nail())
    return parts


def main(out):
    meta = terms.meta(NAME, Path(__file__).resolve().parents[1].name)  # do not start the long modeling with missing settings
    sk, tips = skeleton.build()
    still = copy.deepcopy(sk)  # without the bones of the hair, so that the face and the body are not made again when the hair changes
    chains = swing.build(sk)
    # The face, hair and body do not depend on each other. To make hair that lies on the clothes, call reuse.make again with the clothes as an argument
    made = reuse.make({"Face": (head, still), "Hair": (locks, sk), "BodyMesh": (dressed, still, tips)})
    parts = {name: p.items for name, p in made.items()}
    # The nails are separate surfaces on the fingers. In the body mesh each finger is one connected surface, so keep the nails apart
    parts["Nails"] = [item for item in parts["BodyMesh"] if item[0] == "Nail"]
    parts["BodyMesh"] = [item for item in parts["BodyMesh"] if item[0] != "Nail"]
    textures = {k: v for p in made.values() for k, v in p.textures.items()}
    looks = {k: v for p in made.values() for k, v in p.looks.items()}
    expressions = {e: {"blink": "blend" if e in ("happy", "angry", "sad", "relaxed", "surprised") else "none"} for e in face.FACES}
    expressions["surprised"]["mouth"] = "blend"  # the mouth is already open. Adding a mouth shape would make the width negative and flip the surface
    springs = {"colliders": swing.colliders(sk), "chains": chains}
    vrm.export(out, meta, sk, tips, parts, looks, textures, expressions, springs, skeleton.twists(), level=skeleton.LEVEL, look_at=face.GAZE)
    print(out, sum(len(m.f) for part in parts.values() for _, m, _ in part), "triangles", round(Path(out).stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main(sys.argv[1])
