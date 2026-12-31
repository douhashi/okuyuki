"""The coordinates of the face design sheet, the lines of the eyes, eyebrows and mouth, and the lines for each expression.

Rebuild: the lines (UPPER, LOWER, BROW, MOUTH, IRIS, IRIS_WIDE, FACES). At first they are derived from the lines of the shared head (reference/head.npz).
After you read the face design sheet and the expression sample, replace "Lines derived from the reference" below with the lists of pixels you read (example: UPPER = [(1151, 1205), …]).
Do not touch (computed): the coordinate conversion. Only art.json defines the scale, the center, the chin row and the landmarks.

The lines are in pixel coordinates of the face design sheet (face.image in art.json), for the character's left eye (on the right of the image), in order from the inner corner to the outer corner. The right eye is mirrored.
"""

import json
from pathlib import Path

import numpy as np
from face_fit import rims
from mesh import curve

ART = json.loads(Path(__file__).with_name("art.json").read_text())
MARKS = ART["body"]["face"]["marks"]
PX, CHIN = ART["face"]["metres_per_pixel"], ART["face"]["chin"]  # 1 pixel (m), and the height of the chin tip
MIDDLE, CHIN_ROW = ART["face"]["middle"], ART["face"]["chin_row"]  # the center column of the face, and the row of the chin tip
EYE_MIDDLE, TILT = MIDDLE - ART["face"]["eye_shift"][0], ART["face"]["eye_shift"][1]  # the column midway between the eyes, and the offset of the eye height
NOSE, LIP, TIP = MARKS["nose"], MARKS["mouth"], MARKS["tip"]
EYE = float(np.mean(MARKS["eye"], 0)[1])  # height of the eyes
REFERENCE = Path(__file__).parents[1] / "reference/head.npz"


def eye_xy(p):
    """Convert the eye and eyebrow lines (pixels) to (x, y) (m) on the character's left."""
    p = np.asarray(p, float)
    return np.stack([(p[..., 0] - EYE_MIDDLE) * PX, CHIN + (CHIN_ROW - p[..., 1] - TILT) * PX], -1)


def eye_px(p):
    """The inverse of eye_xy."""
    p = np.asarray(p, float)
    return np.stack([p[..., 0] / PX + EYE_MIDDLE, CHIN_ROW - TILT - (p[..., 1] - CHIN) / PX], -1)


def mouth_xy(p):
    p = np.asarray(p, float)
    return np.stack([(p[..., 0] - MIDDLE) * PX, CHIN + (CHIN_ROW - p[..., 1]) * PX], -1)


def row(y):
    """The row of the face design sheet for a height (m)."""
    return CHIN_ROW - (y - CHIN) / PX


# --- Lines derived from the reference --------------------------------------------------------


