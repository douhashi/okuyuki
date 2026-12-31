"""Compares numerically whether a rebuilt VRM has the same shape and the same textures as the VRM that was kept.

On a different type of CPU, the last digit of matrix calculations and the way PNGs are compressed change. So the file hash changes even when the shape and the textures are the same. For this reason, the lengths of the arrays, the faces, the bones, the texture pixels and
the JSON structure must match exactly, and floating-point numbers must be within the tolerances below.
"""

import json
import struct
from pathlib import Path

import cv2
import numpy as np

JSON_FLOAT = 1e-6  # floating-point numbers in the JSON (the range of the vertices and so on)
MORPH = "morph deltas"
LIMITS = {"POSITION": 1e-6, "NORMAL": 1e-4, "TEXCOORD_0": 1e-6, "WEIGHTS_0": 1e-6, MORPH: 1e-6}  # positions and deltas are in m
EXACT = ("nodes", "skins", "materials")  # items whose floating-point numbers must also match exactly


class Report:
    """The differences found, and the largest difference of each kind."""

    def __init__(self):
        self.bad, self.most, self.broken = [], {}, False  # broken: the array lengths differ, or something that must match exactly differs

    def same(self, name, ok):
        if not ok:
            self.bad.append(f"{name} differs")
            self.broken = True

    def close(self, kind, name, a, b, limit):
        """Compare arrays of floating-point numbers. Non-finite values are not accepted, even if both have them in the same place."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        if a.shape != b.shape:
            return self.same(f"the number of values in {name}", False)
        gap = float(np.abs(a - b).max(initial=0))
        if not gap <= limit:
            self.bad.append(f"the difference in {name}, {gap:.3g}, is over the tolerance {limit:g}")
        self.most[kind] = max(gap, self.most.get(kind, 0.0))


def opened(path):
    """The JSON and the binary part of a GLB."""
    data = Path(path).read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20 : 20 + size]), data[28 + size :]


def tree(a, b, at, out, exact=False):
    """Compare the JSON from the root. Under exact, floating-point numbers must match exactly too."""
    if type(a) is not type(b):
        out.same(at, False)
    elif isinstance(a, dict):
        if a.keys() != b.keys():
            return out.same(f"the list of items in {at}", False)
        for k in a:
            tree(a[k], b[k], f"{at}.{k}", out, exact or k in EXACT)
    elif isinstance(a, list):
        if len(a) != len(b):
            return out.same(f"the number of items in {at}", False)
        for k, (x, y) in enumerate(zip(a, b)):
            tree(x, y, f"{at}[{k}]", out, exact)
    elif isinstance(a, float) and not exact:
        out.close("JSON floating-point numbers", at, a, b, JSON_FLOAT)
    else:
        out.same(at, a == b)


def kinds(g):
    """The numbers of the bufferViews that are compared as floating-point numbers, with their kind and name."""
    found = {}
    for mesh in g["meshes"]:
        for p in mesh["primitives"]:
            for key, i in p["attributes"].items():
                if key in LIMITS:
                    found[g["accessors"][i]["bufferView"]] = key, f"{mesh['name']} {key}"
            for target in p.get("targets", []):
                for i in target.values():  # Only the vertices that move are stored (moved in vrm.py)
                    found[g["accessors"][i]["sparse"]["values"]["bufferView"]] = MORPH, f"{mesh['name']} {MORPH}"
    return found


def shape(g, images):
    """The JSON without the values that depend on the compressed length of the PNGs (the length of the textures, and the positions shifted after them)."""
    views = [{key: v for key, v in view.items() if key != "byteOffset" and not (key == "byteLength" and k in images)} for k, view in enumerate(g["bufferViews"])]
    return {**g, "bufferViews": views, "buffers": len(g["buffers"])}


def part(g, data, k):
    view = g["bufferViews"][k]
    start = view.get("byteOffset", 0)
    return data[start : start + view["byteLength"]]


def pixels(png):
    return cv2.imdecode(np.frombuffer(png, "u1"), cv2.IMREAD_UNCHANGED)


def compare(kept, made):
    """The differences found between two VRM paths, and the largest differences (Report)."""
    out = Report()
    (a, x), (b, y) = opened(kept), opened(made)
    images = {i["bufferView"]: i["name"] for i in a["images"]}
    tree(shape(a, images), shape(b, images), "JSON", out)
    if out.broken:  # If the array lengths differ, the contents cannot be compared
        return out
    floats = kinds(a)
    for k in range(len(a["bufferViews"])):
        p, q = part(a, x, k), part(b, y, k)
        if k in images:
            u, v = pixels(p), pixels(q)
            out.same(f"texture {images[k]}", u is not None and v is not None and u.dtype == v.dtype and np.array_equal(u, v))
        elif k in floats:
            kind, name = floats[k]
            out.close(kind, name, np.frombuffer(p, "<f4"), np.frombuffer(q, "<f4"), LIMITS[kind])
        else:
            out.same(f"the data of bufferView {k} (faces or bones)", p == q)
    return out
