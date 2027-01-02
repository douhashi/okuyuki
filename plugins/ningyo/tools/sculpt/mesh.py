"""The base of the modeling. Turns shapes defined by implicit functions into surfaces, cuts surfaces along curves, builds surfaces over a row of cross sections, and gives edges thickness."""

from dataclasses import dataclass, field

import numpy as np
from scipy import sparse


@dataclass
class Mesh:
    v: np.ndarray  # vertices (n, 3)
    f: np.ndarray  # triangles (m, 3)
    n: np.ndarray | None = None  # normals
    a: dict = field(default_factory=dict)  # extra data for each vertex (weights, values that decide the color)

    def normals(self):
        self.n = vertex_normals(self.v, self.f)
        return self

    def take(self, keep):
        """Keep only the triangles in keep and discard the vertices that are not used."""
        f = self.f[keep]
        used, inverse = np.unique(f, return_inverse=True)
        return Mesh(self.v[used], inverse.reshape(-1, 3), None if self.n is None else self.n[used], {k: x[used] for k, x in self.a.items()})

    def flipped(self):
        return Mesh(self.v, self.f[:, ::-1], None if self.n is None else -self.n, self.a)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def vertex_normals(v, f):
    c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    n = np.zeros_like(v)
    for k in range(3):
        np.add.at(n, f[:, k], c)
    return unit(n)


def merge(meshes):
    v, f, n, at = [], [], [], 0
    keys = [k for k in meshes[0].a if all(k in m.a for m in meshes)]
    for m in meshes:
        v.append(m.v)
        f.append(m.f + at)
        n.append(m.n if m.n is not None else vertex_normals(m.v, m.f))
        at += len(m.v)
    return Mesh(np.concatenate(v), np.concatenate(f), np.concatenate(n), {k: np.concatenate([m.a[k] for m in meshes]) for k in keys})


def mirrored(m):
    s = np.array([-1.0, 1, 1])
    return Mesh(m.v * s, m.f[:, ::-1], None if m.n is None else m.n * s, dict(m.a))


# --- Implicit functions ---------------------------------------------------


def smin(a, b, k):
    """Smooth union. k is the width over which the border blends (m)."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def capsule(p, a, b, ra, rb):
    """A rod with a different thickness at each end."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    t = np.clip((p - a) @ d / (d @ d), 0, 1)
    return np.linalg.norm(p - a - t[:, None] * d, axis=1) - (ra + (rb - ra) * t)


def ellipsoid(p, center, radii, turn=None):
    q = p - np.asarray(center)
    if turn is not None:
        q = q @ turn
    r = np.asarray(radii, float)
    k0 = np.linalg.norm(q / r, axis=1)
    k1 = np.linalg.norm(q / r**2, axis=1)
    return k0 * (k0 - 1) / np.maximum(k1, 1e-9)


def section(x, z, half, front, back, power=2.3):
    """Distance from a horizontal cross section (positive outside, approximate, m). half: half of the width, front and back: the z of the front and back ends. power: 2 is an ellipse, and larger values make the corners squarer."""
    middle, deep = (front + back) / 2, (front - back) / 2
    u, w = np.abs(x) / half, np.abs(z - middle) / deep
    r = np.maximum((u**power + w**power) ** (1 / power), 1e-6)
    slope = np.hypot((u / r) ** (power - 1) / half, (w / r) ** (power - 1) / deep)
    return (r - 1) / np.maximum(slope, 1e-6)


def tube(p, table, power=2.3):
    """Distance from a tube that smoothly connects the cross sections at each height. The columns of table are height, half of the width, front and back, and, if needed, the left-right center.

    At heights outside the table, the end cross section continues as it is. Cut both ends with smax or clip.
    """
    table = np.asarray(table, float)
    half, front, back, *side = spline(table[:, 0], table[:, 1:], p[:, 1]).T
    return section(p[:, 0] - (side[0] if side else 0), p[:, 2], half, front, back, power)


def gradient(f, p, e=2e-4):
    return np.stack([(f(p + d) - f(p - d)) / (2 * e) for d in np.eye(3) * e], 1)


