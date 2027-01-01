# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Measures the quality of the finished model as numbers. Lays it over the turnaround and the face design sheet, reports the differences in the outline, the colors and the parts of the face, and looks for defects in the mesh and the weights.

The vertices of the VRM are stored in the pose of the design sheets, so the model can be painted from the same directions and compared without a browser.
Usage: ningyo run tools/sculpt/quality.py <model.vrm> <turnaround and face settings.json> <result.json> [comparison image.png] [body]
With body at the end, it compares only the outline and the colors below the chin (for steps where there is no head or hair yet).
If the model has no face parts yet, the comparison of the face is skipped. If a value is outside the limits (limits.json), it exits with 1.
"""

import json
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # do not write into the tools folder
import places  # noqa: F401 it sets the location of the cache, so import it before numba
import cv2
import numba
import numpy as np

TYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Glb:
    def __init__(self, path):
        data = Path(path).read_bytes()
        n = struct.unpack_from("<I", data, 12)[0]
        self.g, self.blob, self.size = json.loads(data[20 : 20 + n]), data[28 + n :], len(data)

    def view(self, i, dtype, count, offset=0):
        return np.frombuffer(self.blob, dtype, count, self.g["bufferViews"][i].get("byteOffset", 0) + offset)

    def read(self, i):
        a = self.g["accessors"][i]
        w = WIDTH[a["type"]]
        if "bufferView" in a:
            out = self.view(a["bufferView"], TYPES[a["componentType"]], a["count"] * w, a.get("byteOffset", 0)).reshape(-1, w)
        else:
            out = np.zeros((a["count"], w), TYPES[a["componentType"]])
        if "sparse" in a:
            s, out = a["sparse"], out.copy()
            k = self.view(s["indices"]["bufferView"], TYPES[s["indices"]["componentType"]], s["count"])
            out[k] = self.view(s["values"]["bufferView"], TYPES[a["componentType"]], s["count"] * w).reshape(-1, w)
        return out

    def image(self, texture):
        v = self.g["images"][self.g["textures"][texture]["source"]]["bufferView"]
        n = self.g["bufferViews"][v]["byteLength"]
        im = cv2.imdecode(self.view(v, "u1", n), cv2.IMREAD_UNCHANGED)
        return im if im.shape[2] == 4 else np.dstack([im, np.full(im.shape[:2], 255, np.uint8)])

    def colored(self, material):
        """The texture of a material (1 white pixel if there is none) and the color it is multiplied by (ratios of blue, green and red). baseColorFactor is linear, so it is converted to sRGB, like the texture."""
        pbr = material["pbrMetallicRoughness"]
        tex = self.image(pbr["baseColorTexture"]["index"]) if "baseColorTexture" in pbr else np.full((1, 1, 4), 255, np.uint8)
        return tex, linear_to_srgb(pbr.get("baseColorFactor", (1, 1, 1))[:3])[::-1].copy()

    def parts(self):
        """[(node, material name, vertices, faces, UV, weights, deltas of the expressions, material)]"""
        for node in self.g["nodes"]:
            if "mesh" not in node:
                continue
            mesh = self.g["meshes"][node["mesh"]]
            names = mesh.get("extras", {}).get("targetNames", [])
            for p in mesh["primitives"]:
                at = p["attributes"]
                m = self.g["materials"][p["material"]]
                moves = {n: self.read(t["POSITION"]) for n, t in zip(names, p.get("targets", []))}
                yield node["name"], m["name"], self.read(at["POSITION"]), self.read(p["indices"]).reshape(-1, 3).astype(np.int64), self.read(at["TEXCOORD_0"]), (self.read(at["JOINTS_0"]), self.read(at["WEIGHTS_0"])), moves, m

    def folded(self, material):
        """The area (m²) of the faces of one material that point opposite to the vertex normals. Where the surface is folded over, the outline of the back side comes out to the front."""
        total = 0.0
        for p in (p for m in self.g["meshes"] for p in m["primitives"] if self.g["materials"][p["material"]]["name"] == material):
            v, n = (self.read(p["attributes"][k]).astype(float) for k in ("POSITION", "NORMAL"))
            f = self.read(p["indices"]).reshape(-1, 3).astype(np.int64)
            c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]) / 2
            total += np.linalg.norm(c[(c * n[f].sum(1)).sum(1) < 0], axis=1).sum()
        return total


@numba.njit(cache=True)
def fill(xy, depth, f, uv, tex, color, frame, z, cutout, cover=None, opacity=1.0):
    """Paint with an orthographic projection. Only the nearest faces remain.

    With cover, the faces are see-through: they are laid over the image in the order they are given, where nothing painted before is in front, and cover collects how much they hide of what is behind (0 to 1).
    """
    h, w = z.shape
    th, tw = tex.shape[:2]
    for t in range(len(f)):
        a, b, c = f[t]
        x0, y0, x1, y1, x2, y2 = xy[a, 0], xy[a, 1], xy[b, 0], xy[b, 1], xy[c, 0], xy[c, 1]
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:
            continue
        for y in range(max(0, int(np.ceil(min(y0, y1, y2) - 0.5))), min(h, int(max(y0, y1, y2) + 0.5))):
            for x in range(max(0, int(np.ceil(min(x0, x1, x2) - 0.5))), min(w, int(max(x0, x1, x2) + 0.5))):
                px, py = x + 0.5, y + 0.5
                k1 = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / area
                k2 = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / area
                k0 = 1 - k1 - k2
                if k0 < 0 or k1 < 0 or k2 < 0:
                    continue
                d = k0 * depth[a] + k1 * depth[b] + k2 * depth[c]
                if d <= z[y, x]:
                    continue
                u = min(tw - 1, max(0, int((k0 * uv[a, 0] + k1 * uv[b, 0] + k2 * uv[c, 0]) * tw)))
                v = min(th - 1, max(0, int((k0 * uv[a, 1] + k1 * uv[b, 1] + k2 * uv[c, 1]) * th)))
                if cutout and tex[v, u, 3] < 128:
                    continue
                if cover is None:
                    z[y, x] = d
                    for i in range(3):
                        frame[y, x, i] = tex[v, u, i] * color[i]
                else:
                    hides = tex[v, u, 3] / 255 * opacity
                    cover[y, x] += (1 - cover[y, x]) * hides
                    for i in range(3):
                        frame[y, x, i] += (tex[v, u, i] * color[i] - frame[y, x, i]) * hides


def linear_to_srgb(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


FAINT = 0.1  # see-through parts that hide less than this ratio of what is behind them are too faint to be part of the shape


def paint(glb, across, up, toward, box, scale, skip=(), expression=None, back=(0, 0, 0)):
    """box: (horizontal start, vertical top, horizontal end, vertical bottom) (m). back: the color seen behind see-through parts that have nothing else behind them. Returns the painted image and a mask of the painted places."""
    w, h = round((box[2] - box[0]) * scale), round((box[1] - box[3]) * scale)
    frame, z, cover = np.full((h, w, 3), back, np.float32), np.full((h, w), -np.inf), np.zeros((h, w))
    clear = []
    for node, name, v, f, uv, _, moves, m in glb.parts():
        if node in skip:
            continue
        v = v.astype(float)
        if expression and expression in moves:
            v = v + moves[expression]
        tex, color = glb.colored(m)
        xy = np.stack([(v @ across - box[0]) * scale, (box[1] - v @ up) * scale], 1)
        if not m.get("doubleSided"):
            p = xy[f]
            area = (p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 2, 0] - p[:, 0, 0]) * (p[:, 1, 1] - p[:, 0, 1])
            f = f[area < 0]
        far = v @ toward
        if m.get("alphaMode") == "BLEND" and len(f):
            near = far[f].mean(1)
            f = f[np.argsort(near, kind="stable")]
            order = m.get("extensions", {}).get("VRMC_materials_mtoon", {}).get("renderQueueOffsetNumber", 0)
            opacity = m["pbrMetallicRoughness"].get("baseColorFactor", (1, 1, 1, 1))[3]
            clear.append(((order, near.mean()), (xy, far, f, uv.astype(float), tex, color), float(opacity)))
        else:
            fill(xy, far, f, uv.astype(float), tex, color, frame, z, m.get("alphaMode") == "MASK")
    # Like on the screen, the see-through parts come after all others, from the back to the front
    for _, part, opacity in sorted(clear, key=lambda c: c[0]):
        fill(*part, frame, z, False, cover, opacity)
    made = np.isfinite(z) | (cover > FAINT)
    frame[~made] = 0
    return frame.clip(0, 255).astype(np.uint8), made


def contour(mask):
    return mask & ~cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)


def lab(im):
    return cv2.cvtColor(im.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


def outline(a, b, mm):
    """The distance (mm) between the outlines of two shapes. The mean, and the value at the top 5%."""
    d = []
    for p, q in ((a, b), (b, a)):
        far = cv2.distanceTransform((~contour(q)).astype(np.uint8), cv2.DIST_L2, 5)
        d.append(far[contour(p)])
    d = np.concatenate(d) * mm
    return d.mean(), np.percentile(d, 95)


def verdict(values, limits):
    """Print the values next to their limits (upper limits) and return True if even one is outside."""
    return judge(values, [{"for": [k], "max": v} for k, v in limits.items()])


def limits(kind, config):
    """The limits shared by all characters (limits.json), with the exceptions in the character's settings added on top. An exception needs a reason (why)."""
    own = config.get("limits", {}).get(kind, [])
    assert all(r.get("why") for r in own), "write the reason (why) for each exception to the limits"
    return [*own, *json.loads((Path(__file__).parent / "limits.json").read_text())[kind]]


