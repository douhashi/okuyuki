// Checks, with turnarounds drawn from the shared head itself, that face_fit.py reads the width of the face beyond lines of hair and beside hands and ears, keeps the chin tip in place even where the side views show the neck beside it, and stops with the reason when there is too little to fit. The tool runs as a command, so what is checked is its exit code, what it prints and the file it writes.
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, beforeAll, expect, test } from "vitest";
import { ROOT } from "../places.ts";

// 1 pixel is 1 mm, and the chin tip is at 1.4 m. The front view has the outline of the head in the color of skin, and the side views have its profile
const script = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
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
from face_fit import EAR, landmarks, load
from quality import Glb

K, GROUND, CHIN = 0.001, 1700, 1.4
NECK = 20  # how far the neck reaches to the front in the side views (pixels)
SKIN, HAIR = (190, 205, 240), (90, 70, 80)
MIDDLES = {"front": 250, "left": 750, "back": 1250, "right": 1750}
ACROSS = {"front": [1, 0, 0], "left": [0, 0, -1], "back": [-1, 0, 0], "right": [0, 0, 1]}
HEAD = ROOT / "reference/vroid/head.glb"
v, f, _ = load(HEAD)["skin"]
at = landmarks(v, f)
v = v + [0, CHIN - v[at["chin"], 1], 0]
links = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
front, center = links[(v[links, 2] > EAR).all(1)], links[(np.abs(v[links, 0]) < 0.012).all(1)]
row = lambda y: GROUND - round(y / K)


