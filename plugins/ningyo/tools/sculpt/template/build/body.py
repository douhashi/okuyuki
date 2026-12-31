"""The shapes of the skin of the body (neck, arms and hands, legs, nails) and of the clothes (shirt, short pants, shoes).

Rebuild: shirt, pants, shoe. At first they are plain clothes made only by moving the surface of the body reference outward and cutting it. For each outfit, make them in the same way (offset the field and cut), or by lining up cross sections.
Change only values: the heights of the cuts (neckline, COLLAR, THROAT, SLEEVE, HEM, WAIST, SHORTS, SOCK). Match them to what shows outside the clothes.
Do not touch (computed): neck, arm, nails, legs. They are determined by the body reference (reference/body.npz) and the hand reference (reference/hand.npz).

For the parts made only for the left side, build.py mirrors them.
"""

from functools import cache
from pathlib import Path

import numpy as np
from mannequin import Bare, BareHand
from mesh import Mesh, adjacency, clip, edges_of, gradient, lattice, merge, rimmed, sculpt, smax, smoothstep, tidied, unit
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from skeleton import CENTER, LEFT
from vrm import arc

BASE, HAND = (Path(__file__).parents[1] / f"reference/{k}.npz" for k in ("body", "hand"))
SHOULDER, ELBOW, WRIST = (LEFT[k] for k in ("UpperArm", "LowerArm", "Hand"))
NECK, HEAD = CENTER["neck"], CENTER["head"]
HIP, KNEE, FOOT = (LEFT[k][1] for k in ("UpperLeg", "LowerLeg", "Foot"))
UPPER = np.linalg.norm(ELBOW - SHOULDER)  # length of the upper arm

SLEEVE = 0.60  # position of the cuff (ratio to the length of the upper arm)
WAIST = HIP + 0.090  # top of the short pants
HEM = HIP + 0.020  # hem of the shirt. Lower than the top of the short pants, so that no gap shows between them
SHORTS = HIP * 0.72 + KNEE * 0.28  # hem of the short pants
SOCK = FOOT + 0.020  # opening of the shoe
THROAT = 0.050  # upper limit of the neck thickness (radius)
COLLAR = SHOULDER[0] * 0.65  # width of the collar opening from the middle


def neckline(p):
    """The cut around the neck of the shirt. It gets lower toward the front. Shoulders away from the neck are not cut even when they are higher than the cut. Positive is the side where the shirt remains."""
    below = HEAD[1] - 0.052 - 0.35 * (p[:, 2] - NECK[2]) - p[:, 1]
    return np.maximum(below, np.abs(p[:, 0]) - COLLAR)


# --- Reference --------------------------------------------------------------------


@cache
def bare_body():
    """Make it over a range that is symmetric left to right (because Bare averages with the left and right swapped)."""
    v = np.load(BASE)["vertices"]
    lo, hi = v.min(0) - 0.03, v.max(0) + 0.03
    wide = np.ceil(max(-lo[0], hi[0]) / Bare.STEP) * Bare.STEP
    return Bare(BASE, [-wide, *lo[1:]], [wide, HEAD[1] + 0.05, hi[2]])


@cache
def bare_hand():
    return BareHand(HAND)


def neck_field(p):
    """Distance from the surface of the neck. The chin and the back of the head of the reference are not used. Instead, the cross section 2 cm below the chin is extended straight toward the head bone.

    On a body where the chin of the reference comes down to that cross section, the chin would be extended as the neck and cover the lower half of the face. Anything farther than THROAT from the axis of the neck is dropped.
    """
    stop, lean = HEAD[1] - 0.034, (HEAD[2] - NECK[2]) / (HEAD[1] - NECK[1])
    over = np.maximum(p[:, 1] - stop, 0)
    near = np.hypot(p[:, 0], p[:, 2] - NECK[2] - lean * (p[:, 1] - NECK[1])) - THROAT - np.maximum(stop - p[:, 1], 0)  # widen toward the shoulders
    return smax(bare_body()(p - np.stack([np.zeros(len(p)), over, over * lean], 1)), near, 0.006)