def written(rule):
    """The limit in words."""
    low, high = rule.get("min"), rule.get("max")
    return f"{low} or more" if high is None else f"{high} or less" if low is None else f"{low} to {high}"


def judge(values, rules):
    """Print the values next to their limits and return True if even one is outside. A value is a number or (number, place).

    A value that is not finite could not be measured. It never passes, even without a limit on that side.
    Exceptions are looked at first. After that, the limit that matches the name in most detail is used.
    """
    bad = False
    for name, value in values.items():
        value, where = value if isinstance(value, tuple) else (value, "")
        rule = max((r for r in rules if all(p in name for p in r["for"])), key=lambda r: ("why" in r, len(r["for"])), default={})
        measured = np.isfinite(value)
        ok = measured and rule.get("min", -np.inf) <= value <= rule.get("max", np.inf)
        bad |= not ok
        print(f"{'  ' if ok else '✗ '}{name}: " + (f"{value:.4g}" if measured else f"could not be measured ({value})") + (f" (limit {written(rule)})" if rule else "") + (f" {where}" if where else ""))
    return bad


def like(color):
    """A function that picks the pixels whose tint is close to the iris color (#rrggbb). The tint is the pixel minus the average of its 3 colors, and both its direction and its strength are looked at.

    The direction may differ by up to 45 degrees. If pixels were picked by strength alone, a search for a green iris would also hit chestnut hair or shaded skin, whose direction is different.
    The strength starts at 0.45 times that of the iris color. If it is lowered too much, dark pixels with a hint of the iris color at the edge of the lashes get mixed in (at 0.35, a matching model went outside the limits with blue and orange irises).
    For an iris with a weak tint (strength below 50), it starts at 0.38 times. The half in the shade of the upper eyelid does not reach 0.45 times (a green iris with strength 27 could be read at 0.37 to 0.40. Blue is 76 and orange is 144).
    """
    want = np.array([int(color[i : i + 2], 16) for i in (5, 3, 1)], float)
    want -= want.mean()
    strong = np.linalg.norm(want)
    least = (0.38 if strong < 50 else 0.45) * strong

    def pick(q):
        d = q - q.mean(-1, keepdims=True)
        along = d @ want / strong  # strength in the direction of the iris tint
        return (along > least) & (along > np.cos(np.pi / 4) * np.linalg.norm(d, axis=-1))

    return pick


