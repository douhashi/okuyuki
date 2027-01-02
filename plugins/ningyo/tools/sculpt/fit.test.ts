// Checks, with turnarounds drawn around the shared human body, that fit.py runs to the end when there are no points of the outline to compare, names the body parts without points, passes only when something was measured, and fits the width of the torso to the drawing or to the widths measured by hand. The tool runs as a command, so what is checked is its exit code and what it prints.
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, beforeAll, expect, test } from "vitest";
import { ROOT } from "../places.ts";

/** The width of the drawn torso (m) at 3 heights, written by hand in the settings where hair hides it. */
const MEASURED: [height: number, width: number][] = [
  [1.08, 0.266],
  [1.12, 0.262],
  [1.16, 0.268],
];

// GNM Body is a 75 MB download, so a small one with 3 body shape components (wider, deeper, and a wider torso on the same bones) is made from the shared reference and put where the tool looks for the download.
// 1 pixel is 2 mm. The figure is a box 48 cm wide in every view, which hides the whole body below the neck, or the torso of the shared body, drawn narrower in the front and back views
const script = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "triangle==20250106", "numba==0.62.1"]
# ///
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(os.environ["NINGYO_ROOT"])
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools/sculpt"))
import cv2
import numpy as np
from fit import CHILD
from gnm_reference import CENTER, FINGERS, SIDE, vrm_name

K, GROUND = 0.002, 950
SKIN, CLOTHES = (190, 205, 240), (60, 60, 60)
MIDDLES = {"front": 300, "left": 900, "back": 1500, "right": 2100}
ACROSS = {"front": [1, 0, 0], "left": [0, 0, -1], "back": [-1, 0, 0], "right": [0, 0, 1]}
NARROW = 0.88  # the drawn width of the torso, as a ratio of the shared body
HAIR = 0.2  # half the width of the hair, which joins the torso on both sides (m)
body = np.load(ROOT / "reference/gnm/gnm.npz")
names, v, joints = [str(n) for n in body["joint_names"]], body["vertices"], body["joints"]
at = dict(zip(names, joints.tolist()))
triangles = np.load(ROOT / "reference/gnm/faces.npz")["triangles"].astype(int)
torso = body["weights"][:, [names.index(n) for n in ("hips", "spine", "chest", "upperChest")]].sum(1) > 0.6
edges = np.concatenate([triangles[:, k] for k in ([0, 1], [1, 2], [2, 0])])
edges = edges[torso[edges].all(1)]


def section(vertices, height, axis):
    """Both ends of the torso on the axis, where the plane at the height cuts it."""
    a, b = vertices[edges[:, 0]], vertices[edges[:, 1]]
    cut = (a[:, 1] < height) != (b[:, 1] < height)
    a, b = a[cut], b[cut]
    found = a[:, axis] + (b - a)[:, axis] * (height - a[:, 1]) / (b - a)[:, 1]
    return found.min(), found.max()


def small():
    """The small body, in the form of gnm_body.npz."""
    sides = ("left", "right")
    original = {vrm_name(j): j for j in [*CENTER, *(f"{s}_{j}" for s in sides for j in [*SIDE, *(f"finger_{f}_{i}" for f in FINGERS for i in (1, 2, 3, 4))])]}
    parent = {"hips": None} | {c: p for p, c in CHILD.items()}
    for s in sides:
        parent |= {s + "Eye": "head", s + "Shoulder": "upperChest", s + "UpperLeg": "hips"} | {s + f + js[0]: s + "Hand" for f, js in FINGERS.values()}
    return {
        "joint_names": [original[n] for n in names],
        "joint_parent_indices": [names.index(parent[n]) if parent[n] else -1 for n in names],
        "template_vertex_positions": v,
        "template_joint_positions": joints,
        "identity_names": ["skel_0", "body_0", "body_1"],
        "vertex_identity_basis": np.stack([v * [0.02, 0, 0], v * [0, 0, 0.03], v * [0.08, 0, 0] * torso[:, None]]).astype(np.float32),
        "joint_identity_basis": np.stack([joints * [0.02, 0, 0], joints * [0, 0, 0.03], joints * 0]),
        "skinning_weights": body["weights"].T,
        "vertex_group_names": ["skin", "mouth_sock"],
        "vertex_groups": np.array([np.ones(len(v)), np.zeros(len(v))]),
        "triangles": triangles,
    }


