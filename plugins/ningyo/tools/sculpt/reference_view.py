# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Makes images for checking by eye how good the character references (the body and head references) are. Look at them before starting the modeling.

Usage: ningyo run tools/sculpt/reference_view.py <settings JSON> <body reference.npz> <head reference.npz> <output.png>
<output>.png: the outlines of the body reference (red) and the head reference (blue) over the 4 views of the design sheet.
<output>-around.png: the body and the head from directions that are not in the design sheets. <output>-expressions.png: the head with each expression.
"""

import sys
from pathlib import Path

import cv2
import numpy as np

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from compare import REFERENCE, axes, portrait, shade
from drawing import Drawing

HALF = 2  # how much the design sheet is reduced


def rim(z):
    mask = np.isfinite(z).astype(np.uint8)
    return mask.astype(bool) & ~cv2.erode(mask, np.ones((3, 3), np.uint8)).astype(bool)


def main(config, body, head, out):
    drawing, out = Drawing(config), Path(out)
    z, reference = np.load(body), np.load(head)
    names = [str(n) for n in z["joint_names"]]
    v, f = z["vertices"].astype(float), z["triangles"]
    f = f[(z["weights"][:, names.index("head")] < 0.02)[f].all(1)]  # the human head is not used
    skull = [(reference[f"{k}/v"].astype(float), reference[f"{k}/f"]) for k in ("skin", "back_of_head")]

    # The direction of a design sheet view comes from the direction toward the viewer (toward)
    scale, sheets = 1 / drawing.k / HALF, []
    top = drawing.tall + 0.10
    for name, view in drawing.views.items():
        turn = np.degrees(np.arctan2(view["toward"][0], view["toward"][2]))
        half = drawing.tall * (0.44 if view["across"][0] else 0.15)
        w, h = round(2 * half * scale), round((top + 0.03) * scale)
        x0, y0 = round(view["middle"]) - round(half / drawing.k), round(drawing.ground) - round(top / drawing.k)
        im = np.full((h * HALF, w * HALF, 3), 240, np.uint8)
        rows, cols = (np.arange(n * HALF) + a for n, a in ((h, y0), (w, x0)))
        ok_r, ok_c = (rows >= 0) & (rows < drawing.im.shape[0]), (cols >= 0) & (cols < drawing.im.shape[1])
        im[np.ix_(ok_r, ok_c)] = drawing.alone(name)[np.ix_(rows[ok_r], cols[ok_c])]
        im = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
        box = (-half, top, half, top - h / scale)
        im[rim(np.max([shade(a, b, (turn, 0), box, scale)[1] for a, b in skull], axis=0))[:h, :w]] = (220, 120, 40)
        im[rim(shade(v, f, (turn, 0), box, scale)[1])[:h, :w]] = (50, 50, 230)
        sheets.append(im)
    cv2.imwrite(str(out), np.hstack(sheets))

    chin = drawing.face["chin"]
    look = lambda e=None: [(reference[f"{k}/v"].astype(float) + (reference[f"{k}/{e}"] if f"{k}/{e}" in reference else 0), reference[f"{k}/f"], c) for k, c in REFERENCE.items() if f"{k}/v" in reference]
    bodies, tall = [], v[f].reshape(-1, 3)[:, 1].max()
    for turn in range(0, 360, 45):
        half = np.abs(v[f].reshape(-1, 3) @ axes(turn)[0]).max() + 0.02  # wide enough to include the fingertips
        frame, depth = shade(v, f, (turn, 0), (-half, tall + 0.04, half, -0.02), 390, (215, 222, 240))
        bodies.append(np.where(np.isfinite(depth)[..., None], frame, 255).astype(np.uint8))
    heads = np.hstack([portrait(look(), t, chin, 1160) for t in [(a, 0) for a in (0, 45, 90, 180)] + [(0, 30), (0, -30), (45, 30), (45, -30)]])
    bodies = np.hstack(bodies)
    wide = max(heads.shape[1], bodies.shape[1])
    pad = lambda im: cv2.copyMakeBorder(im, 0, 0, 0, wide - im.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255))
    cv2.imwrite(str(out.with_stem(out.stem + "-around")), np.vstack([pad(bodies), pad(heads)]))
    moves = [k.split("/")[1] for k in reference if k.startswith("skin/") and k.split("/")[1] not in ("v", "f", "raw")]
    cv2.imwrite(str(out.with_stem(out.stem + "-expressions")), np.hstack([np.vstack([portrait(look(e), (a, 0), chin, 700) for a in (0, 45, 90)]) for e in moves]))


if __name__ == "__main__":
    main(*sys.argv[1:5])
