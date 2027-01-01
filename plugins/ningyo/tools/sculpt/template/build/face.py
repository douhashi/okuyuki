"""The surfaces of the parts of the face (skin, lashes, eyebrows, mouth, eyes, ears), and their movement for each expression.

Change only values: the table "Thickness and ears" below. The head shape is read from the reference (reference/head.npz) at each height, and the lines and expressions are in lines.py, so normally you do not fix anything here.
Rebuild: the lashes (lash). At first they are only a band along the edge, without flicked tips. Add them to match the shape in the face design sheet.
Do not touch (computed): everything else. Every part moves by "moving the position seen from the front (x, y) and placing it on the surface of the head again", so the surfaces do not float off the face when the eyes close or the mouth opens.
"""

from pathlib import Path

import face_table
import numpy as np
import triangle
from lines import BROW, CHIN, CHIN_ROW, EYE, FACES, IRIS, IRIS_WIDE, LIP, LOWER, MIDDLE, MOUTH, NOSE, PX, REFERENCE, UPPER, eye_xy, mouth_xy
from mesh import Mesh, curve, lattice, merge, mirrored, smoothstep, spline, unit
from scipy import sparse
from scipy.interpolate import RectBivariateSpline
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
from skeleton import BALL

# --- Thickness and ears ----------------------------------------------------------------
LASH_WIDE = 0.0024  # thickness of the band of the upper lashes (m)
BROW_WIDE = np.array([0.14, 1.7, 2.1, 2.1, 1.9, 1.7, 1.4, 1.0, 0.7, 0.35, 0.14]) * 1e-3  # thickness of the eyebrow (from the side of the inner corner of the eye. m)
BROW_EDGE = 0.15  # thickness of the edging of the eyebrow (ratio to the thickness of the eyebrow)
BALL_R = 0.080  # radius of the sphere that the iris slides on (m). Its center is the eye bone (BALL in skeleton.py)
WHITE = 0.0006  # depth from the iris to the sclera
LID_ROOM = 0.0006  # how far in front of the sphere of the iris the eyelid stays in the expressions that move it (m)
LID_BLEND = 0.0013  # how close to that limit the eyelid starts to give way, so that no crease shows there (m)
LID_REACH = 0.024  # how far from the edge of the eye the skin moves with the eyelids (m)
AHEAD = 1e-6  # margin for counting a point as in front of the widest part of the head (m). Without it, points placed exactly on the border switch sides because rounding errors differ between CPUs
GAZE = 6.75, 4.5  # how far the eye bone turns at the gaze limits (degrees, left-right and up-down)
# The outline of the ear (position front to back, and height relative to the eyes. m). From the top of the front of its base, around the top and back, to the earlobe
EAR = np.array([(-0.0215, -0.005), (-0.0235, 0.003), (-0.0290, 0.0105), (-0.0370, 0.0142), (-0.0455, 0.0128), (-0.0525, 0.006), (-0.0572, -0.005), (-0.0580, -0.0145), (-0.0545, -0.024), (-0.0480, -0.0318), (-0.0400, -0.0368), (-0.0320, -0.0392), (-0.0250, -0.0388), (-0.0212, -0.034), (-0.0205, -0.0245), (-0.0208, -0.0145)]) + [0, EYE]
EAR_MIDDLE = np.array([-0.0345, EYE - 0.0135])

# --- Head shape ------------------------------------------------------------------
# HEAD: the half width and the center line of the back, at each height. FRONT: the depth every 15 degrees from the front, at each height. The fine bumps of the nose and lips are added separately
HEAD, FRONT = face_table.closed(Path(__file__).with_name("art.json"), REFERENCE)
TOP = HEAD[-1, 0]
CAP, CAP_LONG = TOP - 0.0060, 0.0270  # where the narrowing at the top of the head starts, and the length along the surface from there to the top
ROUND = np.pi  # the range of directions the skin covers. The left and right meet at the very back and close the ring
TURN = np.radians(face_table.TURN)


class Depth:
    """Looks up the table FRONT by the height y and the direction turn (the front is 0)."""

    CROWN = CHIN + 0.72 * (TOP - CHIN)  # above this, the head narrows suddenly to one point. A cubic surface would overshoot and flip, so use a curve that does not overshoot

    def __init__(self):
        low = FRONT[FRONT[:, 0] < self.CROWN + 0.010]
        self.turn = np.r_[-TURN[:0:-1], TURN]
        both = lambda t: np.concatenate([t[:, :1:-1], t[:, 1:]], 1)
        self.face = RectBivariateSpline(low[:, 0], self.turn, both(low), s=0)
        ys = TOP - (TOP - self.CROWN) * np.linspace(1, 0, 60) ** 2
        self.crown = RectBivariateSpline(ys, self.turn, spline(FRONT[:, 0], both(FRONT), ys), kx=1, s=0)

    def ev(self, y, turn):
        return np.where(np.asarray(y) < self.CROWN, self.face.ev(y, turn), self.crown.ev(y, turn))


DEPTH = Depth()


def rows(y):
    """At each height: the half width, the depth of the widest part, and the center line of the back."""
    y = np.clip(y, HEAD[0, 0], TOP)
    a, zb = spline(HEAD[:, 0], HEAD[:, 1:], y).T
    return a, DEPTH.ev(y, np.full(np.shape(y), np.pi / 2)), zb


def nose(x, y):
    """The bump of the nose. 1.3 cm toward the front. No nostril wings. It gets wider toward the bottom."""
    y = np.clip(y - NOSE, -0.024, 0.022)
    height = spline([-0.024, -0.018, -0.014, -0.010, -0.006, -0.002, 0.002, 0.006, 0.010, 0.015, 0.022], [0, 0.0006, 0.0035, 0.0072, 0.0104, 0.0127, 0.0125, 0.0080, 0.0036, 0.0008, 0], y)
    width = spline([-0.024, -0.014, -0.008, 0, 0.005, 0.022], [0.0075, 0.0072, 0.0063, 0.0045, 0.0052, 0.0060], y)
    return height * np.exp(-((np.abs(x) / width) ** 1.6))