def alone(mask, middle):
    """Remove shapes that are cut off at the left or right end of the frame and do not reach the middle column. In the turnaround, the fingertips of the next figure sometimes enter the frame."""
    _, label = cv2.connectedComponents(mask.astype(np.uint8))
    near = set(np.unique(label[:, [0, -1]])) - set(np.unique(label[:, middle]))
    return mask & ~np.isin(label, list(near - {0}))


SPECK = 400  # pixels of the turnaround. Smaller pieces and holes are dust or gaps between hair tips
SAME = 0.8  # the ratio of a closed place that must be open in the opposite view. In the drawings of 4 characters, a real gap has 0.92 and white hair, clothes and shoes have less than 0.5


def through(plain, views):
    """The places inside the outlines of the drawn figures where the background shows, such as between an arm and the body. plain: where the turnaround has a color close to the background.

    White clothes and hair can have exactly the color of the background, so the color cannot tell them apart. But the outline from the opposite direction is the same outline, mirrored. So a place where the figure in the opposite view leaves the background open is not the body in this view either.
    A place that is closed in both views is told by a point inside it, in open of the settings.
    """
    _, label, stats, centers = cv2.connectedComponentsWithStats(plain.astype(np.uint8), connectivity=4)  # 0 is what is not plain
    outside = {*label[0], *label[-1], *label[:, 0], *label[:, -1]} - {0}
    told = set()
    for x, y in (p for v in views.values() for p in v.get("open", [])):
        assert 0 <= y < plain.shape[0] and 0 <= x < plain.shape[1] and plain[y, x], f"the point {[x, y]} in open of the settings does not have the color of the background"
        told.add(label[y, x])
    found, empty = np.isin(label, list(told)), np.isin(label, list(outside | told))
    middles = np.array([v["middle"] for v in views.values()])
    pairs = [next((o["middle"] for o in views.values() if np.allclose(o["across"], np.negative(v["across"]))), None) for v in views.values()]
    for i in {*np.flatnonzero(stats[:, 4] > SPECK)} - outside - told - {0}:
        x, y, w, h, size = stats[i]
        view = np.abs(middles - centers[i][0]).argmin()
        if pairs[view] is None:
            continue
        place = label[y : y + h, x : x + w] == i
        rows, columns = np.nonzero(place)
        mirrored = np.round(middles[view] + pairs[view] - (columns + x)).astype(int)
        inside = (mirrored >= 0) & (mirrored < plain.shape[1])
        if empty[rows[inside] + y, mirrored[inside]].sum() > SAME * size:
            found[y : y + h, x : x + w] |= place
    return found


