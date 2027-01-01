"""Measures the outline at each height from the turnaround. Used by the tools that fit the references to the design sheets (fit.py and face_fit.py)."""

import json
from pathlib import Path

import cv2
import numpy as np

# How the outline of the face is followed upward (m)
TRACE = 0.006  # the length of the outline that foretells its next point
SLIP = 0.002  # how far an end may be from the foretold point and still be the outline
PATCH = 0.002  # a section thinner than this is the blur of a line, not skin


def runs(line):
    """The continuous sections in a row of pixels, as [(start, end)]."""
    d = np.diff(np.r_[0, line.astype(int), 0])
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def flesh(q):
    """Where a row of pixels (BGR) has the color of skin."""
    return (q[:, 2] - q[:, 0] > 20) & (q[:, 2] > 170)


class Drawing:
    """Measures the outline at each height from the turnaround."""

    def __init__(self, config):
        art = json.loads(Path(config).read_text())
        self.im = cv2.imread(str(Path(config).parent / art["image"]))
        self.k, self.ground, self.views = art["metres_per_pixel"], art["ground"], art["views"]
        self.face = art["body"]["face"]["marks"]
        self.back = np.median(self.im[5:40, 5:200].reshape(-1, 3), 0)
        m = (np.abs(self.im.astype(int) - self.back).sum(2) > 40).astype(np.uint8)
        shapes, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        self.mask = cv2.drawContours(np.zeros_like(m), [c for c in shapes if cv2.contourArea(c) > 400], -1, 1, -1).astype(bool)
        self.tall = (self.ground - np.flatnonzero(self.mask.any(1))[0]) * self.k  # height including the hair

    def alone(self, view):
        """The image with the figures of the other views painted over in the background color. Only the figure of this view remains, even where hair or a hand reaches into the next frame."""
        _, shapes, _, centers = cv2.connectedComponentsWithStats(self.mask.astype(np.uint8))
        names = list(self.views)
        middles = np.array([v["middle"] for v in self.views.values()])
        owner = np.abs(centers[:, :1] - middles).argmin(1)  # Pieces that appear cut off, such as hair tips, also count as part of the nearest figure
        mine = self.mask & (owner[shapes] == names.index(view))
        # Remove the blur at the edges too
        others = cv2.dilate((self.mask & ~mine).astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
        im = self.im.copy()
        im[others & ~mine] = self.back
        return im

    def span(self, view, y, half):
        """The pixels at height y, within ±half of the middle, as an index of the image, and the position of the middle counted from their left end. The middle may be between two pixels."""
        middle, n = self.views[view]["middle"], round(half / self.k)
        mid = round(middle)
        return (round(self.ground - y / self.k), slice(mid - n, mid + n)), n + middle - mid

    def skin(self, view, y, half):
        """The continuous sections of skin color at height y (m). Sections near the middle that are cut by the lines of the nose or mouth are joined."""
        at, zero = self.span(view, y, half)
        out = []
        for a, b in runs(flesh(self.im[at].astype(int))):
            a, b = (a - zero) * self.k, (b - zero) * self.k
            if out and a - out[-1][1] < 0.007 and abs(a) < 0.025:
                a = out.pop()[0]
            out.append((a, b))
        return out

    def face_width(self, ys, start):
        """Half the width of the face in the front view at the heights ys (m, from low to high), with the skin beyond a line of hair that ends in the cheek. NaN where the middle is not skin.

        The outline is followed upward from the height start, one row of pixels at a time and each side by itself. Only where the middle section ends clearly inside the line that the outline drew so far does it look for a section that ends on that line. So an ear or a hand beside the outline is not included, and where hair hides the outline itself, the width is that of the middle section.
        """
        at = [round(self.ground - y / self.k) for y in ys]
        past, wide = {-1: [], 1: []}, {}
        for row in range(round(self.ground - start / self.k), at[-1] - 1, -1):
            y = (self.ground - row) * self.k
            found = self.skin("front", y, 0.10)
            middle = next((q for q in found if q[0] < 0 < q[1]), None)
            if middle:
                wide[row] = sum(self.outer(side, y, middle, found, line) for side, line in past.items()) / 2
        return np.array([wide.get(row, np.nan) for row in at])

    @staticmethod
    def outer(side, y, middle, found, line):
        """How far the face reaches to one side (-1 or 1) at height y. line has the outline below it, as [(height, end)], and the new point is added to it."""
        far = lambda q: max(side * q[0], side * q[1])
        end, near = far(middle), [p for p in line if y - p[0] < TRACE]
        if len(near) >= 4:
            goal = np.polyval(np.polyfit(*np.transpose(near), 1), y)
            if end > goal + SLIP:
                line.clear()  # from here the jaw is wider than the neck
            elif end < goal - SLIP:
                best = min((far(q) for q in found if q[1] - q[0] > PATCH), key=lambda e: abs(e - goal), default=end)
                if abs(best - goal) > SLIP:
                    return end  # the outline is hidden here, so it does not foretell the next point
                end = best
        line.append((y, end))
        return end

    def bare(self, view, x, low, high):
        """The ratio of skin color at horizontal position x, between the heights low and high."""
        c = round(self.views[view]["middle"]) + round(x / self.k)
        return float(flesh(self.im[round(self.ground - high / self.k) : round(self.ground - low / self.k), c].astype(int)).mean())

    def column(self, view, x, low, high):
        """The sections at horizontal position x, between the heights low and high (m)."""
        c = round(self.views[view]["middle"]) + round(x / self.k)
        top = round(self.ground - high / self.k)
        return [((self.ground - top - b) * self.k, (self.ground - top - a) * self.k) for a, b in runs(self.mask[top : round(self.ground - low / self.k), c])]

    def row(self, view, y, half):
        """The sections at height y, within ±half of the middle (m, positive to the right)."""
        at, zero = self.span(view, y, half)
        return [((a - zero) * self.k, (b - zero) * self.k) for a, b in runs(self.mask[at])]