def cut(y, links, axis):
    """How far the edges reach along the axis where they cross height y."""
    a, b = v[links[:, 0]], v[links[:, 1]]
    cross = (a[:, 1] < y) != (b[:, 1] < y)
    a, b = a[cross], b[cross]
    return (a + (b - a) * ((y - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None])[:, axis].max()


def draw(name, case):
    """The turnaround and its settings. Returns half the width that was drawn, in mm, for each height where the tool prints it."""
    im = np.full((1800, 2000, 3), 220, np.uint8)
    for r in range(100, GROUND):
        y = (GROUND - r) * K
        if y >= 1.6:
            continue
        half, deep = (round(cut(y, *k) / K) for k in ((front, 0), (center, 2))) if y > CHIN + K / 2 else (30, NECK)
        left, right = (NECK if y < CHIN + case.get("neck", {}).get(k, 0) + K / 2 else deep for k in ("left", "right"))
        im[r, 250 - half : 250 + half] = SKIN if y > 1.37 else HAIR
        im[r, 1190:1310] = HAIR
        im[r, 750 - left : 810] = im[r, 1690 : 1750 + right] = SKIN
    for x0, y0, x1, y1, thick in case.get("lines", []):
        cv2.line(im, (250 + round(x0 / K), row(y0)), (250 + round(x1 / K), row(y1)), HAIR, thick)
    for color, key in ((SKIN, "skin"), (HAIR, "hair")):
        for left, low, right, high in case.get(key, []):
            im[row(high) : row(low), 250 + round(left / K) : 250 + round(right / K)] = color
    for ahead, low, high in case.get("profile", []):
        im[row(high) : row(low), 750 - round(ahead / K) : 750] = im[row(high) : row(low), 1750 : 1750 + round(ahead / K)] = SKIN
    cv2.imwrite(f"{name}.png", im)
    marks = {"low": 1.407, "ear": 1.45, "brow": 1.51, "nose": v[at["nose"], 1], "mouth": v[at["lip"], 1], "chin": CHIN, "eye": v[at["eye"], :2].tolist(), "tip": v[at["nose"], 2]} | case.get("marks", {})
    art = {"image": f"{name}.png", "metres_per_pixel": K, "ground": GROUND, "views": {k: {"middle": m, "across": ACROSS[k]} for k, m in MIDDLES.items()}, "body": {"face": {"marks": marks}}}
    Path(f"{name}.json").write_text(json.dumps(art))
    return {f"{y:.2f}": cut(y, front, 0) * 1000 for y in (1.43, 1.44, 1.45, 1.46)}


def receding(path):
    """Writes the shared head with its chin tip moved 20 mm to the back."""
    data, glb = bytearray(HEAD.read_bytes()), Glb(HEAD)
    skin = next(n["mesh"] for n in glb.g["nodes"] if n["name"] == "skin")
    i = glb.g["meshes"][skin]["primitives"][0]["attributes"]["POSITION"]
    p, a = glb.read(i).copy(), glb.g["accessors"][i]
    tip = (p[:, 1] < p[at["chin"], 1] + 0.004) & (np.abs(p[:, 0]) < 0.01) & (p[:, 2] > 0.03)
    p[tip, 2] -= 0.02
    start = len(data) - len(glb.blob) + glb.g["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)
    data[start : start + p.nbytes] = p.tobytes()
    path.write_bytes(data)
    return path


def chin(path):
    """The depth of the chin tip of the reference that was written (mm)."""
    return float(np.load(path)["skin/v"][at["chin"], 2]) * 1000


def ahead(path):
    """How far the chin tip of the reference that was written is ahead of the profile just above it (mm)."""
    p = np.load(path)["skin/v"]
    p = p[(np.abs(p[:, 0]) < 0.005) & (p[:, 2] > 0)]
    y = p[:, 1] - CHIN
    return float(p[y < 0.010, 2].max() - p[(y > 0.012) & (y < 0.020), 2].max()) * 1000


def fit(item):
    name, case = item
    drawn, out = draw(name, case), Path(f"{name}.npz")
    head = receding(Path(f"{name}.glb")) if case.get("receding") else HEAD
    p = subprocess.run([sys.executable, ROOT / "tools/sculpt/face_fit.py", f"{name}.json", head, out], capture_output=True, text=True)
    return name, {"code": p.returncode, "out": p.stdout, "error": p.stderr, "drawn": drawn, "ahead": ahead(out) if out.exists() else None, "chin": chin(out) if out.exists() else None}


cases = json.loads(Path("cases.json").read_text())
with ThreadPoolExecutor(4) as pool:
    print(json.dumps(dict(pool.map(fit, cases.items()))))
`;

type Box = [left: number, low: number, right: number, high: number];
interface Case {
  /** Lines of hair: from (x, height) to (x, height), and the thickness in pixels. */
  lines?: [x: number, y: number, x: number, y: number, thick: number][];
  /** Patches of skin or hair in the front view (m). */
  skin?: Box[];
  hair?: Box[];
  /** Skin that sticks out in the side views: how far to the front, from which height to which. */
  profile?: [ahead: number, low: number, high: number][];
  /** How far above the chin tip each side view shows only the neck (m). */
  neck?: { left?: number; right?: number };
  /** Fit the shared head with its chin tip moved 20 mm to the back. */
  receding?: boolean;
  marks?: { low?: number; ear?: number; brow?: number };
}
const HAND: Box = [0.085, 1.42, 0.115, 1.47];
const EAR: Box = [-0.092, 1.445, -0.08, 1.475];
const RIGHT = [0.03, 1.428, 0.075, 1.475, 2] as const;
const LEFT = [-0.03, 1.428, -0.075, 1.475, 2] as const;
const cases = {
  plain: {},
  "both sides": { lines: [[...LEFT], [...RIGHT]] },
  "one side": { lines: [[...RIGHT]] },
  "a thick line": {
    lines: [
      [0.03, 1.43, 0.06, 1.48, 5],
      [-0.03, 1.43, -0.06, 1.48, 5],
    ],
  },
  "a hand and an ear": { skin: [HAND, EAR] },
  "lines, a hand and an ear": {
    lines: [[...LEFT], [...RIGHT]],
    skin: [HAND, EAR],
  },
  "hair over the middle at some heights": {
    hair: [[-0.012, 1.437, 0.012, 1.447]],
  },
  "low near the chin": { marks: { low: 1.40335 } },
  "chin out in the side views": {
    marks: { low: 1.4005 },
    profile: [[0.085, 1.4, 1.409]],
  },
  "neck 3 mm above the chin": {
    marks: { low: 1.401 },
    neck: { left: 0.003, right: 0.003 },
  },
  "neck 5 mm above the chin": {
    marks: { low: 1.401 },
    neck: { left: 0.005, right: 0.005 },
  },
  "neck 11 mm above the chin": {
    marks: { low: 1.401 },
    neck: { left: 0.011, right: 0.011 },
  },
  "neck in the left view only": {
    marks: { low: 1.401 },
    neck: { left: 0.005 },
  },
  "neck in the right view only": {
    marks: { low: 1.401 },
    neck: { right: 0.005 },
  },
  "neck and brow too close": {
    marks: { low: 1.401, brow: 1.43 },
    neck: { left: 0.011, right: 0.011 },
  },
  "neck and brow just far enough": {
    marks: { low: 1.401, brow: 1.4382 },
    neck: { left: 0.011, right: 0.011 },
  },
  "a chin moved to the back": { receding: true },
  "ear too low": { marks: { low: 1.407, ear: 1.425 } },
  "just too close": { marks: { low: 1.407, ear: 1.4309 } },
  "just far enough": { marks: { low: 1.407, ear: 1.4312 } },
  "ear under low": { marks: { low: 1.42, ear: 1.4 } },
  "no skin in the middle": { hair: [[-0.012, 1.434, 0.012, 1.48]] },
  "brow too low": { marks: { brow: 1.415 } },
  "brow under low": { marks: { brow: 1.4 } },
} satisfies Record<string, Case>;
type Name = keyof typeof cases;
type Result = {
  code: number;
  out: string;
  error: string;
  /** Half the width that was drawn (mm), for each height. */
  drawn: Record<string, number>;
  ahead: number | null;
  /** The depth of the chin tip that was written (mm). */
  chin: number | null;
};

const at = mkdtempSync(join(tmpdir(), "face-fit-"));
let results: Record<Name, Result>;
beforeAll(() => {
  writeFileSync(join(at, "faces.py"), script);
  writeFileSync(join(at, "cases.json"), JSON.stringify(cases));
  results = JSON.parse(
    execFileSync("uv", ["run", "faces.py"], {
      cwd: at,
      env: { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at },
      encoding: "utf8",
    }),
  );
}, 300_000);
afterAll(() => rmSync(at, { recursive: true }));

/** Half the width of the fitted face (mm), for each height where it is fitted to the front view. */
const fitted = ({ out }: Result) =>
  Object.fromEntries(
    [...out.matchAll(/height (1\.4[3-6]): .*fitting ([\d.]+)mm/g)].map(
      ([, y, half]) => [y, Number(half)],
    ),
  );

test.each<Name>([
  "plain",
  "both sides",
  "one side",
  "a thick line",
  "a hand and an ear",
  "lines, a hand and an ear",
])("the width is that of the whole face, within 1 mm: %s", (name) => {
  const got = results[name];
  expect(got.code, got.out + got.error).toBe(0);
  const half = fitted(got);
  expect(Object.keys(half)).toEqual(Object.keys(got.drawn));
  for (const [y, drawn] of Object.entries(got.drawn))
    expect(Math.abs(half[y] - drawn), `at ${y} m`).toBeLessThan(1);
});

test("a face without lines gives the same values as before", () => {
  for (const name of ["plain", "a hand and an ear"] as const) {
    const { out } = results[name];
    expect(out).toContain("outline error (mean): 0.2548 ");
    expect(out).toContain("profile error (mean): 0.1492 ");
    expect(fitted(results[name])).toEqual({
      1.43: 54.3,
      1.44: 63.5,
      1.45: 69.8,
      1.46: 74.2,
    });
  }
});

test("the heights where hair hides the middle of the face are left out", () => {
  const got = results["hair over the middle at some heights"];
  expect(got.code, got.out + got.error).toBe(0);
  for (const [y, drawn] of Object.entries(got.drawn))
    expect(Math.abs(fitted(got)[y] - drawn), `at ${y} m`).toBeLessThan(1);
});

test("the chin tip stays in place even if low is near it", () => {
  const got = results["low near the chin"];
  expect(got.code, got.out + got.error).toBe(0);
  expect(got.ahead).toBeLessThan(5);
  expect(results.plain.ahead).toBeLessThan(5);
});

test("a reference whose chin sticks out fails", () => {
  const got = results["chin out in the side views"];
  expect(got.ahead).toBeGreaterThan(5);
  expect(got.code, got.out + got.error).toBe(1);
  expect(got.out).toMatch(/^✗ chin ahead of the profile above it: /m);
});

test.each<[name: Name, from: string]>([
  ["neck 3 mm above the chin", "1.4050"],
  ["neck 5 mm above the chin", "1.4070"],
  ["neck 11 mm above the chin", "1.4130"],
  ["neck in the left view only", "1.4070"],
  ["neck in the right view only", "1.4070"],
])(
  "the heights where a side view shows the neck do not pull the chin to the back: %s",
  (name, from) => {
    const got = results[name];
    expect(got.code, got.out + got.error).toBe(0);
    expect(
      Math.abs(Number(got.chin) - Number(results.plain.chin)),
    ).toBeLessThan(1);
    expect(got.out).toMatch(
      new RegExp(`^the profile line is fitted from ${from} m up, .*neck`, "m"),
    );
  },
);

test("nothing is left out of the profile line when the side views show no neck there", () => {
  for (const name of ["plain", "low near the chin"] as const)
    expect(results[name].out).not.toContain("neck");
});

test("a reference whose chin is too far back fails, by that value only", () => {
  expect(results.plain.code).toBe(0);
  const got = results["a chin moved to the back"];
  expect(got.code, got.out + got.error).toBe(1);
  expect(got.out.match(/^✗ .*/gm)).toEqual([
    expect.stringMatching(/^✗ chin tip behind the profile above it: /),
  ]);
});

test.each<[name: Name, shown: string[]]>([
  [
    "ear too low",
    [
      "`low` (1.407 m) and `ear` (1.425 m)",
      "3 heights",
      "5 are needed",
      "Raise `ear` above 1.4310 m, or lower `low` below 1.4010 m",
    ],
  ],
  ["just too close", ["`low` (1.407 m) and `ear` (1.4309 m)", "4 heights"]],
  ["ear under low", ["`low` (1.42 m) and `ear` (1.4 m)", "0 heights"]],
  [
    "no skin in the middle",
    [
      "only 2 of the 9 heights",
      "`low` (1.407 m) and `ear` (1.45 m)",
      "5 are needed",
      "not skin at 1.4350, ",
      "Change `low` or `ear`",
    ],
  ],
  [
    "brow too low",
    [
      "`low` (1.407 m) and `brow` (1.415 m)",
      "5 are needed",
      "Raise `brow` above 1.4320 m",
    ],
  ],
  [
    "neck and brow too close",
    [
      "`brow` (1.43 m)",
      "the neck below 1.4130 m",
      "5 are needed",
      "Raise `brow` above 1.4380 m",
    ],
  ],
  ["brow under low", ["`low` (1.407 m) and `brow` (1.4 m)", "0 points"]],
])(
  "too little to fit stops with the marks, their values, the reason and what to change: %s",
  (name, shown) => {
    const { code, error } = results[name];
    expect(code).toBe(1);
    expect(error).toMatch(/^✗ [^\n]+\n$/); // one line, without a traceback
    for (const words of shown) expect(error).toContain(words);
  },
);

test.each<Name>(["just far enough", "neck and brow just far enough"])(
  "marks just far enough apart are fitted: %s",
  (name) => {
    const got = results[name];
    expect(got.code, got.out + got.error).toBe(0);
  },
);