class Taught:
    """The lines of the eye edges, eyebrows and mouth of the shared head. e is the expression (None is neutral)."""

    def __init__(self):
        self.z = np.load(REFERENCE)
        v = self.v = self.z["skin/v"].astype(float)
        rings = rims(self.z["skin/f"])
        ring = min(rings, key=lambda r: np.hypot(*(v[r, :2].mean(0) - np.mean(MARKS["eye"], 0))))
        self.mouth = min(rings, key=lambda r: np.hypot(*(v[r, :2].mean(0) - [0, LIP])))
        ring = ring[np.argsort(v[ring, 0])]
        first, last = ring[0], ring[-1]
        over = v[ring, 1] > np.interp(v[ring, 0], v[[first, last], 0], v[[first, last], 1])
        inner = (ring != first) & (ring != last)
        self.upper, self.lower = ([first, *ring[inner & side], last] for side in (over, ~over))

    def moved(self, part, e):
        key = f"{part}/{e}"
        return self.z[f"{part}/v"].astype(float) + (self.z[key] if e and key in self.z else 0)

    def lid(self, side, e=None):
        """The edge of the eyelid. side: upper or lower."""
        return [tuple(p) for p in curve(eye_px(self.moved("skin", e)[side, :2]), 14)]

    def brow(self, e=None):
        """The center line of the eyebrow. The middle of each of 8 parts, from the side of the inner corner of the eye."""
        rest = self.moved("brow", None)
        order = np.argsort(rest[:, 0])
        order = order[rest[order, 0] > 0]
        return [tuple(eye_px(self.moved("brow", e)[part, :2].mean(0))) for part in np.array_split(order, 8)]

    def lips(self, e=None):
        """(half width, row of the mouth corners, row of the upper edge, row of the lower edge) of the mouth."""
        q, rest = self.moved("skin", e)[self.mouth], self.v[self.mouth]
        corner, middle = q[np.argmax(rest[:, 0])], q[np.abs(rest[:, 0]) < 0.004, 1]
        return corner[0] / PX, row(corner[1]), row(middle.max()), row(middle.min())

    def shape(self, e):
        """The mouth of expression e (in the format of mouth in FACES). The mouth of the reference moves too much, so take only the direction from it and make it smaller.

        Keep the mouth closed in the emotions. If it is open, talking with that emotion adds the movement of the mouth shapes to it, and the surface flips.
        """
        wide, line, *_ = self.lips()
        half, corner, top, bottom = self.lips(e)
        half = np.clip(half, 0.55 * wide, 1.15 * wide)
        if e in ("happy", "relaxed", "sad", "angry"):  # a width that still leaves the line when combined with the puckered mouth (ou)
            return max(half, 0.8 * wide), line + 0.6 * (corner - line), row(LIP), row(LIP), 1
        # For an open mouth, 0.5 times upward and 0.7 times downward. Never make a shape that looks closed
        top, bottom = row(LIP) + 0.5 * min(top - row(LIP), 0), row(LIP) + max(0.7 * (bottom - row(LIP)), 0.004 / PX)
        return half, line + 0.4 * (corner - line), top, bottom, 2

    def iris(self):
        """The (center, horizontal and vertical radius) of the iris. The iris of the reference continues far behind the eyelids, so shrink it to the size that shows."""
        p = self.moved("iris", None)
        p = p[p[:, 0] > 0, :2]
        return tuple(eye_px((p.min(0) + p.max(0)) / 2)), tuple(0.86 * np.ptp(p, 0) / 2 / PX)

    def face(self, e):
        """The lines of expression e (in the format of FACES)."""
        out = {}
        if e != "blink":
            out |= {"mouth": self.shape(e), "brow": self.brow(e)}
        if e in ("happy", "blink"):  # for closed eyes, pass the same line for upper and lower. A smile is an arc that curves upward, and a blink is an arc that sags downward
            out["lid"] = out["low"] = self.lid(self.upper if e == "happy" else self.lower, e)
        elif e in ("relaxed", "sad", "angry", "surprised"):
            out |= {"lid": self.lid(self.upper, e), "low": self.lid(self.lower, e)}
        return out


TAUGHT = Taught()
UPPER, LOWER = TAUGHT.lid(TAUGHT.upper), TAUGHT.lid(TAUGHT.lower)  # the edges of the upper and lower eyelids in the neutral face
BROW = TAUGHT.brow()  # the center line of the eyebrow in the neutral face
MOUTH = (*TAUGHT.lips()[:2], row(LIP))  # half width, row of the mouth corners and row of the middle, for the neutral mouth
IRIS, IRIS_WIDE = TAUGHT.iris()  # center of the iris, and its horizontal and vertical radius
# Movements that do not show in the lines (m). cheek: how far the cheeks rise, jaw: how far the jaw drops, pucker: how far the lips push out. iris: horizontal and vertical scale of the iris, and the row of its center
MOVES = {
    "happy": {"cheek": 0.0032}, "surprised": {"jaw": 0.002, "iris": (0.92, 0.92, IRIS[1])},
    "aa": {"jaw": 0.0022}, "ih": {"jaw": 0.0008}, "ou": {"jaw": 0.001, "pucker": 0.003}, "ee": {"jaw": 0.001}, "oh": {"jaw": 0.002, "pucker": 0.0018},
}
# The lines for each expression. lid, low: the edges of the upper and lower eyelids (pass the same line when the eye closes fully), brow: the center line of the eyebrow,
# mouth: half width, row of the mouth corners, row of the upper edge, row of the lower edge, roundness (2 is an open mouth. A closed mouth is around 1, and with a larger value only the ends rise)
FACES = {e: TAUGHT.face(e) | MOVES.get(e, {}) for e in ("happy", "relaxed", "sad", "angry", "surprised", "aa", "ih", "ou", "ee", "oh", "blink")}