def views(glb, art, folder, sheets, made, under):
    """Comparison with the turnaround. With under, compares only what is below the chin."""
    sheet = cv2.imread(str(folder / art["image"]))
    k = art["metres_per_pixel"]
    ground = art["ground"]
    out = {}
    back = np.median(sheet[5:40, 5:200].reshape(-1, 3), 0)
    tall = (ground - np.flatnonzero((np.abs(sheet.astype(int) - back).sum(2) > 40).sum(1) > 20)[0]) * k  # height including the hair
    iris = like(art["face"]["iris"])
    seen = through(np.abs(sheet.astype(int) - back).sum(2) <= 40, art["views"])
    for name, v in art["views"].items():
        across, toward = np.array(v["across"], float), np.array(v["toward"], float)
        half, top = tall * (0.40 if across[0] else 0.18), tall + 0.05
        x0, x1 = round(v["middle"] - half / k), round(v["middle"] + half / k)
        y0 = round(ground - top / k)
        design = sheet[y0 : ground + 8, x0:x1]
        want = (np.abs(design.astype(int) - back).sum(2) > 40).astype(np.uint8)
        # White clothes are close to the background color, so fill the enclosed places, except those where the background shows
        shapes, _ = cv2.findContours(want, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        want = cv2.drawContours(np.zeros_like(want), [c for c in shapes if cv2.contourArea(c) > SPECK], -1, 1, -1).astype(bool) & ~seen[y0 : ground + 8, x0:x1]
        want = alone(want, round(v["middle"]) - x0)
        box = ((x0 - v["middle"]) * k, (ground - y0) * k, (x1 - v["middle"]) * k, -8 * k)
        frame, got = paint(glb, across, np.array([0, 1.0, 0]), toward, box, 1 / k, art["skip"], back=back)
        h, w = min(want.shape[0], got.shape[0]), min(want.shape[1], got.shape[1])
        design, want, frame, got = design[:h, :w], want[:h, :w], frame[:h, :w], got[:h, :w]
        px = (np.arange(w) + x0 - v["middle"]) * k
        # The hands were remade in a direction that is easy to move (thumbs to the front), so do not compare them
        keep = np.ones_like(want)
        if abs(across[0]):
            keep[:, np.abs(px) > art["hands"]] = False
        if under:
            keep[(ground - y0 - np.arange(h)) * k > art["body"]["face"]["marks"]["chin"]] = False
        a, b = want & keep, got & keep
        mean, far = outline(a, b, k * 1000)
        blur = lambda im, m: cv2.GaussianBlur(im.astype(np.float32) * m[..., None], (0, 0), 6) / np.maximum(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 6), 1e-3)[..., None]
        both = a & b
        de = np.linalg.norm(lab(blur(design, both)) - lab(blur(frame, both)), axis=2)[both]
        out[name] = {"overlap": (a & b).sum() / (a | b).sum(), "outline error (mean mm)": mean, "outline error (95% mm)": far, "color difference (median ΔE)": np.median(de)}
        if made and "face" in v:  # Profile: the areas of skin and iris that are visible and not hidden by hair. The median of the outline and the colors alone does not show when hair covers the face
            low, high = v["face"]
            row = slice(ground - y0 - round(high / k), ground - y0 - round(low / k))
            skin = lambda q: (q[row][..., 2].astype(int) - q[row][..., 0] > 14) & (q[row][..., 2] > 200)
            p, q = skin(design), skin(frame)
            # The iris is counted only around the eye landmarks, because hair or clothes may have the same color as the iris. The shadow of the bangs also looks the same color, so places near the nose tip (hair tips that hang in front of the forehead) are left out
            marks = art["body"]["face"]["marks"]
            eye = np.array(marks["eye"])[:, 1]
            up = (ground - y0 - np.arange(h)) * k
            near = np.outer((up > eye.min() - 0.005) & (up < eye.max() + 0.005), (px * across[2] > marks["tip"] - 0.05) & (px * across[2] < marks["tip"] - 0.02))
            out[name] |= {"profile skin overlap": (p & q).sum() / max(1, (p | q).sum()), "profile visible iris area ratio": (iris(frame) & near).sum() / max(1, (iris(design) & near).sum())}
        mix = np.full((h, w, 3), 255, np.uint8)
        mix[a & b], mix[a & ~b], mix[b & ~a] = (225, 215, 215), (60, 60, 230), (230, 140, 40)
        flat = np.where(got[..., None], frame, 255).astype(np.uint8)
        sheets.append(np.hstack([design, flat, mix]))
    return out