def sculpt(f, lo, hi, h, relax=6, cap=True):
    """Turn the implicit function f, where it is 0, into an even surface with edges of about h.

    It places one point in each cell of the grid (surface nets), then moves the points toward the surface while smoothing them with their neighbors.
    """
    axes = [np.arange(a, b + h, h) for a, b in zip(lo, hi)]
    shape = tuple(len(a) for a in axes)
    grid = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    d = np.concatenate([f(c) for c in np.array_split(grid, max(1, len(grid) // 200_000))]).reshape(shape)
    if cap:
        for k in range(3):
            edge = [slice(None)] * 3
            for i in (0, -1):
                edge[k] = i
                d[tuple(edge)] = np.maximum(d[tuple(edge)], h * 0.5)
    inside = d < 0
    cells = tuple(n - 1 for n in shape)
    total, count = np.zeros((*cells, 3)), np.zeros(cells)
    quads = []
    for k in range(3):
        a = [slice(None)] * 3
        b = [slice(None)] * 3
        a[k], b[k] = slice(None, -1), slice(1, None)
        cross = inside[tuple(a)] != inside[tuple(b)]
        i = np.argwhere(cross)
        da, db = d[tuple(a)][cross], d[tuple(b)][cross]
        p = i.astype(float)
        p[:, k] += da / (da - db)
        u, w = (k + 1) % 3, (k + 2) % 3
        ring = []
        for du, dw in ((0, 0), (-1, 0), (-1, -1), (0, -1)):
            c = i.copy()
            c[:, u] += du
            c[:, w] += dw
            ring.append(c)
        ok = np.all([(c >= 0).all(1) & (c < cells).all(1) for c in ring], 0)
        for c in ring:
            good = (c >= 0).all(1) & (c < cells).all(1)
            np.add.at(total, tuple(c[good].T), p[good])
            np.add.at(count, tuple(c[good].T), 1)
        q = np.stack([np.ravel_multi_index(c[ok].T, cells) for c in ring], 1)
        out = inside[tuple(a)][cross][ok]
        quads.append(np.where(out[:, None], q, q[:, ::-1]))
    quads = np.concatenate(quads)
    used, inverse = np.unique(quads, return_inverse=True)
    quads = inverse.reshape(-1, 4)
    v = (total.reshape(-1, 3)[used] / count.reshape(-1)[used][:, None]) * h + np.array(lo)
    ring = adjacency(len(v), np.concatenate([quads[:, [i, (i + 1) % 4]] for i in range(4)]))
    v = settle(f, v, 3, h)
    for _ in range(relax):
        n = unit(gradient(f, v))
        move = ring @ v - v
        v = settle(f, v + 0.6 * (move - (move * n).sum(1, keepdims=True) * n), 1, h)
    v = settle(f, v, 3, h)
    diag = np.linalg.norm(v[quads[:, 0]] - v[quads[:, 2]], axis=1) <= np.linalg.norm(v[quads[:, 1]] - v[quads[:, 3]], axis=1)
    t = np.where(diag[:, None], quads[:, [0, 1, 2, 0, 2, 3]], quads[:, [0, 1, 3, 1, 2, 3]]).reshape(-1, 3)
    return Mesh(v, t, unit(gradient(f, v)))


def settle(f, v, steps, h):
    for _ in range(steps):
        g = gradient(f, v)
        s = f(v) / np.maximum((g * g).sum(1), 1e-4)
        v = v - np.clip(s, -h, h)[:, None] * g
    return v


def tidied(v, f, short):
    """Collapse edges shorter than short, to remove thin triangles that are folded over. Also remove pairs of faces that end up facing each other because of the collapse."""
    from scipy.sparse.csgraph import connected_components

    e = edges_of(f)
    e = e[np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1) < short]
    count, group = connected_components(sparse.coo_matrix((np.ones(len(e)), e.T), (len(v),) * 2), directed=False)
    merged = np.zeros((count, 3))
    np.add.at(merged, group, v)
    merged /= np.bincount(group)[:, None]
    f = group[f]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
    _, same, times = np.unique(np.sort(f, 1), axis=0, return_inverse=True, return_counts=True)
    m = Mesh(merged, f).take(times[same.ravel()] == 1)
    return m.v, m.f


def adjacency(n, edges):
    """The matrix that takes the average of the neighboring vertices."""
    e = np.unique(np.sort(edges, 1), axis=0)
    i, j = np.concatenate([e, e[:, ::-1]]).T
    m = sparse.csr_matrix((np.ones(len(i)), (i, j)), (n, n))
    return sparse.diags(1 / np.maximum(np.asarray(m.sum(1)).ravel(), 1)) @ m


def edges_of(f):
    return np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])


# --- Cutting and making edges ---------------------------------------------


def clip(m, g, snap=0.0):
    """Keep only the side where the field g is positive. The cut follows the line where g is 0 exactly. snap: the distance within which vertices near the line are moved onto it (m)."""
    v = m.v.copy()
    s = g(v)
    if snap:
        near = np.abs(s) < snap
        for _ in range(3):
            d = gradient(g, v[near])
            if m.n is not None:
                n = m.n[near]
                d = d - (d * n).sum(1, keepdims=True) * n
            v[near] -= (g(v[near]) / np.maximum((d * d).sum(1), 1e-4))[:, None] * d
        s = g(v)
        s[near] = 0
    side = np.sign(s)
    new_v, new_n = [v], [m.n] if m.n is not None else None
    new_a = {k: [x] for k, x in m.a.items()}
    made, count = {}, len(v)
    faces = [m.f[(side[m.f] >= 0).all(1) & (side[m.f] > 0).any(1)]]
    pairs, extra = [], []

    def cut(i, j):
        nonlocal count
        key = (min(i, j), max(i, j))
        if key not in made:
            made[key] = count
            count += 1
            pairs.append(key)
        return made[key]

    for t in m.f[(side[m.f] < 0).any(1) & (side[m.f] > 0).any(1)]:
        poly = []
        for k in range(3):
            i, j = int(t[k]), int(t[(k + 1) % 3])
            if side[i] >= 0:
                poly.append(i)
            if side[i] * side[j] < 0:
                poly.append(cut(i, j))
        extra += [[poly[0], poly[k], poly[k + 1]] for k in range(1, len(poly) - 1)]
    if pairs:
        i, j = np.array(pairs).T
        w = (s[i] / (s[i] - s[j]))[:, None]
        new_v.append(v[i] * (1 - w) + v[j] * w)
        if new_n:
            new_n.append(unit(m.n[i] * (1 - w) + m.n[j] * w))
        for k, x in m.a.items():
            ww = w if x.ndim > 1 else w[:, 0]
            new_a[k].append(x[i] * (1 - ww) + x[j] * ww)
        faces.append(np.array(extra))
    out = Mesh(np.concatenate(new_v), np.concatenate(faces), np.concatenate(new_n) if new_n else None, {k: np.concatenate(x) for k, x in new_a.items()})
    return out.take(np.ones(len(out.f), bool))


def borders(f):
    """The edges on the border of the surface (in the direction of the faces)."""
    e = edges_of(f)
    key = np.sort(e, 1)
    _, inverse, count = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    return e[count[inverse.ravel()] == 1]


def rimmed(m, depth, where=None, back=3.0):
    """Add faces for the thickness from the edge inward (opposite to the normal). depth: the thickness (m). where: a condition that chooses the edges to thicken (it receives the vertex positions). back: the width of the fold to the back side (ratio to the thickness)."""
    e = borders(m.f)
    if where is not None:
        ok = where(m.v)
        e = e[ok[e].all(1)]
    ids = np.unique(e)
    at = np.full(len(m.v), -1)
    base = len(m.v)
    at[ids] = np.arange(len(ids))
    out = np.zeros_like(m.v)  # the direction of the edge, pointing out of the surface
    d = np.cross(m.v[e[:, 1]] - m.v[e[:, 0]], m.n[e[:, 0]])
    np.add.at(out, e[:, 0], d)
    np.add.at(out, e[:, 1], d)
    out = unit(out[ids])
    top, n = m.v[ids], m.n[ids]
    # The 3 rows: the corner of the edge, the wall and the back side. The normals are split at the corner, so that the edge looks sharp
    rows = [(top, out), (top - depth * n, out), (top - depth * n, -n), (top - depth * n - out * depth * back, -n)]
    v = np.concatenate([m.v, *(r[0] for r in rows)])
    normal = np.concatenate([m.n, *(r[1] for r in rows)])
    k = len(ids)
    a, b = at[e[:, 0]], at[e[:, 1]]
    f = [m.f]
    for r in (0, 2):
        p, q = base + r * k, base + (r + 1) * k
        f += [np.stack([b + p, a + p, a + q], 1), np.stack([b + p, a + q, b + q], 1)]
    return Mesh(v, np.concatenate(f), normal, {key: np.concatenate([x, *[x[ids]] * 4]) for key, x in m.a.items()})


# --- Building a surface over cross sections -------------------------------


def lattice(p, closed_u=False, closed_v=False, attrs=None):
    """Turn a grid of points (nv, nu, 3) into a surface. The front side is the direction in which u increases × the direction in which v increases."""
    nv, nu = p.shape[:2]
    ids = np.arange(nv * nu).reshape(nv, nu)
    i = np.arange(nv if closed_v else nv - 1)
    j = np.arange(nu if closed_u else nu - 1)
    i, j = (x.ravel() for x in np.meshgrid(i, j, indexing="ij"))
    a, b = ids[i, j], ids[i, (j + 1) % nu]
    c, d = ids[(i + 1) % nv, (j + 1) % nu], ids[(i + 1) % nv, j]
    f = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    m = Mesh(p.reshape(-1, 3).astype(float), f, None, {k: np.asarray(x).reshape(nv * nu, *np.shape(x)[2:]) for k, x in (attrs or {}).items()})
    return m.normals()


def spline(knots, values, x):
    """A smooth curve through the knots (a cubic that does not overshoot). values may have one column or more."""
    from scipy.interpolate import PchipInterpolator

    return PchipInterpolator(np.asarray(knots, float), np.asarray(values, float), axis=0, extrapolate=False)(np.clip(x, knots[0], knots[-1]))


def curve(points, n, closed=False):
    """Return a smooth curve through the points, as n points at equal intervals of length."""
    from scipy.interpolate import CubicSpline

    p = np.asarray(points, float)
    if closed:
        p = np.concatenate([p, p[:1]])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** 0.5)]
    c = CubicSpline(s, p, bc_type="periodic" if closed else "natural")
    fine = c(np.linspace(0, s[-1], 60 * len(p)))
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fine, axis=0), axis=1))]
    at = np.linspace(0, length[-1], n, endpoint=not closed)
    return np.stack([np.interp(at, length, fine[:, k]) for k in range(p.shape[1])], 1)
