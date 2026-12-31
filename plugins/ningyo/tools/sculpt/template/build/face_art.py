"""Textures of the face (skin, iris, sclera, eyebrows).

Rebuild: iris, and the lines inside skin. At first the textures have only the minimum needed to read the shapes. When you make the bangs, add the shape of their shadow to hair_shadow.
Change only values: the colors below. The skin color is also used for the skin that shows outside the clothes (dress_art.py).
Do not touch (computed): the projection of the texture onto the head from the front, and the shade at the nape. The coordinates are the pixels of the face design sheet. lines.py reads the scale and the center from art.json.
"""

import cv2
import hair
import numpy as np
from face import BROW_EDGE, CHIN, CREASE, EYE_VIEW, HEAD, IRIS, IRIS_WIDE, LID_REACH, LOWER, MIDDLE, PX, ROUND, TOP, UPPER, rows
from lines import ART, CHIN_ROW, EYE_MIDDLE, NOSE, TILT, eye_xy, row
from mesh import curve, smoothstep
from paint import Canvas, sample, stroke

SKIN, SKIN_SHADE, SKIN_LINE = (252, 233, 224), (242, 196, 182), (150, 84, 70)
HAIR_SHADOW = (246, 212, 201)
LASH = (62, 46, 50)
BROW_INK, BROW_FILL = (86, 72, 78), (150, 138, 142)
IRIS_BODY = np.array([int(ART["face"]["iris"][i : i + 2], 16) for i in (1, 3, 5)])  # the iris color is in art.json. The check also uses this color to recognize the iris
IRIS_DARK, IRIS_LIGHT = IRIS_BODY * 0.40, IRIS_BODY * 0.55 + 255 * 0.45
MM = 0.001 / PX  # number of pixels in 1 mm


def on_face(p, sign):
    """Place an eye line (pixels) at the right eye (sign is 1) or the left eye of the face design sheet."""
    p = np.asarray(p, float)
    return np.stack([MIDDLE + sign * (p[:, 0] - EYE_MIDDLE), p[:, 1] + TILT], -1)


def still(c):
    """An image that is 1 on the skin that does not move with the eyelids. A shadow drawn where the skin moves stretches into streaks when the eyes close."""
    eyes = sum(c.mask(on_face(np.concatenate([curve(UPPER, 60), curve(LOWER, 60)[::-1]]), sign)) for sign in (1, -1))
    far = cv2.distanceTransform((eyes < 0.5).astype(np.uint8), cv2.DIST_L2, 5) * (c.view[2] - c.view[0]) / c.w * PX
    return smoothstep(LID_REACH, LID_REACH + 0.003, far)


def hair_shadow(c):
    """Strength of the shadow that the hair casts on the face. At first it is only below the hairline. For the shadow of the bangs, fill the shape of the strand lines moved down with c.mask, and add it to shade (np.maximum)."""
    x, y = c.grid()
    turn = np.arcsin(np.clip((x - MIDDLE) * PX / np.interp(CHIN_ROW - y, (HEAD[:, 0] - CHIN) / PX, HEAD[:, 1]), -1, 1))
    shade = smoothstep(7 * MM, 3 * MM, y - row(hair.hairline(turn)))
    return shade * still(c)