def lips(x, y):
    """The slight relief of the upper lip, the line where the lips meet, and the lower lip."""
    w, y = np.exp(-((x / 0.013) ** 2)), y - LIP
    return w * (0.0004 * np.exp(-(((y - 0.0060) / 0.0028) ** 2)) - 0.0009 * np.exp(-(((y - 0.0011) / 0.0016) ** 2)) + 0.0007 * np.exp(-(((y + 0.0035) / 0.0030) ** 2)))


def front(x, y):
    """The depth of a point seen from the front."""
    return DEPTH.ev(np.clip(y, HEAD[0, 0], TOP), angle(x, y)) + nose(x, y) + lips(x, y)


def wrap(alpha, y, plain=False):
    """A point on the surface of the head from the direction alpha (the front is 0, the character's left is positive) and the height. plain: without the nose and lips."""
    a, z0, zb = rows(y)
    x = a * np.sin(alpha)
    z = np.where(np.cos(alpha) >= 0, DEPTH.ev(np.clip(y, HEAD[0, 0], TOP), np.clip(alpha, -np.pi / 2, np.pi / 2)), z0 - (z0 - zb) * np.abs(np.cos(alpha)))
    if not plain:
        z = z + np.where(np.cos(alpha) >= 0, nose(x, y) + lips(x, y), 0)
    return np.stack([x, y, z], -1)


def skin_normals(alpha, y, e=1.2e-3):
    """The normals of the surface. They are computed from the head surface itself, so they do not depend on how the triangles are cut."""
    du = wrap(alpha + e / 0.07, y, plain=True) - wrap(alpha - e / 0.07, y, plain=True)
    dv = wrap(alpha, np.minimum(y + e, TOP), plain=True) - wrap(alpha, np.maximum(y - e, HEAD[0, 0]), plain=True)
    n = unit(np.cross(du, dv))
    # If the shade at the front splits at the bridge of the nose, the face looks scary. To prevent that, treat the skin more as one plane that faces forward and up, the more it faces the front
    k = 0.75 * smoothstep(0.1, 0.8, n[:, 2])[:, None]
    n = unit(n * (1 - k) + k * np.array([0, 0.25, 0.97]))
    # At the nape, move toward the same horizontal direction as the neck, so that it looks continuous with the surface of the neck
    k = (smoothstep(CHIN + 0.065, CHIN + 0.04, y) * smoothstep(2.2, 2.7, np.abs(alpha)))[:, None]
    n = unit(n * (1 - k) + k * np.stack([np.sin(alpha), np.zeros(len(y)), np.cos(alpha)], 1))
    # The top of the head and the chin tip narrow to one point. Give them one direction, so that the outline goes all the way around the tip without breaks
    for end, inner, way in ((TOP, TOP - 0.0012, 1.0), (HEAD[0, 0], HEAD[0, 0] + 0.0012, -1.0)):
        k = smoothstep(inner, end, y)[:, None]
        n = unit(n * (1 - k) + k * np.array([0, way, 0]))
    return n


def angle(x, y):
    return np.arcsin(np.clip(x / rows(y)[0], -1, 1))


CREASE = [tuple(p) for p in np.array(UPPER[2:-3]) - [0, 0.0078 / PX]]  # the line of the eyelid crease. 8 mm above the edge of the eyelid


def iris_center():
    return eye_xy(IRIS)


# --- Expressions --------------------------------------------------------------------


def fold(points, t):
    """The point at the ratio t on the edge line."""
    p = curve(eye_xy(points), 400)
    s = np.linspace(0, 1, 400)
    return np.stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], -1)


class Lid:
    """The movement of the edge of an eyelid. The ratio t along the edge matches the neutral line with the line of the expression."""

    def __init__(self, base):
        self.p = curve(eye_xy(base), 400)
        self.t = np.linspace(0, 1, 400)
        order = np.maximum.accumulate(self.p[:, 0] + np.arange(400) * 1e-9)
        self.x = order

    def at(self, x):
        t = np.interp(x, self.x, self.t)
        return t, np.stack([np.interp(t, self.t, self.p[:, k]) for k in (0, 1)], -1)

    def shift(self, points, x):
        t, p = self.at(x)
        return fold(points, t) - p

    def eased(self, points, x):
        """The movement of the skin away from the edge. Takes the average over 1.4 cm to the left and right, so that it does not change suddenly at the inner and outer corners of the eye."""
        return np.mean([self.shift(points, np.clip(x + d, self.x[0] + 0.004, self.x[-1] - 0.004)) for d in np.linspace(-0.014, 0.014, 11)], 0)


UP, LOW = Lid(UPPER), Lid(LOWER)


def smile(s, how):
    """The edges of the mouth. s is -1 to 1 (from the character's right mouth corner to the left one). Returns the upper and lower edges."""
    half, corner, top, bottom, power = how
    q = np.sqrt if power == 2 else (lambda v: v)
    k = q(np.maximum(1 - np.abs(s) ** (2.2 if power == 2 else 2 * power), 0))
    x = MIDDLE + half * s
    return mouth_xy(np.stack([x, corner + (top - corner) * k], -1)), mouth_xy(np.stack([x, corner + (bottom - corner) * k], -1))


CHEEK = iris_center()[1] - 0.034  # height of the place that bulges in a smile
REST = (*MOUTH, MOUTH[2], 1.3)


def hinge(y, z):
    """How the drop of the jaw is distributed. It is larger the farther a point is from the hinge in front of the ear. The outer surface and the underside of the jaw use the same formula, so that no step appears at the border."""
    return smoothstep(CHIN + 0.0433, CHIN + 0.0033, y) * smoothstep(-0.035, 0.045, z)


