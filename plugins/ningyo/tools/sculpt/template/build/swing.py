"""Swinging parts (spring bones). The bone chains of the hair, the weights that follow them, and the colliders of the body.

Rebuild: all of this file. At first there is only one bone chain, back, for the strand at the back (hair.back). When you add hair strands, add bone chains and colliders.
Give each bone chain the same name as the swinging part passed in <name>.test.ts.
"""

import hair
import numpy as np
from mesh import spline
from skeleton import CENTER, LEFT

AT = 0.10, 0.40, 0.70, 1.0  # the joints of the strand at the back, as ratios along its center line. The last one is the end of the tip


def build(sk):
    """Add the bones, and return the list of the bone chains of the swinging parts."""
    parent, bones = "head", []
    for k, p in enumerate(spline(np.linspace(0, 1, 6), hair.strand(), np.array(AT))):
        sk.add(f"back_{k}", parent, p)
        parent = f"back_{k}"
        bones.append(parent)
    # Stiff at the root, softer toward the tip
    how = [{"stiffness": s, "gravityPower": 0.10, "dragForce": 0.55, "hitRadius": 0.020} for s in (1.5, 1.2, 0.9, 0.8)]
    return [("back", bones, how, ["neck", "chest"])]


def weights(sk, m):
    """The weights of the strand at the back. The weight of each joint is 1 in the middle of its section, and changes smoothly in between."""
    middle = np.r_[AT[0], (np.array(AT[:-1]) + AT[1:]) / 2]
    out = np.zeros((len(m.v), len(sk.names)))
    for k, bone in enumerate(("head", "back_0", "back_1", "back_2")):
        out[:, sk.index(bone)] = np.interp(m.a["along"], middle, np.eye(4)[k])
    return out


def colliders(sk):
    """Colliders of the body. {group: [(bone, position, radius, position of the other end or None)]}"""
    neck, head, chest = CENTER["neck"], CENTER["head"], CENTER["upperChest"]
    wide = [LEFT["UpperArm"][0] * 0.4, 0, 0]
    return {"neck": [("neck", neck, 0.038, neck + (head - neck) * 0.7)], "chest": [("upperChest", chest - wide, 0.070, chest + wide)]}