def lines(design, frame):
    """Where the mouth line is, in the design sheet and in the model.

    A line 1 or 2 pixels wide is mixed with the skin beside it, so how dark it gets depends on its width. So the limit is 0.4 of the way from the skin to the darkest place of the design sheet, and the same limit is used for the model. At half of the way, a line of 1 pixel that lies evenly on 2 rows is lost. If nothing in the design sheet is clearly darker than the skin, there is no line.
    Dots are left out by their length, because leaving out what is thin would leave out the line too.
    """
    p, q = (m.astype(int).sum(2) for m in (design, frame))
    skin = np.median(p)
    limit = skin - 0.4 * (skin - p.min()) if skin - p.min() > 200 else -1
    out = []
    for m in (p < limit, q < limit):
        _, label, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
        out.append(m & np.isin(label, np.flatnonzero(stats[:, 2:4].max(1) >= 5)))
    return out


def face(glb, art, folder, sheets):
    """Comparison with the face design sheet. Picks out the iris, lashes and mouth by color and compares their positions."""
    f = art["face"]
    im = cv2.imread(str(folder / f["image"]))
    k = f["metres_per_pixel"]
    x0, y0, x1, y1 = f["box"]
    design = im[y0:y1, x0:x1]
    box = ((x0 - f["middle"]) * k, f["chin"] + (f["chin_row"] - y0) * k, (x1 - f["middle"]) * k, f["chin"] + (f["chin_row"] - y1) * k)
    x, y, z = np.eye(3)
    hidden = [*art["skip"], "Hair"]
    frame, _ = paint(glb, x, y, z, box, 3 / k, hidden)  # the edges in the design sheet are blurred, so draw finely and then reduce
    frame = cv2.resize(frame, (design.shape[1], design.shape[0]), interpolation=cv2.INTER_AREA)
    iris = like(f["iris"])
    dark = lambda q: q.astype(int).sum(2) < 230
    out = {}
    # In the design sheet, the heights and positions of the left and right eyes and the heights of the mouth corners differ. Compare the mouth only on the half on the character's left.
    # The model has them aligned to the middle, so move them back by that amount before comparing
    move = f["eye_shift"]
    wide = lambda pick: lambda *both: [cv2.morphologyEx(pick(q).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool) for q in both]
    for name, pick, (a, b, c, d), (dx, dy) in (("iris", wide(iris), f["eyes"], move), ("lashes", wide(dark), f["eyes"], move), ("mouth line", lines, f["mouth"], (0, 0))):
        p, q = pick(design[b - y0 : d - y0, a - x0 : c - x0], frame[b - y0 + dy : d - y0 + dy, a - x0 + dx : c - x0 + dx])
        if not (p.any() and q.any()):  # not painted yet, or the color is different and it cannot be recognized
            out[name] = {"overlap": 0.0, "center offset (mm)": np.inf, "size difference (mm)": np.inf}
            continue
        middle = lambda m: np.array([np.flatnonzero(m.any(0)).mean(), np.flatnonzero(m.any(1)).mean()])
        size = lambda m: np.array([np.ptp(np.flatnonzero(m.any(0))), np.ptp(np.flatnonzero(m.any(1)))])
        out[name] = {"overlap": (p & q).sum() / max(1, (p | q).sum()), "center offset (mm)": np.linalg.norm(middle(p) - middle(q)) * k * 1000, "size difference (mm)": np.abs(size(p) - size(q)).max() * k * 1000}
    sheets.append(np.hstack([design, frame]))
    return out