def moved(p, how, side=None):
    """Move the points p (x, y) seen from the front to their positions in the expression how. side: above (1) or below (-1) the line of the mouth. With None, it is decided by the position."""
    out = np.zeros((len(p), 2))
    x, y = np.abs(p[:, 0]), p[:, 1]
    sign = np.where(p[:, 0] < 0, -1.0, 1.0)
    # Cheeks: in the smile of the reference (GNM), the cheeks move about 0.8 times as much as the mouth corners, upward, and also outward by 70% of that
    if "cheek" in how:
        w = np.exp(-(((x - 0.034) / 0.017) ** 2) - ((y - CHEEK) / 0.014) ** 2)
        out += how["cheek"] * w[:, None] * np.stack([sign * 0.4, np.ones(len(p))], 1)
    if "mouth" in how or "jaw" in how:
        half = MOUTH[0] * PX
        s = np.clip(p[:, 0] / half, -1, 1)
        rest, _ = smile(s, REST)
        top, bottom = smile(s, how.get("mouth", REST))
        lower = (y < rest[:, 1]) if side is None else np.full(len(p), side < 0)
        out_x = np.maximum(0, x - half)
        d = np.hypot((y - rest[:, 1]) / np.where(lower, 0.030, 0.017), out_x / 0.016)
        w = 1 - smoothstep(0, 1, d)
        out += np.where(lower[:, None], bottom - rest, top - rest) * w[:, None]
        # Jaw: the whole lower face drops by the amount the mouth opens
        drop = how.get("jaw", 0) * hinge(y, front(x, y))
        low = np.minimum(0, bottom[:, 1] - rest[:, 1]) * w * lower
        out[:, 1] += np.minimum(0, -drop - low)
    return p + out


def shut(how):
    return "lid" in how and how["lid"] is how.get("low")


def opens(how):
    """Whether the expression opens the mouth."""
    return how.get("mouth", REST)[4] == 2


def ball(x, y):
    """The depth of the sphere that the iris slides on."""
    return BALL[2] + np.sqrt(BALL_R**2 - (x - BALL[0]) ** 2 - (y - BALL[1]) ** 2)


def swell(q, how):
    """How far the expression itself brings the moved points q forward or back."""
    z = np.zeros(len(q))
    if "pucker" in how:
        z += how["pucker"] * np.exp(-((q[:, 0] / 0.012) ** 2) - ((q[:, 1] - LIP) / 0.010) ** 2)
    if "cheek" in how:
        z += 0.35 * how["cheek"] * np.exp(-(((np.abs(q[:, 0]) - 0.036) / 0.015) ** 2) - ((q[:, 1] - CHEEK - 0.002) / 0.012) ** 2)
    if shut(how):
        # A closed eyelid swells forward to make room for the roundness of the iris behind it
        c = iris_center()
        z += 0.0012 * np.exp(-(((np.abs(q[:, 0]) - c[0]) / 0.014) ** 2) - ((q[:, 1] - c[1] + 0.004) / 0.012) ** 2)
    return z


def push(q, how):
    """How far the moved points q come forward or go back. Where the iris can come behind an eyelid, the eyelid stays in front of its sphere, also when the sphere is moved forward."""
    z = swell(q, how)
    if "lid" not in how:
        return z
    c = iris_center()
    d = np.stack([np.abs(q[:, 0]), q[:, 1]], 1) - c
    far = np.hypot(*(d / (np.array(IRIS_WIDE) * PX + BALL_R * np.sin(np.radians(GAZE)))).T)  # 1 is the farthest place the iris reaches at the gaze limits
    at = c + d / np.maximum(far, 1)[:, None]  # outside that range, continue the value of its edge and let it fade out
    short = ball(*at.T) + LID_ROOM - front(*at.T) - swell(at, how)
    return z + (np.maximum(short, 0) + np.maximum(LID_BLEND - np.abs(short), 0) ** 2 / (4 * LID_BLEND)) * smoothstep(1.9, 1.0, far)


def depth(q, how):
    """The depth of the moved points. Where the jaw has dropped, the surface from the height before the drop moves along."""
    y = q[:, 1]
    if how.get("jaw"):
        y = y + how["jaw"] * hinge(y, front(np.abs(q[:, 0]), y))
    return front(q[:, 0], y)


# --- Making the surfaces ----------------------------------------------------------------


def dots(step, lo, hi):
    """Points in a hexagonal pattern."""
    ys = np.arange(lo[1], hi[1], step * 0.866)
    return np.concatenate([np.stack([np.arange(lo[0] + (i % 2) * step / 2, hi[0], step), np.full(len(np.arange(lo[0] + (i % 2) * step / 2, hi[0], step)), y)], 1) for i, y in enumerate(ys)])


def inside(p, loop):
    x, y = p[:, 0], p[:, 1]
    a, b = loop, np.roll(loop, -1, 0)
    hit = np.zeros(len(p), bool)
    for (x0, y0), (x1, y1) in zip(a, b):
        hit ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / ((y1 - y0) or 1e-12) + x0)
    return hit


def upward(q, tri):
    """Order the triangles in the plane so that their front side faces the viewer."""
    a, b = q[tri[:, 1]] - q[tri[:, 0]], q[tri[:, 2]] - q[tri[:, 0]]
    return np.where((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])[:, None] > 0, tri, tri[:, ::-1])


def near(p, loop):
    return cKDTree(loop).query(p)[0]


