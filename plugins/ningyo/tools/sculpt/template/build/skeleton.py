"""Positions of the bones. The pose is the same A-pose as the design sheets, with the arms lowered. The palms face the body (thumbs forward).

Change only values: MEASURED. When you write a joint measured on the turnaround, only that joint is replaced. Joints you do not write get the position of the shared body (GNM) scaled to match the height of the chin.
Do not touch (computed): everything else. The finger bones are determined by the hand reference and hand in art.json, and the eye bones by the landmarks in art.json.

The shared body has a more adult skeleton than the design sheets, and does not fit them as it is. Always measure the neck, shoulders, elbows, wrists, hip joints, knees and ankles on the design sheets and write them.
Write only the left half of the body. The right is mirrored. Units are m, the character's left is +x, up is +y, the front is +z, and the feet are at 0.
"""

import json
from pathlib import Path

import numpy as np
from hand_fit import joints, level, planted, taught
from places import ROOT
from vrm import FINGERS, SIDES, Skeleton

# Example: MEASURED = {"neck": (0, 1.35, -0.03), "UpperArm": (0.13, 1.31, -0.03)}. The names are those in CENTER and LEFT
MEASURED = {}

ART = json.loads(Path(__file__).with_name("art.json").read_text())
MARKS = ART["body"]["face"]["marks"]
HEAD = np.array([0, MARKS["chin"] + 0.0115, MARKS["tip"] - 0.107])  # the head bone. Slightly above the chin, straight above the neck
GNM = np.load(ROOT / "reference/gnm/gnm.npz")
AT = dict(zip([str(n) for n in GNM["joint_names"]], GNM["joints"].astype(float)))
# The chin tip of the shared body is at 1.4655 m. Its shoulders are raised and the neck hardly shows, so make it smaller by that amount, to leave about 5 cm from the shoulders to the chin
SCALE = MARKS["chin"] / 1.51


def placed(name, height=None):
    """Move a joint of the shared body to the size of the character. In its pose the head leans forward, so shift the joints back, more and more from the hips to the head, to make it stand straight.

    height: the joint whose height decides how far to shift back. The arms are shifted by the same amount as the shoulders, so that their shape does not change.
    """
    p, low, high = AT[name] * SCALE, AT["hips"][1], AT["head"][1]
    up = np.clip((AT[height or name][1] - low) / (high - low), 0, 1)
    return p + [0, 0, (HEAD[2] - AT["head"][2] * SCALE) * up**2]


ARM = np.array([-0.035, 0.022, 0])  # the shared body has wider shoulders than the design sheets, and its shoulder bones are also lower, so shift the arms inward and up
CENTER = {n: placed(n) * [0, 1, 1] for n in ("hips", "spine", "chest", "upperChest", "neck")} | {"head": HEAD}
LEFT = {n: placed("left" + n) for n in ("Shoulder", "UpperLeg", "LowerLeg", "Foot", "Toes")} | {n: placed("left" + n, "leftUpperArm") + ARM for n in ("UpperArm", "LowerArm", "Hand")}
if unknown := set(MEASURED) - {*CENTER, *LEFT}:
    raise SystemExit(f"✗ MEASURED in skeleton.py has unknown joints: {', '.join(sorted(unknown))}")
CENTER, LEFT = ({n: np.array(MEASURED.get(n, p), float) for n, p in part.items()} for part in (CENTER, LEFT))
# The eye bone. It is the center of the sphere that the iris slides on, so it is deep in the head, further inward than the eye
BALL = np.array([np.mean(MARKS["eye"], 0)[0] * 0.11, np.mean(MARKS["eye"], 0)[1] + 0.002, HEAD[2]])
HAND = taught(ROOT / "reference/vroid/hand.glb")
LEVEL = level(HAND)
PARENT = {"Shoulder": "upperChest", "UpperArm": "Shoulder", "LowerArm": "UpperArm", "Hand": "LowerArm", "UpperLeg": "hips", "LowerLeg": "UpperLeg", "Foot": "LowerLeg", "Toes": "Foot", "Eye": "head"}


def build():
    sk, tips = Skeleton(), {}
    parent = None
    for n, p in CENTER.items():
        sk.add(n, parent, p)
        parent = n
    fingers = joints(HAND, planted(HAND, LEFT["UpperArm"], LEFT["LowerArm"], LEFT["Hand"], ART["hand"]))
    for side, sign in zip(SIDES, (1, -1)):
        flip = np.array([sign, 1, 1])
        for n, p in (LEFT | {"Eye": BALL}).items():
            up = PARENT[n]
            sk.add(side + n, up if up in CENTER else side + up, p * flip)
        for f, js in FINGERS.items():
            up = side + "Hand"
            for j in js:
                sk.add(side + f + j, up, fingers["left" + f + j] * flip)
                up = side + f + j
            tips[up] = fingers["left" + f + "Tip"] * flip
        for k in (1, 2, 3):  # helper bones that share the twist of the forearm
            a, b = sk.at[side + "LowerArm"], sk.at[side + "Hand"]
            sk.add(f"{side}LowerArmTwist{k}", side + "LowerArm", a + (b - a) * k / 4)
    return sk, tips


def twists():
    return [(f"{s}LowerArmTwist{k}", s + "Hand", k / 4) for s in SIDES for k in (1, 2, 3)]