def sanity(glb):
    """Defects of the mesh, weights and UV."""
    out = {"triangle count": 0, "degenerate triangle ratio": 0.0, "weight sum error": 0.0, "non-finite values": 0, "UV outside the texture": 0.0, "file size (MB)": glb.size / 1e6}
    thin = 0
    turned = {}
    for _, _, v, f, uv, (_, w), moves, look in glb.parts():
        out["triangle count"] += len(f)
        c = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
        thin += int((c < 1e-11).sum())
        out["weight sum error"] = max(out["weight sum error"], float(np.abs(w.sum(1) - 1).max()))
        out["non-finite values"] += int(sum((~np.isfinite(q)).sum() for q in (v, uv, w, *moves.values())))
        out["UV outside the texture"] = max(out["UV outside the texture"], float(np.maximum(uv - 1, -uv).max()))
        # How much of the surface that faced the front is flipped when an expression moves it. The outline of the back side shows up as fragments
        across = lambda p: np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]) / 2
        rest = across(v)
        facing = rest[:, 2] > 0.5 * np.linalg.norm(rest, axis=1)
        for e, d in moves.items() if not look.get("doubleSided") else ():
            z = across(v + d)[facing, 2]
            turned[e] = turned.get(e, 0) - z[z < 0].sum() * 1e6
    out["area flipped by an expression (max mm²)"] = max(turned.values(), default=0.0)
    out["folded hair strand area (mm²)"] = glb.folded("Hair") * 1e6  # the inner hair that wraps the head is laid facing backward on purpose, so it is not counted
    out["degenerate triangle ratio"] = thin / out["triangle count"]
    return out


