"""Tools for painting textures. Makes textures with smooth edges from outlines, blurs and gradients. Colors are sRGB (0 to 255)."""

import cv2
import numpy as np


class Canvas:
    """A canvas with fixed coordinates. view: the coordinates (left, top, right, bottom), size: the width and height in pixels."""

    def __init__(self, view, size, color, alpha=None):
        self.view, self.w, self.h = view, *size
        self.im = np.empty((self.h, self.w, 3), np.float32)
        self.im[:] = color
        self.alpha = None if alpha is None else np.full((self.h, self.w), alpha, np.float32)

    def px(self, p):
        x0, y0, x1, y1 = self.view
        p = np.asarray(p, float)
        return np.stack([(p[..., 0] - x0) / (x1 - x0) * self.w, (p[..., 1] - y0) / (y1 - y0) * self.h], -1)

    def region(self, loop, pad=0):
        """The range of pixels around an outline (rows, columns)."""
        q = self.px(loop)
        lo = np.maximum(np.floor(q.min(0)).astype(int) - 2 - pad, 0)
        hi = np.minimum(np.ceil(q.max(0)).astype(int) + 3 + pad, [self.w, self.h])
        return slice(lo[1], max(hi[1], lo[1])), slice(lo[0], max(hi[0], lo[0]))

    def lay(self, mask, color, strength=1.0, cut=...):
        """Lay a color over the image with the strength of mask. cut: the range (rows, columns) when it is laid over only part of the image."""
        a = (mask * strength)[..., None].astype(np.float32)
        self.im[cut] += (np.asarray(color, np.float32) - self.im[cut]) * a
        if self.alpha is not None:
            self.alpha[cut] = np.maximum(self.alpha[cut], a[..., 0])
        return self

    def mask(self, loop, cut=None):
        """An image that is 1 inside the outline. It is painted at double resolution and then reduced, to make the edges smooth."""
        rows, cols = cut or (slice(0, self.h), slice(0, self.w))
        h, w = rows.stop - rows.start, cols.stop - cols.start
        m = np.zeros((h * 2, w * 2), np.uint8)
        q = np.round((self.px(loop) - [cols.start, rows.start]) * 2 * 16).astype(np.int32)
        cv2.fillPoly(m, [q], 255, cv2.LINE_AA, 4)
        return cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255

    def fill(self, loop, color, strength=1.0, blur=0.0):
        """Paint the inside of an outline."""
        blur = blur * self.w / (self.view[2] - self.view[0])
        cut = self.region(loop, int(np.ceil(blur * 4)))
        if cut[0].stop <= cut[0].start or cut[1].stop <= cut[1].start:
            return self
        m = self.mask(loop, cut)
        if blur:
            m = cv2.GaussianBlur(m, (0, 0), blur)
        return self.lay(m, color, strength, cut)

    def grid(self):
        x0, y0, x1, y1 = self.view
        return np.meshgrid(x0 + (np.arange(self.w) + 0.5) / self.w * (x1 - x0), y0 + (np.arange(self.h) + 0.5) / self.h * (y1 - y0))

    def blob(self, center, radii, color, strength=1.0, power=2.0):
        x, y = self.grid()
        r = np.hypot((x - center[0]) / radii[0], (y - center[1]) / radii[1])
        return self.lay(np.exp(-(r**power)), color, strength)

    def ellipse(self, center, radii, color, degrees=0.0, strength=1.0, blur=0.0):
        a = np.linspace(0, 2 * np.pi, 120, endpoint=False)
        c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
        p = np.stack([radii[0] * np.cos(a), radii[1] * np.sin(a)], 1) @ np.array([[c, s], [-s, c]])
        return self.fill(p + center, color, strength, blur)

    def image(self):
        """The texture to put into glTF (in the channel order of cv2)."""
        im = np.clip(self.im, 0, 255)[..., ::-1]
        if self.alpha is not None:
            im = np.concatenate([im, np.clip(self.alpha, 0, 1)[..., None] * 255], -1)
        return np.round(im).astype(np.uint8)


def stroke(points, widths):
    """The outline of a line whose thickness changes. points: the center of the line, widths: the thickness at each point."""
    from mesh import curve, unit

    c = curve(points, 80)
    d = unit(np.gradient(c, axis=0))
    n = np.stack([-d[:, 1], d[:, 0]], 1)
    w = np.interp(np.linspace(0, 1, 80), np.linspace(0, 1, len(widths)), widths)[:, None] / 2
    return np.concatenate([c + n * w, (c - n * w)[::-1]])


def sample(image, x, y):
    return cv2.remap(image.astype(np.float32), x.astype(np.float32), y.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