def draw(name, case):
    """The turnaround and its settings."""
    im = np.full((1000, 2400, 3), 220, np.uint8)

    def box(middle, half, low, high, color):
        im[GROUND - round(high / K) : GROUND - round(low / K), middle - round(half / K) : middle + round(half / K)] = color

    for view, middle in MIDDLES.items():
        if "figure" not in case:
            box(middle, 0.24, 0, 1.5, CLOTHES)
            continue
        axis = int(np.flatnonzero(ACROSS[view])[0])
        for row in range(GROUND - round(1.3 / K), GROUND - round(0.9 / K)):
            ends = np.array(section(v, (GROUND - row) * K, axis)) * ACROSS[view][axis] * (NARROW if axis == 0 else 1)
            im[row, middle + round(ends.min() / K) : middle + round(ends.max() / K)] = CLOTHES
        if case["figure"] == "torso and hair" and axis == 0:
            box(middle, HAIR, 0.9, 1.3, CLOTHES)
    if "neck" in case:
        box(MIDDLES["front"], case["neck"], at["neck"][1], at["neck"][1] + 0.1, SKIN)
    cv2.imwrite(f"{name}.png", im)
    art = {"image": f"{name}.png", "metres_per_pixel": K, "ground": GROUND, "views": {k: {"middle": m, "across": ACROSS[k]} for k, m in MIDDLES.items()}, "body": {"face": {"marks": {}}, "fit": case["fit"], "parts": {}}}
    Path(f"{name}.json").write_text(json.dumps(art))


def fit(item):
    name, case = item
    draw(name, case)
    p = subprocess.run([sys.executable, ROOT / "tools/sculpt/fit.py", f"{name}.json", "bones.py", f"{name}.npz"], capture_output=True, text=True, env=os.environ | {"HOME": str(Path("home").resolve())})
    made = np.load(f"{name}.npz")
    wide = [float(np.subtract(*section(made["vertices"], y, 0)[::-1])) for y in ${JSON.stringify(MEASURED.map(([height]) => height))}]
    return name, {"code": p.returncode, "out": p.stdout, "error": p.stderr, "parameters": made["parameters"].tolist(), "scale": float(made["scale"]), "widths": wide}


Path("home/.cache/ningyo").mkdir(parents=True)
np.savez("home/.cache/ningyo/gnm_body.npz", **small())
Path("bones.py").write_text(f"from types import SimpleNamespace\\n\\n\\ndef build():\\n    return SimpleNamespace(at={at}), {{}}\\n")
cases = json.loads(Path("cases.json").read_text())
with ThreadPoolExecutor(3) as pool:
    print(json.dumps(dict(pool.map(fit, cases.items()))))