def gaps(glb, height, ear):
    """Gaps in the hair. Measures the area (mm²) visible in front from many directions and returns the value of the worst view.

    The scalp above height (m) and the inside of the strands (the back side of the surface) are checked every 30 degrees all the way around × from looking up at 40 degrees to almost straight above.
    The skin above and behind ear (m: a height slightly below the top of the ear, and a depth behind the outer corner of the eye) is checked only from rear views, where the temple in front of the ear and the area behind the ear are visible.
    """
    scale, half = 1000, 0.2
    parts = [(n, v.astype(float), f) for node, n, v, f, *_ in glb.parts() if node in ("Face", "Hair")]
    skin, cover = next((v, f) for n, v, f in parts if n == "Face"), [(v, f) for n, v, f in parts if n.startswith("Hair") and n != "HairBrow"]  # the overlay copy of the eyebrows has no outline, and its back side is not drawn
    above = lambda y, z=np.inf: (skin[0], skin[1][(skin[0][skin[1]][..., 1].min(1) > y) & (skin[0][skin[1]][..., 2].max(1) < z)])
    clear, size = np.full((1, 1, 4), 255, np.uint8), round(2 * half * scale)
    bare, inner, temple = names = ["scalp visible through hair gaps (worst view mm²)", "back side of hair strands (worst view mm²)", "skin around the ears from rear views (worst view mm²)"]
    worst = dict.fromkeys(names, (0.0, ""))
    around = [(up, turn, {bare: above(height), inner: None}) for up in (-40, -20, 0, 30, 60, 85) for turn in range(0, 360, 30)]
    around += [(up, side * turn, {temple: above(*ear)}) for up in (-20, 0, 20) for side in (1, -1) for turn in range(100, 151, 10)]
    for up, turn, looks in around:
        a, e = np.radians([turn, up])
        across, toward = np.array([np.cos(a), 0, -np.sin(a)]), np.array([np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e)])

        def draw(v, f):
            xy = np.stack([(v @ across + half) * scale, (half - (v - [0, height - 0.04, 0]) @ np.cross(toward, across)) * scale], 1)
            z = np.full((size, size), -np.inf)
            side = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]) @ toward
            fill(xy, v @ toward, f[side > 0], np.zeros((len(v), 2)), clear, np.ones(3), np.zeros((size, size, 3), np.float32), z, False)
            return z

        front = np.max([draw(v, f) for _, v, f in parts], 0)
        for name, part in looks.items():
            if part is None:
                seen = np.max([draw(v, f[:, ::-1]) for v, f in cover], 0) > front + 1e-4
            else:
                z = draw(*part)
                seen = np.isfinite(z) & (z >= front - 1e-5)
            wide = cv2.morphologyEx(seen.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).sum() * (1000 / scale) ** 2  # thin lines of pixels at the edges are not counted
            worst[name] = max(worst[name], (float(wide), f"yaw {turn}°, pitch {up}°"))
    return worst


def leaks(glb, height):
    """The area (mm²) where see-through hair has no skin or hair directly behind it. There, the background outside the body, a hood farther away or the hair on the opposite side shows through the hair.

    Looks from every 20 degrees all the way around × -25, 0 and 30 degrees up and down, centered on height (m), and returns the value of the worst view.
    """
    scale, half, near = 1000, 0.2, 0.030  # near: the distance within which something behind counts as "directly behind" (m)
    size = round(2 * half * scale)
    clear, solid = [], []
    for _, name, v, f, uv, _, _, m in glb.parts():
        if m.get("alphaMode") == "BLEND":
            if name.startswith("Hair"):
                tex = glb.image(m["pbrMetallicRoughness"]["baseColorTexture"]["index"])
                clear.append((v.astype(float), f, uv.astype(float), np.repeat(tex[..., 3:], 4, 2)))
        else:
            solid.append((v.astype(float), f, uv.astype(float), np.full((1, 1, 4), 255, np.uint8)))
    worst = (0.0, "")
    for up in (-25, 0, 30) if clear else ():
        for turn in range(0, 360, 20):
            a, e = np.radians([turn, up])
            across, toward = np.array([np.cos(a), 0, -np.sin(a)]), np.array([np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e)])

            def draw(parts):
                frame, z = np.zeros((size, size, 3), np.float32), np.full((size, size), -np.inf)
                for v, f, uv, tex in parts:
                    xy = np.stack([(v @ across + half) * scale, (half - (v - [0, height, 0]) @ np.cross(toward, across)) * scale], 1)
                    side = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]) @ toward
                    fill(xy, v @ toward, f[side > 0], uv, tex, np.ones(3), frame, z, False)
                return frame[..., 0], z

            (alpha, front), (_, back) = draw(clear), draw(solid)
            seen = np.isfinite(front) & (front > back) & (alpha < 250) & (back < front - near)
            wide = cv2.morphologyEx(seen.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).sum() * (1000 / scale) ** 2
            worst = max(worst, (float(wide), f"yaw {turn}°, pitch {up}°"))
    return {"background seen through hair (worst view mm²)": worst}