def skin(size=(4096, 2560)):
    """Skin of the face."""
    # Draw the texture in the coordinates of the face design sheet, over a range that contains the width and height of the head
    half = HEAD[:, 1].max() / PX + 10
    view = MIDDLE - half, row(TOP), MIDDLE + half, row(HEAD[0, 0])
    c = Canvas(view, (3400, round(3400 * (view[3] - view[1]) / (2 * half))), SKIN)
    c.lay(hair_shadow(c), HAIR_SHADOW)
    for sign in (1, -1):  # draw the lines of the character's left eye on both sides
        c.fill(on_face(stroke(CREASE, np.interp(np.linspace(0, 1, len(CREASE)), [0, 0.4, 1], [0.1, 0.6, 0.1]) * MM), sign), SKIN_LINE)
        lower = curve(np.array(LOWER) + [0, 0.4 * MM], 40)[12:36]
        c.fill(on_face(stroke(lower, np.interp(np.linspace(0, 1, 24), [0, 0.7, 1], [0.1, 0.8, 0.3]) * MM), sign), LASH)
    # A small shade under the nose
    c.ellipse((MIDDLE, row(NOSE - 0.007)), (1.8 * MM, 0.7 * MM), SKIN_SHADE, blur=0.4 * MM)
    w, h = size
    u, v = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    y = HEAD[0, 0] + (1 - v) * (TOP - HEAD[0, 0])
    alpha = (u * 2 - 1) * ROUND
    x = np.interp(y, HEAD[:, 0], rows(HEAD[:, 0])[0]) * np.sin(alpha)
    q = c.px(np.stack([MIDDLE + x / PX, row(y)], -1))
    im = sample(c.im, q[..., 0], q[..., 1])
    # The texture is looked up by the position seen from the front, so do not project it behind the ears
    back = smoothstep(1.50, 1.56, np.abs(alpha))[..., None]
    im = im * (1 - back) + np.array(SKIN, np.float32) * back
    # From under the chin to the nape, slightly dark
    under = CHIN + 0.052 - 0.024 * smoothstep(1.7, 2.4, np.abs(alpha))
    side = (smoothstep(1.45, 1.85, np.abs(alpha)) * smoothstep(0, -0.020, y - under))[..., None]
    im = im * (1 - side) + np.array(SKIN_SHADE, np.float32) * side
    return np.round(im[..., ::-1]).clip(0, 255).astype(np.uint8)


def iris():
    """Iris. Dark edge, shade at the top, bright area at the bottom, pupil, highlight."""
    (cx, cy), (rx, ry) = IRIS, IRIS_WIDE
    c = Canvas((cx - rx, cy - ry, cx + rx, cy + ry), (1024, round(1024 * ry / rx)), IRIS_DARK)
    _, y = c.grid()
    c.ellipse((cx, cy), (rx * 0.88, ry * 0.90), IRIS_BODY, blur=rx * 0.02)
    body = c.mask(np.stack([cx + rx * 0.88 * np.cos(a := np.linspace(0, 2 * np.pi, 120)), cy + ry * 0.90 * np.sin(a)], 1))
    c.lay(body * smoothstep(cy, cy - ry * 0.7, y), IRIS_DARK, 0.7)
    c.lay(body * smoothstep(cy + ry * 0.1, cy + ry * 0.8, y), IRIS_LIGHT, 0.8)
    c.ellipse((cx, cy), (rx * 0.30, ry * 0.34), IRIS_DARK, blur=rx * 0.02)
    c.ellipse((cx - rx * 0.42, cy - ry * 0.34), (rx * 0.20, ry * 0.17), (255, 255, 255))
    return c.image()


def sclera():
    """Sclera. The lashes cast a shadow on its upper edge."""
    c = Canvas(EYE_VIEW, (640, 524), (255, 254, 254))
    edge = curve(eye_xy(UPPER), 60)
    wide = np.concatenate([[[EYE_VIEW[0], edge[0, 1]]], edge, [[EYE_VIEW[2], edge[-1, 1]]]])
    c.fill(np.concatenate([wide + [0, 0.02], wide[::-1] - [0, 0.0022]]), (214, 206, 210), blur=0.0003)
    return c.image()


def brow():
    """Eyebrows. A color close to the hair, edged with a dark line."""
    c = Canvas((0, 0, 1, 1), (32, 256), BROW_FILL)
    _, y = c.grid()
    c.lay((np.minimum(y, 1 - y) < BROW_EDGE).astype(np.float32), BROW_INK)
    return c.image()