def skin():
    """The skin of the face and head. The eyes and the mouth are cut open exactly along the edge lines."""
    eye = np.concatenate([fold(UPPER, np.linspace(0, 1, 44)), fold(LOWER, np.linspace(1, 0, 40))[1:-1]])
    s = np.sin(np.linspace(-1, 1, 41) * np.pi / 2)
    line, _ = smile(s, REST)
    gap = 4e-5 * (1 - s**4)[:, None] * [0, 1]
    slit = np.concatenate([line + gap, (line - gap)[-2:0:-1]])
    loops = [eye, (eye * [-1, 1])[::-1], slit]
    # Place points finely in the plane (x, y), and coarsely from the ears back in the plane of direction and height. Then cut them into triangles as one surface without seams
    flat = lambda p: np.stack([angle(p[:, 0], p[:, 1]) * 0.07, p[:, 1]], 1)
    fine = dots(0.0014, (-0.070, CHIN + 0.0020), (0.070, CHIN + 0.139))
    d = np.min([near(fine, loop) for loop in loops], 0)
    fine = fine[(np.abs(fine[:, 0]) < rows(fine[:, 1])[0] * 0.93) & (d > 0.0007)]
    d = np.min([near(fine, loop) for loop in loops], 0)
    rough = (np.round(fine[:, 1] / 0.0014 / 0.866).astype(int) % 2 == 0) & (np.arange(len(fine)) % 2 == 0)
    fine = fine[(d < 0.0095) | rough]
    fine = fine[~np.any([inside(fine, loop) for loop in loops], 0)]
    # Line up points in vertical rows on the bridge of the nose. Without a point at the nose tip, the tip is cut off and the profile is dented
    ridge = np.stack(np.meshgrid([-0.0030, -0.0015, 0, 0.0015, 0.0030], NOSE + 0.0014 * np.arange(-9, 9)), -1).reshape(-1, 2)
    fine = np.concatenate([fine[near(fine, ridge) > 0.0012], ridge])
    wide = 0.07 * ROUND
    back = dots(0.0045, (-wide + 0.002, HEAD[0, 0] + 0.0026), (wide - 0.002, CAP - 0.0015))
    # Many triangles gather in the narrow space at the chin tip, so place the points on a grid with even directions and heights. If they are placed irregularly, the outline behind thin triangles shows as black scraps
    chin = HEAD[0, 0] + 0.0320 * np.linspace(0, 1, 33) ** 1.2
    fine, back = fine[fine[:, 1] > chin[-1] + 0.0008], back[back[:, 1] > chin[-1] + 0.0020]
    grid = np.stack(np.meshgrid(np.linspace(-wide, wide, 97), chin), -1).reshape(-1, 2)
    f = flat(fine)
    back = back[near(back, f) > 0.0034]
    back = back[~np.any([inside(back, flat(loop)) for loop in loops], 0)]
    back = back[np.min([near(back, flat(loop)) for loop in loops], 0) > 0.002]
    sides = np.linspace(chin[-1], CAP, 50)[1:-1]
    # Measured by height, the top of the head narrows suddenly. Place the rings by the length along the surface instead, so that no thin triangles are made
    crown = np.stack(np.meshgrid(np.linspace(-wide, wide, 61), CAP + CAP_LONG * np.linspace(0, 1, 7)), -1).reshape(-1, 2)
    frame = np.concatenate([grid, crown] + [np.stack([np.full(48, x), sides], 1) for x in (-wide, wide)])
    points, segments = [], []
    at = 0
    for loop in loops:
        n = len(loop)
        points.append(flat(loop))
        segments.append(np.stack([np.arange(n), (np.arange(n) + 1) % n], 1) + at)
        at += n
    points = np.concatenate([*points, f, back, frame])
    out = triangle.triangulate({"vertices": points, "segments": np.concatenate(segments)}, "pc")
    q, tri = out["vertices"], out["triangles"]
    assert len(q) == len(points), "extra points were added"
    middle = q[tri].mean(1)
    tri = tri[~np.any([inside(middle, flat(loop)) for loop in loops], 0)]
    # Above and below the edge of the mouth
    side = np.zeros(len(q))
    k = len(eye) * 2
    side[k + 1 : k + 40] = 1
    side[k + 41 : k + 80] = -1
    alpha, y = q[:, 0] / 0.07, np.where(q[:, 1] > CAP, TOP - (TOP - CAP) * (1 - (q[:, 1] - CAP) / CAP_LONG) ** 2, q[:, 1])
    v = wrap(alpha, y)
    tri = upward(q, tri)
    m = Mesh(v, tri, skin_normals(alpha, y), {"uv": np.stack([0.5 + q[:, 0] / (2 * wide), 1 - (y - HEAD[0, 0]) / (TOP - HEAD[0, 0])], 1)})
    lids = Lids(m, eye)
    return m, {e: skin_move(m, how, side, lids) for e, how in FACES.items()}


class Lids:
    """The movement of the skin around the eyelids.

    The edge points move to the line of each expression, skin far away does not move, and the area between them is connected smoothly like a stretched membrane (by solving the Laplace equation).
    If the movement is weakened only by the distance from the edge, the skin flips where the edge is steep, such as at the inner corner of the eye, and the outline at the back shows as fragments.
    """

    def __init__(self, m, loop):
        self.p = np.stack([np.abs(m.v[:, 0]), m.v[:, 1]], 1)
        self.sign = np.where(m.v[:, 0] < 0, -1.0, 1.0)
        front = m.v[:, 2] > rows(m.v[:, 1])[1] + AHEAD
        self.loop = np.arange(len(loop) * 2)  # the edge points are at the start of the list of points of the surface
        far = near(self.p, loop)
        self.live = front & (far < LID_REACH) & (self.p[:, 0] > 0.004)
        self.live[self.loop] = False
        upper = np.arange(len(self.loop)) % len(loop) < 44
        self.upper = np.where(self.loop < len(loop), upper, upper[::-1])
        self.crease = self.live & (near(self.p, curve(eye_xy(CREASE), 200)) < 0.0018)
        # Cotangent weights. Cut off the negative values that come from thin triangles
        n = len(m.v)
        q = m.v[:, :2]
        self.graph = 0
        for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
            a, b, c = m.f[:, i], m.f[:, j], m.f[:, k]
            e, g = q[a] - q[c], q[b] - q[c]
            w = np.clip((e * g).sum(1) / np.maximum(np.abs(e[:, 0] * g[:, 1] - e[:, 1] * g[:, 0]), 1e-12), 0.05, 20)
            self.graph = self.graph + sparse.coo_matrix((np.r_[w, w], (np.r_[a, b], np.r_[b, a])), (n, n)).tocsr()

    def __call__(self, how):
        out = np.zeros_like(self.p)
        if "lid" not in how:
            return out
        x = self.p[:, 0]
        i = self.loop
        out[i] = np.where(self.upper[:, None], UP.shift(how["lid"], x[i]), LOW.shift(how["low"], x[i]) if "low" in how else 0)
        live = self.live.copy()
        if shut(how):  # when the eye closes fully, the line of the eyelid crease comes down with the lashes
            live &= ~self.crease
            x0, x1 = eye_xy([CREASE[0], (IRIS[0], 0)])[:, 0]  # at the inner corner, lower it less, so that it does not fold against the skin that does not move
            out[self.crease] = (0.74 + 0.14 * smoothstep(x0, x1, x[self.crease]))[:, None] * UP.eased(how["lid"], x[self.crease])
        g = self.graph[live]
        a = sparse.diags(np.asarray(g.sum(1)).ravel()) - g[:, live]
        out[live] = splu(a.tocsc()).solve(g @ np.where(live[:, None], 0, out))
        return out * np.stack([self.sign, np.ones(len(x))], 1)