STRENGTHS = (0.05, 0.10, 0.15, 0.25, 0.40, 0.50, 0.75, 1.0)  # Strengths of an expression. The shapes partway are straight lines between the start and the end, and can have flaws of their own


def brows(glb):
    """Whether the overlay copy of the eyebrows shown over the hair is in front of the bangs, also partway through an expression. Returns the worst value of the ratio of the eyebrow shape that the bangs hide. Models without the copy are not measured.

    Looking only at the points of the copy misses points that went outside the bangs and places that shrank away. So for each pixel of the eyebrow shape seen from the front (the eyebrows on the skin), it compares whether the eyebrow or the hair is nearest.
    """
    parts = {k: [(v.astype(float), f, moves) for _, n, v, f, _, _, moves, _ in glb.parts() if n in names] for k, names in {"brow": ("Brow",), "overlay": ("HairBrow",), "hair": ("Hair",)}.items()}
    if not all(parts.values()):
        return {}
    scale, clear = 4000, np.full((1, 1, 4), 255, np.uint8)
    p = np.concatenate([v + d for v, _, moves in parts["brow"] for d in (0, *moves.values())])
    low, high = p.min(0) - 0.002, p.max(0) + 0.002
    size = tuple(np.ceil((high - low)[1::-1] * scale).astype(int))

    def draw(name, e=None, k=0.0):
        z = np.full(size, -np.inf)
        for v, f, moves in parts[name]:
            v = v + moves[e] * k if e in moves else v
            fill(np.stack([(v[:, 0] - low[0]) * scale, (high[1] - v[:, 1]) * scale], 1), v[:, 2], f, np.zeros((len(v), 2)), clear, np.ones(3), np.zeros((*size, 3), np.float32), z, False)
        return z

    hair, worst = draw("hair"), (0.0, "")
    for e in parts["overlay"][0][2]:
        for k in STRENGTHS:
            skin = draw("brow", e, k)
            hidden = np.isfinite(skin) & (hair > np.maximum(skin, draw("overlay", e, k)))
            hidden = cv2.morphologyEx(hidden.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))  # thin lines of pixels at the edges are not counted
            worst = max(worst, (float(hidden.sum() / np.isfinite(skin).sum()), f"{e} {k:.0%}"))
    return {"eyebrow ratio hidden by bangs (worst expression and strength)": worst}


def main(model, config, result, picture=None, part=None):
    config = Path(config)
    art = json.loads(config.read_text())
    glb = Glb(model)
    sheets = []
    assert part in (None, "body"), "the only area that can be passed is `body`"
    made = part is None and any(n["name"] == "Face" for n in glb.g["nodes"] if "mesh" in n)
    if not made and part is None:
        print("  there is no face yet, so it is not compared")
    report = {"turnaround": views(glb, art, config.parent, sheets, made, part is not None), "face": face(glb, art, config.parent, sheets) if made else {}, "mesh and weights": sanity(glb)}
    if made and {"scalp", "temple"} & art["face"].keys():  # only for characters that set the height above which the scalp must not show. When the hair is tied, scalp easily stays visible behind the bangs
        report["hair"] = gaps(glb, art["face"]["scalp"], art["face"]["temple"])
    if made:
        report["hair"] = report.get("hair", {}) | leaks(glb, art["face"]["chin"] + 0.12) | brows(glb)
    flat = {}

    def walk(tree, at):
        for k, v in tree.items():
            walk(v, [*at, k]) if isinstance(v, dict) else flat.__setitem__(" / ".join([*at, k]), v if isinstance(v, tuple) else float(v))

    walk(report, [])
    bad = judge(flat, limits("design", art))
    Path(result).write_text(json.dumps({k: round(v[0] if isinstance(v, tuple) else v, 5) for k, v in flat.items()}, ensure_ascii=False, indent=1) + "\n")
    if picture:
        wide = max(s.shape[1] for s in sheets)
        cv2.imwrite(picture, np.vstack([cv2.copyMakeBorder(s, 0, 12, 0, wide - s.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)) for s in sheets]))
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
