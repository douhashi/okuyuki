"""Measures the outline at each height from the turnaround. Used by the tools that fit the references to the design sheets (fit.py and face_fit.py)."""

import json
from pathlib import Path

import cv2
import numpy as np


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

    def skin(self, view, y, half):
        """The continuous sections of skin color at height y (m). Sections near the middle that are cut by the lines of the nose or mouth are joined."""
        mid, r = self.views[view]["middle"], round(self.ground - y / self.k)
        n = round(half / self.k)
        q = self.im[r, mid - n : mid + n].astype(int)
        out = []
        for a, b in runs(flesh(q)):
            a, b = (a - n) * self.k, (b - n) * self.k
            if out and a - out[-1][1] < 0.007 and abs(a) < 0.025:
                a = out.pop()[0]
            out.append((a, b))
        return out

    def bare(self, view, x, low, high):
        """The ratio of skin color at horizontal position x, between the heights low and high."""
        c = self.views[view]["middle"] + round(x / self.k)
        return float(flesh(self.im[round(self.ground - high / self.k) : round(self.ground - low / self.k), c].astype(int)).mean())

    def column(self, view, x, low, high):
        """The sections at horizontal position x, between the heights low and high (m)."""
        c = self.views[view]["middle"] + round(x / self.k)
        top = round(self.ground - high / self.k)
        return [((self.ground - top - b) * self.k, (self.ground - top - a) * self.k) for a, b in runs(self.mask[top : round(self.ground - low / self.k), c])]

    def row(self, view, y, half):
        """The sections at height y, within ±half of the middle (m, positive to the right)."""
        mid, r = self.views[view]["middle"], round(self.ground - y / self.k)
        n = round(half / self.k)
        return [((a - n) * self.k, (b - n) * self.k) for a, b in runs(self.mask[r, mid - n : mid + n])]