`;

interface Case {
  /** body.fit of the settings. */
  fit: Record<
    string,
    {
      range: [number, number];
      cloth?: number;
      widths?: typeof MEASURED;
    }
  >;
  /** Half the width of the skin of the neck (m). Without it, no skin is visible. */
  neck?: number;
  /** What is drawn in place of the box. */
  figure?: "torso" | "torso and hair";
}
const torso = { range: [0.9, 1.1], cloth: 0.006 } satisfies Case["fit"][string];
const waist = { range: [1.08, 1.17] } satisfies Case["fit"][string];
const cases = {
  "everything hidden": { fit: { torso } },
  "nothing to fit": { fit: {} },
  "only the neck visible": { fit: { torso }, neck: 0.068 },
  "legs hidden": { fit: { torso, legs: { range: [0.2, 0.5] } } },
  "torso visible": { fit: { torso: waist }, figure: "torso" },
  "torso beside hair": { fit: { torso: waist }, figure: "torso and hair" },
  "torso beside hair, measured by hand": {
    fit: { torso: { ...waist, widths: MEASURED } },
    figure: "torso and hair",
  },
} satisfies Record<string, Case>;
interface Result {
  code: number;
  out: string;
  error: string;
  /** The body shape components and the overall size. */
  parameters: number[];
  scale: number;
  /** The width of the fitted torso at the heights of MEASURED (m). */
  widths: number[];
}

const at = mkdtempSync(join(tmpdir(), "fit-"));
let results: Record<keyof typeof cases, Result>;
beforeAll(() => {
  writeFileSync(join(at, "bodies.py"), script);
  writeFileSync(join(at, "cases.json"), JSON.stringify(cases));
  results = JSON.parse(
    execFileSync("uv", ["run", "bodies.py"], {
      cwd: at,
      env: { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at },
      encoding: "utf8",
    }),
  );
}, 300_000);
afterAll(() => rmSync(at, { recursive: true }));

const INSIDE = "    torso: it is inside the clothes\n";
const UNREAD =
  "    neck: no outline could be read from the turnaround to compare\n";

test.each<[name: keyof typeof cases, parts: string, table: string]>([
  ["everything hidden", "torso, neck", INSIDE + UNREAD],
  ["nothing to fit", "neck", UNREAD],
])(
  "no points at all fails with the names of the parts: %s",
  (name, parts, table) => {
    const { code, out, error } = results[name];
    expect(error).toBe(""); // no traceback and no warning
    expect(code, out).toBe(1);
    expect(out.match(/^✗ .*$/gm)).toEqual([
      `✗ outline error (mean mm): could not be measured (nan) (limit 3.0 or less) no points to compare: ${parts}`,
    ]);
    expect(out).toContain("Outline error: could not be measured\n");
    expect(out).toContain(table);
  },
);

test("a part without points is named, and the other parts decide", () => {
  const { code, out, error } = results["only the neck visible"];
  expect(error).toBe("");
  expect(code, out).toBe(0);
  expect(out).toContain(INSIDE);
  expect(out).toMatch(/^ {4}neck: mean [\d.]+mm, max /m);
  expect(out).toMatch(/Outline error: max [\d.]+mm$/m);
});

/** The line that names the parts whose width was never used. */
const unused = (name: keyof typeof cases) =>
  results[name].out.match(/^ {2}no left-right width to fit: (.*?) \(/m)?.[1];

/** The largest difference (mm) between the fitted torso and the widths measured by hand. */
const apart = (name: keyof typeof cases) =>
  Math.max(
    ...MEASURED.map(
      ([, width], i) => Math.abs(results[name].widths[i] - width) * 1000,
    ),
  );

test("without widths in the settings, the body is the same as before they could be written", () => {
  const { code, out, error, parameters, scale, widths } =
    results["torso visible"];
  expect(error).toBe("");
  expect(code, out).toBe(0);
  // Measured with the tool as it was before the setting was added
  const before = [-0.00455, -0.03709, -1.48504];
  expect(parameters).toHaveLength(before.length);
  for (const [i, value] of before.entries())
    expect(parameters[i]).toBeCloseTo(value, 3);
  expect(scale).toBeCloseTo(1.00002, 4);
  for (const [i, value] of [0.26623, 0.26254, 0.26868].entries())
    expect(widths[i]).toBeCloseTo(value, 4);
  expect(unused("torso visible")).toBeUndefined();
});

test("the torso has the widths measured by hand where hair hides its outline", () => {
  const name = "torso beside hair, measured by hand";
  const { code, out, error } = results[name];
  expect(error).toBe("");
  expect(code, out).toBe(0);
  expect(apart(name)).toBeLessThan(2); // 1 pixel. The penalty for going far from human variation holds it back a little
  expect(unused(name)).toBeUndefined();
});

test("a part whose width could never be used is named, and the check still passes", () => {
  const name = "torso beside hair";
  const { code, out, error } = results[name];
  expect(error).toBe("");
  expect(code, out).toBe(0);
  expect(apart(name)).toBeGreaterThan(30); // the body keeps a width of its own
  expect(unused(name)).toBe("torso");
});

test("legs whose width could never be used are named too, and a part that is not fitted is not", () => {
  expect(unused("legs hidden")).toBe("torso, legs");
  expect(unused("nothing to fit")).toBeUndefined();
});