def skin_move(m, how, side, lids):
    p = m.v[:, :2]
    a = np.abs(np.arcsin(np.clip(p[:, 0] / rows(p[:, 1])[0], -1, 1)))
    w = (m.v[:, 2] > rows(p[:, 1])[1] + AHEAD) * (1 - smoothstep(1.25, 1.5, a))  # move only the front
    q = moved(p, how) + lids(how)
    for s in (1, -1):
        edge = side == s
        q[edge] = moved(p[edge], how, s)
    d = np.zeros_like(m.v)
    d[:, :2] = q - p
    if opens(how):
        # Fix the edge of the mouth and the movement of the skin far away (the drop of the jaw), and connect the area between them like a stretched membrane. If the movement is weakened only by the distance, the skin folds outside the mouth corners, and the outline at the back shows as short lines
        far = near(p, smile(np.linspace(-1, 1, 60), REST)[0])
        live = (far < 0.026) & (side == 0) & (m.v[:, 2] > rows(p[:, 1])[1] + AHEAD) & (p[:, 1] < NOSE - 0.004)
        drop = np.stack([np.zeros(len(p)), -how.get("jaw", 0) * hinge(p[:, 1], front(np.abs(p[:, 0]), p[:, 1]))], 1)
        g = lids.graph[live]
        a = sparse.diags(np.asarray(g.sum(1)).ravel()) - g[:, live]
        d[live, :2] = drop[live] + splu(a.tocsc()).solve(g @ np.where((side != 0)[:, None], d[:, :2] - drop, 0))
        q = p + d[:, :2]
    # Below the mouth, points closer to the outline of the jaw go back more suddenly. Move the outline to match how the depth changes at the middle. If it stops suddenly, a vertical crease appears beside the mouth
    hold = lambda x: np.where(np.abs(x) < 0.016, x, np.sign(x) * (0.016 + 0.009 * np.tanh((np.abs(x) - 0.016) / 0.009)))
    below = smoothstep(LIP + 0.0215, LIP + 0.0095, p[:, 1])
    keep = lambda r: np.stack([r[:, 0] * (1 - below) + hold(r[:, 0]) * below, r[:, 1]], 1)
    d[:, 2] = depth(keep(q), how) - depth(keep(p), {}) + push(q, how)
    # The edge of the outline and the underside of the jaw only drop together with the jaw bone. The movement of the front changes into this toward the edge
    bone = np.zeros_like(m.v)
    bone[:, 1] = -how.get("jaw", 0) * hinge(p[:, 1], m.v[:, 2])
    return bone + (d - bone) * w[:, None]


def beyond(p, how, edge):
    """The depth of the lashes and eyebrows. Outside edge (m) at the temple, the skin turns away suddenly, so extend them straight with the slope at that point. If the depth stops there, the tips look bent from the diagonal."""
    x = np.maximum(p[:, 0], 0)
    at = lambda q: depth(np.stack([q, p[:, 1]], 1), how)
    slope = (at(np.full(len(p), edge)) - at(np.full(len(p), edge - 0.002))) / 0.002
    return at(np.minimum(x, edge)) + slope * np.maximum(x - edge, 0)


BROW_FINE = 200


def lash():
    """Upper lashes (the character's left). A band along the edge of the eyelid."""
    n = 48

    def ribbon(how):
        c = curve(eye_xy(how.get("lid", UPPER)), n)
        d = unit(np.gradient(c, axis=0))
        up = np.stack([-d[:, 1], d[:, 0]], 1)
        # Make only the inner and outer corners thin. When the eye is closed, the band also extends downward to hide the line where it meets the lower edge
        wide = LASH_WIDE * smoothstep(-0.12, 0.16, np.linspace(0, 1, n)) * (1 - 0.8 * smoothstep(0.88, 1.0, np.linspace(0, 1, n)))
        low = -0.40 if shut(how) else -0.15
        p = (c + up * wide[:, None] * np.linspace(low, low + 1.15, 4)[:, None, None]).reshape(-1, 2)
        # A closed eyelid swells forward, so add that amount too, to keep the band in front of the skin
        return np.column_stack([p, beyond(p, how, 0.0640) + push(p, how) + 0.0010])

    v = ribbon({})
    m = lattice(v.reshape(4, n, 3), attrs={"uv": np.stack(np.meshgrid(np.linspace(0, 1, n), np.linspace(1, 0, 4)), -1)})
    m.n = unit(np.tile([0.2, 0.1, 0.97], (len(m.v), 1)))
    return m, {e: ribbon(how) - v for e, how in FACES.items() if "lid" in how}


def brow_lines():
    """The lines of the eyebrow band for each expression. {expression (None is neutral): (4 rows, BROW_FINE, xyz)}. The center of the line moves, and the thickness is added perpendicular to the line.

    The outer 2 rows are the edges of the eyebrow, and the inner 2 rows are the border between the edging and the fill. Toward both ends the fill gets thinner, until only the line is left.
    """
    t = np.linspace(0, 1, BROW_FINE)
    wide = np.interp(t, np.linspace(0, 1, len(BROW_WIDE)), BROW_WIDE) / 2
    inner = np.maximum(1 - 2 * (BROW_EDGE + 0.5 * np.maximum(smoothstep(0.62, 0.86, t), smoothstep(0.08, 0.0, t))), 0.05)

    def ribbon(line):
        c = curve(eye_xy(line), BROW_FINE)
        d = unit(np.gradient(c, axis=0))
        side = np.stack([-d[:, 1], d[:, 0]], 1)
        p = np.stack([c + side * (wide * k)[:, None] for k in (-1, -inner, inner, 1)], 0)
        return np.concatenate([p, beyond(p.reshape(-1, 2), {}, 0.0640).reshape(4, -1, 1) + 0.0013], -1)

    return {None: ribbon(BROW), **{e: ribbon(how["brow"]) for e, how in FACES.items() if "brow" in how}}


