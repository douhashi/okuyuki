"""The shape and texture of the hair.

Rebuild: all of this file. At first it has only the head inflated by 12 mm (cap) and one strand hanging at the back (back).
Read the 4 views of the design sheets and fix the hairline (hairline) and the thickness of cap, then add hair strands. How to make them is in docs/sculpting.md#hair-hairpy of the tools.
"""

from pathlib import Path

import face
import numpy as np
from mesh import lattice, smoothstep, spline, unit
from paint import Canvas
from skeleton import CENTER

COLOR, DARK = (128, 118, 122), (96, 86, 92)
TALL = face.TOP - face.CHIN  # from the chin to the top of the head
THICK = 0.012  # from the scalp to the hair surface (m)
MIDDLE = np.array([0, face.CHIN + 0.55 * TALL, -0.02])  # middle of the head


def hairline(alpha):
    """The height of the hairline in the direction alpha (the front is 0). It passes the forehead, above the ears and the nape."""
    turn = np.degrees(np.abs(alpha))
    return face.CHIN + TALL * spline([0, 40, 70, 90, 118, 140, 180], [0.76, 0.74, 0.62, 0.54, 0.50, 0.24, 0.22], turn)


def cap():
    """The hair that covers the head. At the hairline it curls into the head to close."""
    a, t = np.meshgrid(np.linspace(-np.pi, np.pi, 97), np.r_[0, 0.004, 0.012, np.linspace(0.03, 1, 44) ** 0.8])
    foot = hairline(a)
    p = face.wrap(a.ravel(), (foot + (face.TOP - foot) * t).ravel(), plain=True)
    out = spline([0, 0.004, 0.012, 0.03, 0.10, 1], [-0.004, 0.002, 0.006, 0.0085, THICK, THICK], t.ravel())
    m = lattice((p + unit(p - MIDDLE) * out[:, None]).reshape(*a.shape, 3), attrs={"uv": np.stack([(a / np.pi + 1) / 2, 0.75 * (1 - t)], -1)})
    return m if (m.n * (m.v - MIDDLE)).sum() > 0 else m.flipped()


def strand():
    """The center line of the strand at the back (from top to bottom). It comes out of the back of the head and hangs behind the back of the body."""
    v = np.load(Path(__file__).parents[1] / "reference/body.npz")["vertices"]
    near = v[np.abs(v[:, 0]) < 0.05]
    top, end = face.CHIN + 0.42 * TALL, CENTER["neck"][1] - 0.10
    ys = np.linspace(top, end, 6)
    skull = face.wrap(np.array([np.pi]), np.array([top]), plain=True)[0, 2]
    behind = [near[np.abs(near[:, 1] - y) < 0.02, 2].min() for y in ys]
    return np.stack([np.zeros(6), ys, np.r_[skull - 0.004, np.minimum(np.array(behind[1:]) - 0.040, skull - 0.020)]], 1)


def back():
    """The strand at the back. A tube that gets thinner toward the tip. along is the ratio along the center line, and swing.py uses it to divide the strand into joints."""
    t, a = np.linspace(0, 1, 40), np.linspace(0, 2 * np.pi, 33)
    core = spline(np.linspace(0, 1, 6), strand(), t)
    wide = spline([0, 0.12, 0.45, 0.85, 1], [0.012, 0.026, 0.030, 0.016, 0.0004], t)
    p = core[:, None] + wide[:, None, None] * np.stack([np.sin(a), np.zeros(33), -0.62 * np.cos(a)], 1)
    uv = np.stack(np.broadcast_arrays(a / (2 * np.pi), 0.76 + 0.23 * t[:, None]), -1)
    m = lattice(p, attrs={"uv": uv, "along": np.repeat(t[:, None], 33, 1)})
    return m if (m.n * (m.v - np.repeat(core, 33, 0))).sum() > 0 else m.flipped()


def brow_over():
    """The overlay copy of the eyebrows, drawn over the hair so that the bangs do not hide them. At first there are no bangs, so it lies just in front of the eyebrows. When you make the bangs, place it on their surface again."""
    m, moves = face.brow()
    m.v = m.v + [0, 0, 0.0003]
    return m, moves


def paint():
    """Texture of the hair. The upper three quarters are cap (its lower edge is the hairline), and the lower part is the strand. Only streaks along the flow of the hair are drawn."""
    c = Canvas((0, 0, 1, 1), (2048, 1024), COLOR)
    u, v = c.grid()
    c.lay(smoothstep(0.35, 1.0, 0.5 + 0.28 * np.sin(u * 190) + 0.22 * np.sin(u * 83 + 1.3)), DARK, 0.35)
    c.lay(np.where(v < 0.75, smoothstep(0.55, 0.75, v), smoothstep(0.88, 0.99, v)), DARK, 0.6)
    return c.image()
