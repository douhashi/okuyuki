"""Puts the modeled meshes, bones, expressions and swinging parts together into a VRM 1.0.

The vertices stay in the pose of the design sheets (an A-pose with the arms lowered), and only the bones are placed in the T-pose. inverseBindMatrices contains the difference between the two.
"""

import json
import struct
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import terms

SIDES = ("left", "right")
FINGERS = {f: ["Metacarpal", "Proximal", "Distal"] if f == "Thumb" else ["Proximal", "Intermediate", "Distal"] for f in ("Thumb", "Index", "Middle", "Ring", "Little")}
CENTER = ["hips", "spine", "chest", "upperChest", "neck", "head"]
LIMBS = ["Shoulder", "UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot", "Toes", "Eye"]
HUMAN = CENTER + [s + b for s in SIDES for b in [*LIMBS, *(f + j for f, js in FINGERS.items() for j in js)]]


class Skeleton:
    """The bones in the pose of the design sheets. In the order they were added, a parent comes first."""

    def __init__(self):
        self.names, self.parent, self.at = [], {}, {}

    def add(self, name, parent, at):
        assert name not in self.at and (parent is None or parent in self.at), name
        self.names.append(name)
        self.parent[name], self.at[name] = parent, np.asarray(at, float)

    def index(self, name):
        return self.names.index(name)

    def flip(self):
        """The order of the bones with left and right swapped (used to mirror the weights)."""
        swap = lambda n: n.replace("left", "right") if n.startswith("left") else n.replace("right", "left")
        return [self.index(swap(n)) for n in self.names]

    def children(self, name):
        return [n for n in self.names if self.parent[n] == name]


def arc(a, b):
    """The matrix that turns the direction a to b by the shortest way."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), a @ b
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def turn(axis, degrees):
    """The rotation matrix around an axis."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    t = np.radians(degrees)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * k + (1 - np.cos(t)) * k @ k


def about(point, r):
    m = np.eye(4)
    m[:3, :3] = r
    m[:3, 3] = point - r @ point
    return m


def t_pose(sk, tips, clavicle=0.0, palm=0.0, toes=0.0, legs=0.0, level=(1, 0, 0)):
    """Compute, for each bone, the matrix that moves it from the pose of the design sheets to the T-pose of VRM (arms straight to the sides, palms down, legs straight down).

    clavicle: the angle by which the collarbones are kept raised. palm: the angle by which the hand turns around the axis of the forearm (from the palm direction in the design sheets to facing down).
    toes: the angle by which the feet open outward in the design sheets. The feet are turned back by this angle to point to the front. If they are not, it adds to the opening of the feet in the motions.
    legs: the angle by which the legs are kept open, outward from straight down. The distance between the feet in the motions is made for narrow shoes, so for wide shoes open the legs by this much, so that the left and right do not overlap.
    level: the direction from the left wrist to the base of the middle finger. In the reference hand the bones are closer to the back of the hand, so if it were made exactly horizontal, the palm would tilt forward.
    """
    m = {n: np.eye(4) for n in sk.names}
    pos = lambda n: (m[n] @ np.r_[sk.at[n], 1])[:3]

    def move(name, t):
        m[name] = t @ m[name]
        for c in sk.children(name):
            move(c, t)

    for side, sign in (("left", 1), ("right", -1)):
        end = lambda b: (m[b] @ np.r_[tips[b], 1])[:3]
        move(side + "Shoulder", about(pos(side + "Shoulder"), turn((0, 0, 1), sign * clavicle)))
        out = np.array([sign, 0, 0.0])
        for bone, child in (("UpperArm", "LowerArm"), ("LowerArm", "Hand")):
            a = pos(side + bone)
            move(side + bone, about(a, arc(pos(side + child) - a, out)))
        move(side + "Hand", about(pos(side + "Hand"), turn((sign, 0, 0), palm)))
        a = pos(side + "Hand")
        move(side + "Hand", about(a, arc(pos(side + "MiddleProximal") - a, np.multiply(level, (sign, 1, 1)))))
        for f, js in FINGERS.items():
            to = np.array([sign, 0, 0.9]) if f == "Thumb" else out
            for k, j in enumerate(js):
                a = pos(side + f + j)
                b = pos(side + f + js[k + 1]) if k < 2 else end(side + f + j)
                move(side + f + j, about(a, arc(b - a, to)))
        for bone, child in (("UpperLeg", "LowerLeg"), ("LowerLeg", "Foot")):
            a = pos(side + bone)
            r = arc(pos(side + child) - a, turn((0, 0, 1), sign * legs) @ np.array([0, -1.0, 0]))
            move(side + bone, about(a, r))
            move(side + child, about(pos(side + child), r.T))
        move(side + "Foot", about(pos(side + "Foot"), turn((0, 1, 0), -sign * toes)))
    return m