def arm_field(p):
    """Arm and hand (left). Just before the wrist, it moves smoothly from the cross section of the forearm to the surface of the hand reference."""
    t = smoothstep(-0.045, 0.004, (p - WRIST) @ unit(WRIST - ELBOW))
    out = np.empty(len(p))
    for part, f in ((t == 0, bare_body()), (t == 1, bare_hand())):
        out[part] = f(p[part])
    both = (t > 0) & (t < 1)
    out[both] = bare_body()(p[both]) * (1 - t[both]) + bare_hand()(p[both]) * t[both]
    return out


def largest(m):
    """The largest of the connected surfaces. Drops scraps of the neighboring body that got into the box."""
    e = edges_of(m.f)
    _, tag = connected_components(coo_matrix((np.ones(len(e)), e.T), (len(m.v),) * 2), directed=False)
    return m.take(tag[m.f[:, 0]] == np.bincount(tag[m.f[:, 0]]).argmax())


def along(p):
    """For either arm, the distance from the shoulder along the axis of the upper arm, and the distance from the axis."""
    q = np.stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]], 1) - SHOULDER
    d = unit(ELBOW - SHOULDER)
    return q @ d, np.linalg.norm(q - (q @ d)[:, None] * d, axis=1)


# --- Skin ----------------------------------------------------------------------


def neck():
    """The neck, and the upper chest inside the collar. The top end goes into the head to hide it."""
    m = sculpt(lambda p: neck_field(p) - 0.001, (-0.15, NECK[1] - 0.08, -0.16), (0.15, HEAD[1] + 0.030, 0.14), 0.004, cap=False)
    m = clip(m, lambda p: np.minimum(neckline(p) * -1 + 0.030, HEAD[1] + 0.024 - p[:, 1]))
    return largest(m)


def arm():
    """Arm and hand (left). One surface from inside the sleeve to the fingertips. The mesh is fine at the fingers and gets coarser toward the shoulder."""
    d = unit(WRIST - ELBOW)
    turn = arc(d, np.array([1.0, 0, 0]))
    # Align the grid with the axis of the forearm. Before the wrist, widen it with the distance (9% per 1 cm, up to 3 times)
    grow, most = 9.0, 3.0
    far = np.log(most) / grow

    def world(q):
        back = np.maximum(-0.01 - q[:, 0], 0)
        near = np.minimum(back, far)
        wide = np.exp(grow * near)
        along = np.where(back > 0, -0.01 - (wide - 1) / grow - (back - near) * most, q[:, 0])
        return WRIST + np.stack([along, q[:, 1] * wide, q[:, 2] * wide], 1) @ turn

    tips = [turn @ (q - WRIST) for n, q in bare_hand().at.items() if n.endswith("Tip")]
    lo, hi = np.min([*tips, [0, 0, 0]], 0) - 0.035, np.max([*tips, [0, 0, 0]], 0) + 0.025
    long = np.linalg.norm(WRIST - ELBOW) + UPPER
    lo[0] = -0.01 - far - max(long - 0.01 - (most - 1) / grow, 0) / most
    m = sculpt(lambda q: arm_field(world(q)), lo, hi, 0.0020, relax=12, cap=False)
    v, f = tidied(world(m.v), m.f, 0.0007)
    # Between the finger bases, the gaps are narrower than the grid, so the surface folds over itself. Smooth it with its surroundings into a round valley
    soft = smoothstep(0.009, 0.004, cKDTree(bare_hand().webs()).query(v)[0])[:, None]
    ring = adjacency(len(v), edges_of(f))
    for _ in range(12):
        v = v + 0.5 * soft * (ring @ v - v)
    m = Mesh(v, f, unit(gradient(arm_field, v)))

    def bare(p):
        """The part from inside the sleeve outward that is close to the axis of the upper arm. Drops the skin of the torso that touches at the armpit."""
        s, r = along(p)
        return np.minimum(s - (SLEEVE - 0.20) * UPPER, np.where(s < UPPER, 0.062 - r, 1.0))

    return largest(clip(m, bare, snap=0.0010))