BROW_ROWS = np.array([0, BROW_EDGE, 1 - BROW_EDGE, 1])  # vertical positions in the texture of the 4 rows of the band


def brow():
    """Eyebrows. The left and right bands."""
    columns = np.linspace(0, BROW_FINE - 1, 60).round().astype(int)
    made, moves = [], []
    for side in (1, -1):
        shape = {e: p[:, columns] * [side, 1, 1] for e, p in brow_lines().items()}
        m = lattice(shape[None], attrs={"uv": np.stack(np.meshgrid(columns / (BROW_FINE - 1), BROW_ROWS), -1)})
        m.f = upward(m.v[:, :2], m.f)
        m.n = unit(np.tile([0.2 * side, 0.1, 0.97], (len(m.v), 1)))
        made.append(m)
        moves.append({e: (p - shape[None]).reshape(-1, 3) for e, p in shape.items() if e})
    return merge(made), {e: np.concatenate([d[e] for d in moves]) for e in moves[0]}


def mouth_line():
    """The line of the mouth. When the mouth opens, it splits into the upper and lower edges. Both ends are round and thick. The width in the middle is not 0 either (a degenerate surface is dropped by the export, and the line breaks when the mouth opens)."""
    n = 41
    s = np.sin(np.linspace(-1, 1, n) * np.pi / 2)
    a = np.abs(s)
    closed = np.interp(a, [0, 0.05, 0.20, 0.5, 0.75, 0.88, 0.93, 0.965, 0.988, 1], np.array([0.07, 0.10, 0.28, 0.60, 0.88, 1.19, 1.50, 1.47, 1.01, 0.26]) * 1e-3) / 2
    opened = np.interp(a, [0, 0.5, 0.9, 1], np.array([1.05, 1.05, 1.05, 0.70]) * 1e-3) / 2

    def ribbon(how, edge):
        shape = how.get("mouth", REST)
        c = smile(s, shape)[edge]
        c = c.copy()
        # The thickness of a closed mouth is added in the direction of the neutral mouth in every expression. If the direction changed for each line, then in combination with a shape that opens the mouth the upper edge would get thicker and the lower edge thinner, and a step would appear at the mouth corners
        d = unit(np.gradient(c if opens(how) else smile(s, REST)[edge], axis=0))
        side = np.stack([-d[:, 1], d[:, 0]], 1)
        w = opened if shape[4] == 2 else closed
        return np.stack([c + side * (w * k)[:, None] for k in (-1, 0, 1)], 0)

    def place(p, how, edge):
        q = p.reshape(-1, 2)
        # In an open mouth, curl the inner edge of the line into the opening. If it stays lifted, a thin strip of skin shows between the line and the mouth from the diagonal
        lift = np.repeat(([-0.0008, 0.0006, 0.0002] if opens(how) else [-0.0003, 0.0007, 0.0006])[:: 1 if edge == 0 else -1], n).reshape(3, n)
        # In a closed mouth, the upper and lower lines overlap, so sinking the inner edge does not change the thickness that shows
        # Bring the ends at the mouth corners down to just above the skin. If they stay lifted, the inside of the mouth shows outside the line from the diagonal
        lift = np.where(lift > 0, lift + (np.minimum(lift, 0.00035) - lift) * smoothstep(0.88, 0.99, a), lift).ravel()
        return np.concatenate([q, (depth(q, how) + push(q, how) + lift)[:, None]], 1)

    out, moves = [], {e: [] for e in FACES}
    for edge in (0, 1):
        base = place(ribbon({}, edge), {}, edge)
        m = lattice(base.reshape(3, n, 3), attrs={"uv": np.stack(np.broadcast_arrays(0.5 + 0.49 * s[None], np.full((3, 1), 0.5)), -1)})
        m.n = np.tile([0, 0, 1.0], (len(m.v), 1))
        out.append(m)
        for e, how in FACES.items():
            moves[e].append(place(ribbon(how, edge), how, edge) - base if "mouth" in how else np.zeros_like(base))
    return merge(out), {e: np.concatenate(d) for e, d in moves.items() if "mouth" in FACES[e]}


