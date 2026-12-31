"""Textures of the clothes, and of the skin that shows outside the clothes.

Rebuild: all of this file. At first it has only plain cloth and one example of drawing in the pixel coordinates of the turnaround (the line at the hem of the shirt).
Draw patterns and seams on a Sheet in the pixel coordinates of the turnaround. Only art.json defines the scale, the ground row and the center columns, so do not write them here as numbers.
"""

import body
import numpy as np
from face_art import SKIN_LINE
from lines import ART
from mesh import Mesh, smoothstep
from paint import Canvas, stroke

K, GROUND = ART["metres_per_pixel"], ART["ground"]
MIDDLE = {"front": ART["views"]["front"]["middle"], "back": ART["views"]["back"]["middle"]}
DOTS = 2.0  # how many pixels are used to draw 1 pixel of the turnaround
SHIRT, SHIRT_LINE = (238, 238, 240), (176, 176, 186)
PANTS, SHOE = (112, 122, 142), (196, 196, 202)


class Sheet:
    """A texture in the coordinates of the turnaround, split into 2 sheets, front and back. The surface m is split into the parts that face the front and the parts that face the back, and each is projected."""

    def __init__(self, m, color):
        facing = np.cross(m.v[m.f[:, 1]] - m.v[m.f[:, 0]], m.v[m.f[:, 2]] - m.v[m.f[:, 0]])[:, 2] < 0
        # Points on the border between front and back refer to different places on the 2 sheets, so split them
        ids, f = np.unique(m.f + len(m.v) * facing[:, None], return_inverse=True)
        behind, ids = ids >= len(m.v), ids % len(m.v)
        self.sheets, uv = {}, np.zeros((len(ids), 2))
        for k, (name, sign) in enumerate((("front", 1), ("back", -1))):
            p = np.stack([MIDDLE[name] + sign * m.v[:, 0] / K, GROUND - m.v[:, 1] / K], 1)
            x0, y0, x1, y1 = view = (*(p.min(0) - 4), *(p.max(0) + 4))
            self.sheets[name] = Canvas(view, (round((x1 - x0) * DOTS), round((y1 - y0) * DOTS)), color)
            mine = behind == bool(k)
            uv[mine] = ((p[ids] - [x0, y0]) / [x1 - x0, y1 - y0] * [0.5, 1] + [0.5 * k, 0])[mine]
        self.mesh = Mesh(m.v[ids], f.reshape(-1, 3), m.n[ids], {k: x[ids] for k, x in m.a.items()} | {"uv": uv})

    def image(self):
        return np.hstack([s.image() for s in self.sheets.values()])


def shirt(m):
    """Shirt. Returns (surface, texture)."""
    s = Sheet(m, SHIRT)
    for name, c in s.sheets.items():
        y = GROUND - (body.HEM + 0.018) / K
        c.fill(stroke([(MIDDLE[name] - 0.3 / K, y), (MIDDLE[name], y), (MIDDLE[name] + 0.3 / K, y)], [1.6, 1.6, 1.6]), SHIRT_LINE)
    return s.mesh, s.image()


def nail():
    """Texture of the nails. Horizontal is the width of the nail, vertical is from the base (0) to the tip (1). Slightly pinker than the skin, with a thin line around the edge."""
    c = Canvas((0, 0, 1, 1), (128, 128), (250, 218, 210))
    u, v = c.grid()
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v) * 1.3)
    c.lay(smoothstep(0.12, 0.05, edge), SKIN_LINE, 0.55)
    return c.image()
