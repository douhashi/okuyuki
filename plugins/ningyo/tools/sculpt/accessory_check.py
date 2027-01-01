# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Compares removable accessories with their samples, for each view. Reports the overlap of the shapes, the outline, the colors and the pattern differences as numbers and an image.

Usage: ningyo run tools/sculpt/accessory_check.py <model.vrm> <settings JSON> <result.json> <comparison image.png>
In accessories of the settings, write the frame, scale and direction of the sample for each accessory node (the items are described in docs/pipeline.md#settings-in-artjson).
The scale comes from the settings, so a difference in size shows directly in the overlap. Only the position is moved, to where the overlap is largest. It does not check where on the body the accessory is attached.
The outline drawn in the sample is part of the shape, but the outline of the model is not drawn. The thinner a view is, the lower its overlap comes out (about 10% lower for a thickness of 3mm).
If an accessory has no sample, it exits with 1. It does the same when a value is outside the limits (accessories in limits.json). For each view, the image shows the sample, the model and the color difference side by side.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from places import pull
from quality import Glb, judge, lab, limits, outline, paint

FINE = 20000  # resolution of the images to compare (pixels per m). 0.05mm
EDGE = 0.0006  # within this distance inside the outline (m), colors are not compared, because differences in line thickness show there
BLUR = 0.0004  # width of the blur applied before comparing colors (m), so that very small offsets of thin lines are ignored


class Only:
    """Only the chosen materials of one accessory in the VRM."""

    def __init__(self, glb, node, materials):
        self.glb, self.node, self.materials, self.colored = glb, node, materials, glb.colored

    def parts(self):
        return (p for p in self.glb.parts() if p[0] == self.node and (not self.materials or p[1] in self.materials))


def drawn(sheet, ground, view):
    """One frame of the sample, as an image at the comparison resolution and the shape cut out from the background."""
    x0, y0, x1, y1 = view["box"]
    k = view["metres_per_pixel"] * FINE
    im = cv2.resize(sheet[y0:y1, x0:x1], None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    return im, np.linalg.norm(lab(im) - lab(ground[None, None]), axis=2) > 5


def made(part, view, mask, ground):
    """The image and shape of the model, moved to where it overlaps the sample most."""
    across, up = (np.array(view[k], float) / np.linalg.norm(view[k]) for k in ("across", "up"))
    assert abs(across @ up) < 1e-3, "across and up are not at a right angle"
    toward = np.cross(across, up)
    v = np.concatenate([p[2] for p in part.parts()])
    h, w = mask.shape
    lo, hi = (np.array([f(v @ across), f(v @ up)]) for f in (np.min, np.max))
    # Draw with a margin as large as the sample frame, and look for the place where the shapes overlap most
    box = (lo[0] - w / FINE, hi[1] + h / FINE, hi[0] + w / FINE, lo[1] - h / FINE)
    im, body = paint(part, across, up, toward, box, FINE, back=ground)
    score = cv2.matchTemplate(body.astype(np.float32), mask.astype(np.float32) * 2 - 1, cv2.TM_CCORR)
    x, y = cv2.minMaxLoc(score)[3]
    return im[y : y + h, x : x + w], body[y : y + h, x : x + w]


def compare(a, mask, b, body):
    """The differences between sample a and model b. Also returns the color difference image."""
    values = {"overlap": (mask & body).sum() / (mask | body).sum()}
    values["outline error (mean mm)"], values["outline error (95% mm)"] = outline(mask, body, 1000 / FINE)
    n = round(EDGE * FINE)
    inside = cv2.erode((mask & body).astype(np.uint8), np.ones((2 * n + 1, 2 * n + 1), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)
    far = np.linalg.norm(np.subtract(*(lab(cv2.GaussianBlur(q, (0, 0), BLUR * FINE)) for q in (a, b))), axis=2)
    values["color difference (median ΔE)"] = float(np.median(far[inside]))
    values["mismatched pattern area ratio"] = float((far[inside] > 25).mean())
    return values, np.where(inside, far, 0)


def main(model, config, result, picture):
    config = Path(config)
    art, glb = json.loads(config.read_text()), Glb(model)
    accessories = art.get("accessories", {})
    nodes = sorted({p[0] for p in glb.parts() if p[0].startswith("Accessory")})
    bad = False
    for node in sorted(set(nodes) ^ set(accessories)):
        bad = True
        print(f"✗ {node}: " + ("its sample is not in accessories of the settings" if node in nodes else "it is not in the model"))
    values, rows = {}, []
    for node in (n for n in nodes if n in accessories):
        sheet = cv2.imread(str(config.parent / accessories[node]["image"]))
        assert sheet is not None, f"missing sample: {accessories[node]['image']} ({pull(config.parent / accessories[node]['image'], 'make the accessory sample')})"
        ground = np.median(sheet.reshape(-1, 3), 0).astype(np.uint8)  # the plain background covers the largest area
        for name, view in accessories[node]["views"].items():
            a, mask = drawn(sheet, ground, view)
            b, body = made(Only(glb, node, view.get("only")), view, mask, ground)
            got, far = compare(a, mask, b, body)
            values |= {f"{node} / {name} / {k}": float(v) for k, v in got.items()}
            b = np.where(body[..., None], b, ground)
            heat = cv2.applyColorMap((far * 5).clip(0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
            cells = [a, b, heat]
            k = 420 / max(a.shape[:2])
            rows.append(np.hstack([cv2.copyMakeBorder(c := cv2.resize(q, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), 0, 430 - c.shape[0], 0, 430 - c.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)) for q in cells]))
    Path(result).write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n")
    if rows:
        rows += [np.full_like(rows[0], 255)] * (len(rows) % 2)
        half = len(rows) // 2
        cv2.imwrite(picture, np.hstack([np.vstack(rows[:half]), np.vstack(rows[half:])]) if half else rows[0])
    elif not nodes:
        print("this model has no accessories")
    print("accessories")
    return judge(values, limits("accessories", art)) or bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