def nails():
    """Nails (left). Boards laid along the back of the finger tubes. They face the same way as the nails of the reference."""
    form, out = bare_hand(), []
    for name, middle in form.nails.items():
        r = form.radius(name, 0.88) / form.tubes[name]["long"]
        u, v = np.meshgrid(np.linspace(-1, 1, 11), np.linspace(0, 1, 13))
        shape = np.sqrt(np.clip(1 - np.abs(2 * v - 1) ** 3.2, 0, 1)) * 0.94 + 0.06
        p = form.on(name, 1 - r * (0.45 + 1.95 * (1 - v)), middle + np.radians(50) * u * shape).reshape(-1, 3)
        n = unit(gradient(lambda q: form.finger(name, q)[0], p))
        m = lattice((p + n * 0.00035).reshape(13, 11, 3), attrs={"uv": np.stack([(u + 1) / 2, v], -1)})
        out.append(m if (m.n * n).sum() > 0 else m.flipped())
    return merge(out)


def legs():
    """Legs (left). From inside the short pants to inside the shoes."""
    m = sculpt(lambda p: bare_body()(p) - 0.001, (0.0, 0.02, -0.16), (0.32, HIP, 0.16), 0.008, cap=False)
    return largest(clip(m, lambda p: np.minimum(p[:, 1] - (SOCK - 0.030), SHORTS + 0.040 - p[:, 1])))


# --- Clothes ----------------------------------------------------------------------


def shirt():
    """Short-sleeved shirt. The hem goes outside the short pants."""
    # The top of the range is the height of the chin. If it is lower, the shoulders are cut flat on a body whose shoulders are higher than the base of the neck
    lo, hi = np.array([-0.40, HEM - 0.03, -0.24]), np.array([0.40, HEAD[1] - 0.012, 0.24])

    def field(p):
        return bare_body()(p) - 0.009 - 0.010 * smoothstep(WAIST + 0.10, WAIST, p[:, 1])

    def sleeve(p):
        """Drops only the arm beyond the cuff. The side of the torso, away from the axis, is not cut."""
        s, r = along(p)
        return np.where((s > 0) & (r < 0.075), SLEEVE * UPPER - s, 1.0)

    m = sculpt(field, lo, hi, 0.0065, relax=8, cap=False)
    for cut in (sleeve, neckline, lambda p: p[:, 1] - HEM):
        m = clip(m, cut, snap=0.0015)
    return rimmed(largest(m), 0.003)


def pants():
    """Short pants. The top end is hidden inside the shirt. They are kept away from the skin so that the turned-back hem (3 mm) does not reach the leg."""
    m = sculpt(lambda p: bare_body()(p) - 0.010, (-0.30, SHORTS - 0.03, -0.20), (0.30, WAIST + 0.03, 0.20), 0.007, cap=False)
    for cut in (lambda p: p[:, 1] - SHORTS, lambda p: WAIST - p[:, 1]):
        m = clip(m, cut, snap=0.0015)
    return rimmed(largest(m), 0.003, where=lambda v: v[:, 1] < HIP)


def shoe():
    """Shoe (left). The sole touches the floor."""
    toe = np.load(BASE)["vertices"]
    toe = toe[(toe[:, 0] > 0) & (toe[:, 1] < FOOT)]
    m = sculpt(lambda p: smax(bare_body()(p) - 0.006, -p[:, 1], 0.004), (*(toe.min(0) - 0.02),), (*(toe.max(0)[[0]] + 0.02), SOCK + 0.03, toe[:, 2].max() + 0.02), 0.005)
    return rimmed(largest(clip(m, lambda p: SOCK - p[:, 1], snap=0.0015)), 0.003)