def png(image):
    ok, data = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 9])
    assert ok
    return data.tobytes()


class Writer:
    """A container to which glTF parts are added."""

    def __init__(self):
        self.blob = bytearray()
        self.g = {"asset": {"version": "2.0", "generator": f"{terms.generator()} sculpt"}, "scene": 0, "bufferViews": [], "accessors": [], "nodes": [], "meshes": [], "materials": [], "textures": [], "images": [], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]}

    def view(self, data):
        self.blob += b"\0" * (-len(self.blob) % 4)
        self.g["bufferViews"].append({"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data)})
        self.blob += data
        return len(self.g["bufferViews"]) - 1

    def accessor(self, a, kind, bounds=False):
        types = {np.dtype("f4"): 5126, np.dtype("u2"): 5123, np.dtype("u4"): 5125}
        item = {"bufferView": self.view(a.tobytes()), "componentType": types[a.dtype], "count": len(a), "type": kind}
        if bounds:
            item |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
        self.g["accessors"].append(item)
        return len(self.g["accessors"]) - 1

    def moved(self, d):
        """The deltas of an expression. Only the vertices that move are written."""
        k = np.flatnonzero(np.abs(d).max(1) > 1e-6)
        if not len(k):
            k = np.array([0])
        values = d[k].astype("f4")
        full = np.zeros((1, 3)) if len(k) < len(d) else np.zeros((0, 3))
        bounds = np.concatenate([values, full])
        self.g["accessors"].append({
            "componentType": 5126, "count": len(d), "type": "VEC3", "min": bounds.min(0).tolist(), "max": bounds.max(0).tolist(),
            "sparse": {"count": len(k), "indices": {"bufferView": self.view(k.astype("u4").tobytes()), "componentType": 5125}, "values": {"bufferView": self.view(values.tobytes())}},
        })
        return len(self.g["accessors"]) - 1

    def texture(self, name, image):
        return self.textures({name: image})[name]

    def textures(self, images):
        """Add the textures {name: image} and return {name: texture number}. The compression takes long and does not use Python, so the images are compressed side by side."""
        with ThreadPoolExecutor() as pool:
            packed = list(pool.map(png, images.values()))
        ids = {}
        for name, data in zip(images, packed):
            self.g["images"].append({"name": name, "mimeType": "image/png", "bufferView": self.view(data)})
            self.g["textures"].append({"sampler": 0, "source": len(self.g["images"]) - 1})
            ids[name] = len(self.g["textures"]) - 1
        return ids

    def save(self, path):
        self.g["buffers"] = [{"byteLength": len(self.blob)}]
        text = json.dumps({k: v for k, v in self.g.items() if v != []}, ensure_ascii=False, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        blob = bytes(self.blob) + b"\0" * (-len(self.blob) % 4)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob)))
            f.write(struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def linear(rgb):
    """Turn an sRGB color (0 to 255) into glTF factors (linear)."""
    c = np.asarray(rgb, float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).round(5).tolist()


def material(w, name, look):
    """An MToon material. look: texture (texture number), color, shade (the factor of the shade color), shift, toony, outline (thickness in m, color), line (the texture for the outline thickness), alpha, order."""
    color = linear(look.get("color", (255, 255, 255)))
    pbr = {"baseColorFactor": [*color, look.get("opacity", 1.0)], "metallicFactor": 0, "roughnessFactor": 1}
    mtoon = {
        "specVersion": "1.0", "transparentWithZWrite": False, "renderQueueOffsetNumber": look.get("order", 0),
        "shadeColorFactor": [round(c * s, 5) for c, s in zip(color, linear(look.get("shade", (255, 255, 255))))],
        "shadingShiftFactor": look.get("shift", -0.1), "shadingToonyFactor": look.get("toony", 0.9), "giEqualizationFactor": 0.9,
        "matcapFactor": [0, 0, 0], "parametricRimColorFactor": linear(look.get("rim", (0, 0, 0))), "parametricRimFresnelPowerFactor": look.get("rim_power", 5.0), "parametricRimLiftFactor": 0, "rimLightingMixFactor": 1,
        "outlineWidthMode": "none", "outlineWidthFactor": 0, "outlineColorFactor": [0, 0, 0], "outlineLightingMixFactor": 0,
    }
    if "texture" in look:
        pbr["baseColorTexture"] = {"index": look["texture"]}
        mtoon["shadeMultiplyTexture"] = {"index": look["texture"]}
    if "outline" in look:
        width, rgb = look["outline"]
        mtoon |= {"outlineWidthMode": "worldCoordinates", "outlineWidthFactor": width, "outlineColorFactor": linear(rgb)}
        if "line" in look:
            mtoon["outlineWidthMultiplyTexture"] = {"index": look["line"]}
    w.g["materials"].append({"name": name, "pbrMetallicRoughness": pbr, "alphaMode": look.get("alpha", "OPAQUE"), "doubleSided": look.get("double", False), "extensions": {"VRMC_materials_mtoon": mtoon, "KHR_materials_unlit": {}}})
    return len(w.g["materials"]) - 1


def one_eyed(parts, expressions):
    """Add blinkLeft and blinkRight to the parts and the expressions: the blink, split at the middle of the face (x = 0). left and right are the character's own.

    Every model has them without modeling anything more. The vertices of a blink are all to the left or right of the middle, so the two add up to the blink.
    """
    if "blink" not in expressions:
        return parts, expressions
    assert "show" not in expressions["blink"], "a material shown only with the blink cannot be split into left and right. Move it with the vertices instead"
    sides = {"blinkLeft": 1, "blinkRight": -1}
    halves = lambda m, moves: {e: moves["blink"] * (m.v[:, :1] * side > 0) for e, side in sides.items()} if "blink" in moves else {}
    return {node: [(mat, m, moves | halves(m, moves)) for mat, m, moves in items] for node, items in parts.items()}, expressions | {e: {} for e in sides}


def export(path, meta, sk, tips, parts, looks, textures, expressions, springs, twists, clavicle=0.0, palm=0.0, toes=0.0, legs=0.0, level=(1, 0, 0), look_at=(9.0, 6.0)):
    """parts: {node name: [(material name, Mesh, {expression: deltas})]}. a of a Mesh has uv and W (the weights in the order of the bones. Bones that were added after the part was made may be missing at the end. Their weight is 0).

    meta: name, authors and terms of use (meta in terms.py)
    springs: {"colliders": {group: [(bone, position, radius, end position or None)]}, "chains": [(name, [bones], [settings for each bone], [groups])]}
    twists: [(helper bone, original bone, ratio)]
    """
    parts, expressions = one_eyed(parts, expressions)
    w = Writer()
    rest = t_pose(sk, tips, clavicle, palm, toes, legs, level)
    at = {n: (rest[n] @ np.r_[sk.at[n], 1])[:3] for n in sk.names}
    for n in sk.names:
        p = sk.parent[n]
        node = {"name": n, "translation": (at[n] - (at[p] if p else 0)).round(7).tolist()}
        if sk.children(n):
            node["children"] = [sk.index(c) for c in sk.children(n)]
        w.g["nodes"].append(node)
    for helper, source, share in twists:
        w.g["nodes"][sk.index(helper)]["extensions"] = {"VRMC_node_constraint": {"specVersion": "1.0", "constraint": {"roll": {"source": sk.index(source), "rollAxis": "X", "weight": share}}}}
    inverse = []
    for n in sk.names:
        m = rest[n].copy()
        m[:3, 3] -= at[n]
        inverse.append(m.T.astype("f4"))
    w.g["skins"] = [{"joints": list(range(len(sk.names))), "inverseBindMatrices": w.accessor(np.stack(inverse).reshape(-1, 16), "MAT4"), "skeleton": 0}]
    images = w.textures(textures)
    ids = {}
    for k, look in looks.items():
        ids[k] = material(w, k, look | {t: images[look[t]] for t in ("texture", "line") if t in look})
    roots = [sk.index(n) for n in sk.names if sk.parent[n] is None]
    binds = {e: [] for e in expressions}
    for node, items in parts.items():
        prims, targets = [], [e for e in expressions if any(e in moves for _, _, moves in items)]
        for mat, m, moves in items:
            # Faces that are collapsed and invisible, at hair tips or the ends of folds, are not written
            size = np.linalg.norm(np.cross(m.v[m.f[:, 1]] - m.v[m.f[:, 0]], m.v[m.f[:, 2]] - m.v[m.f[:, 0]]), axis=1)
            full = np.pad(m.a["W"], ((0, 0), (0, len(sk.names) - m.a["W"].shape[1])))
            order = np.argsort(-full, axis=1)[:, :4]
            weight = np.take_along_axis(full, order, 1)
            weight = weight / weight.sum(1, keepdims=True)
            weight[weight < 0.004] = 0
            weight = (weight / weight.sum(1, keepdims=True)).astype("f4")
            prim = {
                "attributes": {
                    "POSITION": w.accessor(m.v.astype("f4"), "VEC3", True), "NORMAL": w.accessor(m.n.astype("f4"), "VEC3"),
                    "TEXCOORD_0": w.accessor(m.a["uv"].astype("f4"), "VEC2"),
                    "JOINTS_0": w.accessor(np.where(weight > 0, order, 0).astype("u2"), "VEC4"), "WEIGHTS_0": w.accessor(weight, "VEC4"),
                },
                "indices": w.accessor(m.f[size > 1e-10].astype("u4").ravel(), "SCALAR"), "material": ids[mat],
            }
            if targets:
                prim["targets"] = [{"POSITION": w.moved(moves.get(e, np.zeros_like(m.v)))} for e in targets]
            prims.append(prim)
        mesh = {"name": node, "primitives": prims}
        if targets:
            mesh |= {"extras": {"targetNames": targets}, "weights": [0] * len(targets)}
        w.g["meshes"].append(mesh)
        w.g["nodes"].append({"name": node, "mesh": len(w.g["meshes"]) - 1, "skin": 0})
        roots.append(len(w.g["nodes"]) - 1)
        for k, e in enumerate(targets):
            binds[e].append({"node": len(w.g["nodes"]) - 1, "index": k, "weight": 1.0})
    w.g["scenes"] = [{"nodes": roots}]

    preset = {}
    for e, how in expressions.items():
        preset[e] = {"isBinary": False, "morphTargetBinds": binds[e], "overrideBlink": how.get("blink", "none"), "overrideLookAt": "none", "overrideMouth": how.get("mouth", "none")}
        if "show" in how:  # materials shown only with this expression
            preset[e]["materialColorBinds"] = [{"material": ids[m], "type": "color", "targetValue": [*linear(looks[m].get("color", (255, 255, 255))), a]} for m, a in how["show"].items()]
    preset["neutral"] = {"isBinary": False, "overrideBlink": "none", "overrideLookAt": "none", "overrideMouth": "none"}

    colliders, groups, index = [], [], {}
    for group, items in springs["colliders"].items():
        mine = []
        for bone, center, radius, tail in items:
            # The colliders are placed in the pose of the design sheets and moved to the T-pose together with the bones
            local = lambda p: ((rest[bone] @ np.r_[p, 1])[:3] - at[bone]).round(6).tolist()
            shape = {"offset": local(center), "radius": radius}
            shape = {"sphere": shape} if tail is None else {"capsule": shape | {"tail": local(tail)}}
            colliders.append({"node": sk.index(bone), "shape": shape})
            mine.append(len(colliders) - 1)
        index[group] = len(groups)
        groups.append({"name": group, "colliders": mine})
    chains = [{"name": n, "joints": [{"node": sk.index(b), "gravityDir": [0, -1, 0], **param} for b, param in zip(bones, params)], "colliderGroups": [index[c] for c in touch]} for n, bones, params, touch in springs["chains"]]

    eye = (at["leftEye"] + at["rightEye"]) / 2 - at["head"]
    horizontal, vertical = ({"inputMaxValue": 60, "outputScale": s} for s in look_at)
    w.g["extensions"] = {
        "VRMC_vrm": {
            "specVersion": "1.0",
            "meta": meta,
            "humanoid": {"humanBones": {b: {"node": sk.index(b)} for b in HUMAN}},
            "expressions": {"preset": preset},
            "lookAt": {"type": "bone", "offsetFromHeadBone": eye.round(6).tolist(), "rangeMapHorizontalInner": horizontal, "rangeMapHorizontalOuter": horizontal, "rangeMapVerticalDown": vertical, "rangeMapVerticalUp": vertical},
        },
        "VRMC_springBone": {"specVersion": "1.0", "colliders": colliders, "colliderGroups": groups, "springs": chains},
    }
    w.g["extensionsUsed"] = ["VRMC_vrm", "VRMC_springBone", "VRMC_node_constraint", "VRMC_materials_mtoon", "KHR_materials_unlit"]
    w.save(path)
