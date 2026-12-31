# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88"]
# ///
"""Measures the turnaround at each height and prints a table of the outline and skin sections. Read it to decide the cross-section tables (torso, hair, shoes and so on) and the bone positions.

Usage: ningyo run tools/sculpt/measure.py <settings JSON> [height interval mm (default 25)] [lower end m] [upper end m]
Values are in mm, and the center of the body is 0. In the front and back views the character's left is positive, and in the side views the character's front is positive. Each row lists the continuous sections from the left.
"""

import json
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from drawing import Drawing

LEAST = 0.003  # A section thinner than this counts as a faint part of a line (m)


def spans(found, sign):
    """The sections as text, turned so that the character's left or front is positive."""
    ends = sorted(sorted((a * sign * 1000, b * sign * 1000)) for a, b in found if b - a > LEAST)
    return "  ".join(f"{a:.0f} to {b:.0f}" for a, b in ends) or "—"


def main(config, step=25, low=0.0, high=None):
    drawing = Drawing(config)
    views = json.loads(Path(config).read_text())["views"]
    top = drawing.tall
    print(f"1 pixel is {drawing.k * 1000:.3f}mm. The highest point is {top * 1000:.0f}mm")
    # The direction in which the right side of the image is the character's left (front and back views) or front (side views)
    sign = {name: v["across"][0] or v["across"][2] for name, v in views.items()}
    half = {name: top * (0.40 if v["across"][0] else 0.18) for name, v in views.items()}
    print("height mm | " + " | ".join(views) + " | skin in the front view")
    for y in np.arange(float(high or top - 0.002), float(low), -float(step) / 1000):
        cells = [spans(drawing.row(name, y, half[name]), sign[name]) for name in views]
        print(f"{y * 1000:.0f} | " + " | ".join([*cells, spans(drawing.skin("front", y, half["front"]), sign["front"])]))


if __name__ == "__main__":
    main(*sys.argv[1:5])