def mouth_inside(skin, moves):
    """The inside of the mouth: the dark bag at the back, the tongue and the upper teeth. They are hidden behind the lips and show only when the mouth opens. skin, moves: the skin from skin(), and how far it moves in each expression."""
    parts = {}
    opened = {e: how for e, how in FACES.items() if opens(how)}
    # The opening of the bag uses the edge points of the mouth in the skin as they are, and moves by the same amount in the expressions. No gap appears between it and the edge
    at = 2 * (len(np.r_[:44, :40]) - 2) + np.arange(80)
    s = np.sin(np.linspace(-1, 1, 41) * np.pi / 2)
    s = np.r_[s, s[-2:0:-1]]
    way = np.stack([s, np.sqrt(1 - s**2) * np.where(np.arange(80) <= 40, 1, -1)], 1)
    # For each ring, how far it spreads outward from the edge and its depth from the surface of the face (m). It goes around behind the lips and closes to one point at the back
    RINGS = [(0.0006, 0.0017), (0.0024, 0.0032), (0.0042, 0.0050), (0.0046, 0.0085), (0.0036, 0.0125)]
    BACK = 0.0150

    def bag(lip, how):
        rings = [lip]
        for wide, deep in RINGS:
            q = lip[:, :2] + way * wide
            rings.append(np.concatenate([q, (depth(q, how) + push(q, how) - deep)[:, None]], 1))
        middle = lip[:, :2].mean(0)
        for k in (0.6, 0):
            q = middle + (rings[len(RINGS)][:, :2] - middle) * k
            rings.append(np.concatenate([q, (depth(q, how) + push(q, how) - BACK)[:, None]], 1))
        return np.stack(rings)

    base = bag(skin.v[at], {})
    m = lattice(base, closed_u=True, attrs={"uv": np.full((*base.shape[:2], 2), 0.5)})
    m = m if m.n[-160:, 2].mean() > 0 else m.flipped()
    parts["MouthDeep"] = m, {e: (bag(skin.v[at] + moves[e][at], how) - base).reshape(-1, 3) for e, how in FACES.items() if "mouth" in how}
    # Tongue. Normally it is small and hidden behind the closed lips. In each mouth shape, it follows the lower edge. Its edge sinks into the back of the bag, so that it does not look like a board floating in the air
    a, r = np.meshgrid(np.linspace(0, 2 * np.pi, 33), np.linspace(1e-3, 1, 9))
    u, w = r * np.cos(a), r * np.sin(a)

    def tongue(center, wide, tall):
        x, y = wide * u, center + tall * w
        z = front(np.ravel(x), np.maximum(np.ravel(y), LIP - 0.0065)).reshape(np.shape(x))
        return np.stack([x, y, z - 0.0048 - 0.0110 * r**3], -1).reshape(-1, 3)

    base = tongue(LIP - 0.0035, 0.0120, 0.0060)
    m = lattice(base.reshape(*a.shape, 3), attrs={"uv": np.stack([0.5 + 0.5 * u, 0.5 - 0.5 * w], -1)})
    m = m if m.n[:, 2].mean() > 0 else m.flipped()
    slide = {}
    for e, how in opened.items():
        half, corner, top, bottom, _ = how["mouth"]
        low = CHIN + (CHIN_ROW - bottom) * PX - 0.0020
        high = low + 0.0020 + (bottom - top) * PX * (0.78 if e == "surprised" else 0.46)
        slide[e] = tongue((low + high) / 2, min(0.0160, half * PX * 1.10), (high - low) / 2) - base
    parts["Tongue"] = m, slide
    # Upper teeth. They run right behind the lip to past the mouth corners, and both ends are hidden behind the bag. If they are away from the lip, their cut ends show from the diagonal
    bite = LIP + 0.0027
    t, k = np.meshgrid(np.linspace(-1, 1, 41), np.linspace(0, 1, 3))

    def teeth(half, low, how):
        """half: half the width of the mouth. low: the height of the tips of the teeth at each position (-1 to 1)."""
        q = np.stack([t * (half + 0.0022), low + k * 0.0085], -1).reshape(-1, 2)
        return np.concatenate([q, (depth(q, how) + push(q, how) - 0.0013 - 0.0030 * smoothstep(0.85, 1, np.abs(t.ravel())))[:, None]], 1)

    base = teeth(0.0113, np.full(t.shape, bite), {})
    m = lattice(base.reshape(*t.shape, 3), attrs={"uv": np.full((*t.shape, 2), 0.5)})
    slide = {}
    for e, how in opened.items():
        half, corner, top, bottom, _ = how["mouth"]
        show = {"surprised": 0.0021, "aa": 0.0021, "ih": 0.0025, "ee": 0.0026, "oh": 0.0012, "ou": 0}.get(e, 0.0018)  # length that shows (m)
        lip = smile(np.clip(t.ravel() * (half * PX + 0.0022) / (half * PX), -1, 1), how["mouth"])[0][:, 1].reshape(t.shape)
        high = lip.max()
        # The tips of the teeth follow the line of the lip only halfway. If they followed it fully, the teeth would hang down as vertical boards at the sides of a round mouth
        # Move both ends up. If they stay low, white fragments show at the mouth corners from diagonally below
        slide[e] = teeth(half * PX, high - show - 0.35 * np.minimum(high - lip, 0.004) + 0.0050 * smoothstep(0.70, 1, np.abs(t)), how) - base
    for e, how in FACES.items():
        if "mouth" in how and not opens(how):
            # The teeth follow the movement of the middle of the lip, and the mouth corners that rise in a smile. If they stay behind, then when the character talks, the teeth get hidden or their ends show
            up = smile(t.ravel(), how["mouth"])[0][:, 1] - smile(t.ravel(), REST)[0][:, 1]
            q = base[:, :2] + np.stack([np.zeros(t.size), np.maximum(up, up[t.size // t.shape[0] // 2])], 1)
            # Compute the depth again too. If only the height changes, the teeth come out through the roundness of the lip
            z = depth(q, how) + push(q, how) - depth(base[:, :2], {}) - 0.0004
            slide[e] = np.concatenate([q - base[:, :2], z[:, None]], 1)
    parts["Teeth"] = m, slide
    return parts


EYE_VIEW = eye_xy(UPPER[0])[0] - 0.006, iris_center()[1] + 0.0190, eye_xy(UPPER[-1])[0] + 0.006, iris_center()[1] - 0.0190  # range of the sclera (left, top, right, bottom. m)


def eyeball():
    """The sclera and the iris. They are placed on the surface of a very large sphere centered on the eye bone, and only the iris slides with the eye bone.

    If they were laid along the surface of the face, they would intersect the iris, which slides along an arc. At the gaze limits the iris would sink into the sclera or go through a closed eyelid.
    """
    c = iris_center()
    x0, y1, x1, y0 = EYE_VIEW

    def bowl(how):
        """The sclera. Inside the eye opening it lies on the sphere, goes slightly around behind the eyelid, and then rises to the edge of the opening. If it stayed at the back, the inside of the head would show between it and the edge from the side or the diagonal."""
        upper, lower = how.get("lid", UPPER), how.get("low", LOWER)
        rim = np.concatenate([fold(upper, np.linspace(0, 1, 44)), fold(lower, np.linspace(1, 0, 40))[1:-1]])
        along = unit(np.roll(rim, -1, 0) - np.roll(rim, 1, 0))
        out = np.stack([-along[:, 1], along[:, 0]], 1)
        if shut(how):  # when the upper and lower edges overlap, the neighboring points do not give a direction at the inner and outer corners
            out[[0, 43]] = [[-1, 0], [1, 0]]
        wide = rim + out * 0.0035  # if it rises right behind the edge, it hides the iris near the edge when seen from the diagonal or below
        # Shrink the rings toward the middle of the edge. In a closed eye, the middle point goes outside the arc and the surface flips, so shrink them to the closing line itself
        middle = rim if shut(how) else rim.mean(0)
        rings = [middle + (wide - middle) * k for k in np.r_[0.001, np.linspace(0.12, 1, 8)]]
        depths = [ball(*q.T) - WHITE for q in rings]
        # Put the end on the points of the eye edge in the skin. It moves by the same amount in the expressions, so no combination of them causes a gap or poke-through
        rings.append(rim)
        depths.append(front(*rim.T) + push(rim, how) - 0.00005)
        return np.concatenate([np.stack(rings), np.stack(depths)[..., None]], -1)

    p = bowl({})
    sclera = lattice(p, closed_u=True, attrs={"uv": np.clip(np.stack([(p[..., 0] - x0) / (x1 - x0), (y1 - p[..., 1]) / (y1 - y0)], -1), 0.002, 0.998)})
    a, r = np.meshgrid(np.linspace(0, 2 * np.pi, 49), np.linspace(0, 1, 8))
    ix, iy = c[0] + IRIS_WIDE[0] * PX * r * np.cos(a), c[1] + IRIS_WIDE[1] * PX * r * np.sin(a)
    iris = lattice(np.stack([ix, iy, ball(ix, iy)], -1), attrs={"uv": np.stack([0.5 + 0.5 * r * np.cos(a), 0.5 - 0.5 * r * np.sin(a)], -1)})
    sclera, iris = (m if m.n[:, 2].mean() > 0 else m.flipped() for m in (sclera, iris))
    for m in (sclera, iris):
        m.n = unit(np.tile([0.15, 0.05, 1.0], (len(m.v), 1)))
    moves = {}
    for e, how in FACES.items():
        if "iris" in how:
            sx, sy, row = how["iris"]
            q = np.stack([c[0] + (iris.v[:, 0] - c[0]) * sx, eye_xy((IRIS[0], row))[1] + (iris.v[:, 1] - c[1]) * sy], 1)
            moves[e] = np.concatenate([q, ball(q[:, 0], q[:, 1])[:, None]], 1) - iris.v
    # Move the edge of the sclera with the eyelids, in blinks and in emotions. If it stays behind, a hole opens between it and the edge in the shapes in between. The shadow of the lashes drawn on the sclera texture moves with it too
    shade = {e: (bowl(how) - p).reshape(-1, 3) for e, how in FACES.items() if "lid" in how}
    return sclera, shade, iris, moves


def ear():
    """The character's left ear. A board with the relief of the rim, the groove and the hollow inside its outline, standing on the side of the head and opened toward the back. The back side narrows to the base and sinks into the head."""
    turns = 40
    loop = curve(EAR, turns, closed=True) - EAR_MIDDLE
    ahead = smoothstep(0.004, 0.012, loop[:, 0])  # the front side, which joins the head. No raised rim there
    # For each ring, its size relative to the outline and its height above the surface of the ear (m). From the hollow in the middle, over the rim, to the base at the back
    size = np.array([0.03, 0.16, 0.30, 0.40, 0.48, 0.56, 0.64, 0.73, 0.81, 0.88, 0.94, 0.985, 1.0, 0.985, 0.92, 0.76, 0.55])
    high = np.array([-2.6, -2.6, -2.4, -1.6, -0.3, 0.9, 0.5, -0.6, -0.7, 0.7, 1.7, 1.5, 0.4, -0.8, -1.8, -5.0, -20.0]) * 1e-3
    flat = np.array([-2.6, -2.5, -2.3, -1.7, -1.1, -0.6, -0.4, -0.4, -0.5, -0.8, -1.2, -1.6, -2.2, -3.2, -4.2, -7.0, -20.0]) * 1e-3
    p = loop[None] * size[:, None, None]
    p = p + np.array([0.0008, -0.0014]) * (np.clip(1 - size, 0, 1) ** 2 * (np.arange(len(size)) < 12))[:, None, None]  # the hollow is shifted to the front and down from the middle
    rise = high[:, None] * (1 - ahead) + flat[:, None] * ahead
    p = p + np.array([0.006, 0]) * smoothstep(12, 16, np.arange(len(size)))[:, None, None]  # the base is shifted to the front
    z, y = p[..., 0] + EAR_MIDDLE[0], p[..., 1] + EAR_MIDDLE[1]
    # The front end sinks into the side surface of the head, and the ear opens more toward the back
    foot = -0.0215
    open_ = 0.52 + 0.10 * smoothstep(EYE - 0.026, EYE + 0.009, y)
    x = rows(y.ravel())[0].reshape(y.shape) + open_ * (foot - z) + rise * 0.90
    z = z + rise * 0.42
    p[12:] = p[12]  # do not project the texture of the hollow at the front onto the back side
    m = lattice(np.stack([x, y, z], -1), closed_u=True, attrs={"uv": np.stack([(p[..., 0] + EAR_MIDDLE[0] + 0.062) / 0.044, (0.0305 - p[..., 1]) / 0.059], -1)})
    out = np.array([0.9, 0, 0.42])
    first = (m.f < turns * 8).all(1)
    side = np.cross(m.v[m.f[:, 1]] - m.v[m.f[:, 0]], m.v[m.f[:, 2]] - m.v[m.f[:, 0]])[first].sum(0) @ out
    return m if side > 0 else m.flipped()


def both(m, moves):
    """Complete the left and right sides from a part made on the character's left."""
    flip = np.array([-1.0, 1, 1])
    return merge([m, mirrored(m)]), {e: np.concatenate([d, d * flip]) for e, d in moves.items()}
