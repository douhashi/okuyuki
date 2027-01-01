// Checks, with a small face made only of plates, that the range for comparing the head outline (Head in compare.py) fills the eye holes and leaves open the places of the skin that is outside the range. Then runs compare.py as a command on a leg made of a tube, on pieces of cloth with pleats and dents, and on faces made from the shared head.
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";
import { ROOT } from "../places.ts";

// Plates that face the front are placed on a grid (1 cell is 1 cm). The face plate has 4 holes of 20 mm square, and behind them are skin plates that are outside the range
const script = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import numpy as np
from compare import FRAME, MIDDLE, Head

CHIN = 1.5
HOLES = {"eye": (-4, 14), "mouth": (2, 14), "chin": (-4, 8), "ear": (2, 8)}  # the bottom left cell. chin is the chin tip, ear is behind the ear


def sheet(cells, z):
    """A square for each cell (x, y). y is the height from the chin."""
    v = np.array([(x + a, y + b, 0) for x, y in cells for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]) / 100 + (0, CHIN, z)
    f = np.array([[4 * k + i for i in t] for k in range(len(cells)) for t in ((0, 1, 2), (0, 2, 3))])
    return v, f


def join(*parts):
    at = np.cumsum([0, *[len(v) for v, _ in parts]])
    return np.concatenate([v for v, _ in parts]), np.concatenate([f + a for a, (_, f) in zip(at, parts)])


square = lambda name: [(HOLES[name][0] + a, HOLES[name][1] + b) for a in (0, 1) for b in (0, 1)]
gone = {c for name in HOLES for c in square(name)}
face = sheet([(x, y) for x in range(-6, 6) for y in range(6, 20) if (x, y) not in gone], 0.05)
back = sheet([c for name in ("eye", "ear") for c in square(name)], -0.05)  # outside the range because of its depth
tip = sheet(square("chin"), 0.05)
skin = join(face, back, tip)
rest = skin[0].copy()
rest[-len(tip[0]):, 1] = CHIN - 0.02  # outside the range because of its height in the neutral expression
eyes = [sheet(square("eye"), z) for z in (0.03, 0.035)]

head = Head(skin, eyes if sys.argv[1] == "with eyes" else [], rest, CHIN + 0.05, CHIN + 0.25, CHIN)
region = head.region((0, 0), head.depth((0, 0)))
# The pixels at the edge of a hole change with rounding, so look only at the inner 16 mm square
inside = lambda x, y: region[round((FRAME[1] + MIDDLE - y / 100) * 1000) - 18 :, round((x / 100 - FRAME[0]) * 1000) + 2 :][:16, :16]
out = {"filled": {k: inside(*at).mean() for k, at in HOLES.items()}}
if head.eyes:
    out["opened"] = head.opened((0, 0))
print(json.dumps(out))
`;

const timeout = 120_000;
const measure = (eyes: "with eyes" | "without eyes") => {
  const at = mkdtempSync(join(tmpdir(), "compare-"));
  try {
    writeFileSync(join(at, "head.py"), script);
    const out = execFileSync("uv", ["run", join(at, "head.py"), eyes], {
      cwd: at,
      env: { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at },
      encoding: "utf8",
    });
    return JSON.parse(out);
  } finally {
    rmSync(at, { recursive: true });
  }
};

test("even if skin outside the range is seen behind the eyes, the eye holes are filled, and the places at the chin tip and behind the ear stay open", {
  timeout,
}, () => {
  const { filled, opened } = measure("with eyes");
  expect(filled).toEqual({ eye: 1, mouth: 1, chin: 0, ear: 0 });
  expect(Math.abs(opened - 400)).toBeLessThan(20);
});

test("a model without eyes yet can be measured too", { timeout }, () => {
  const { filled } = measure("without eyes");
  expect(filled).toEqual({ eye: 0, mouth: 1, chin: 0, ear: 0 });
});

/** Python: write a model with one node. parts has the vertices and the faces for each material, and the first name is also the name of the node. */
const SAVE = `def save(path, **parts):
    w = Writer()
    pieces = []
    for name, (v, f) in parts.items():
        data = {"POSITION": v, "NORMAL": v, "TEXCOORD_0": v[:, :2], "WEIGHTS_0": np.tile((1, 0, 0, 0), (len(v), 1))}
        p = {k: w.accessor(q.astype("f4"), f"VEC{q.shape[1]}", k == "POSITION") for k, q in data.items()} | {"JOINTS_0": w.accessor(np.zeros((len(v), 4), "u2"), "VEC4")}
        pieces.append({"attributes": p, "indices": w.accessor(f.astype("u4").ravel(), "SCALAR"), "material": material(w, name, {})})
    w.g["meshes"].append({"name": next(iter(parts)), "primitives": pieces})
    w.g["nodes"].append({"name": next(iter(parts)), "mesh": 0})
    w.save(path)
`;

/** Make the settings, a tube as the body reference, and models whose leg is a slightly thicker and wavy tube, also moved away and without faces. */
const LEGS = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88"]
# ///
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import numpy as np
from vrm import Writer, material

ROUND, TALL = 24, 41


def tube(radius, wave=0):
    turn, y = (a.ravel() for a in np.meshgrid(np.arange(ROUND) * 2 * np.pi / ROUND, np.linspace(0, 0.8, TALL)))
    radius = radius + wave * np.sin(60 * y)
    a = np.arange(ROUND * (TALL - 1))
    b = a // ROUND * ROUND + (a + 1) % ROUND
    return np.stack([radius * np.sin(turn), y, radius * np.cos(turn)], 1), np.concatenate([np.stack([a, b, b + ROUND], 1), np.stack([a, b + ROUND, a + ROUND], 1)])


${SAVE}

v, f = tube(0.05)
np.savez("body.npz", vertices=v, triangles=f, weights=np.zeros((len(v), 1)), joint_names=np.array(["head"]))
np.savez("head.npz")
v, f = tube(0.052, 0.003)
v[:, 0] += 0.003
save("leg.vrm", Leg=(v, f))
save("moved.vrm", Leg=(v + (0.5, 0, 0), f))
save("bare.vrm", Leg=(v, f[:0]))
for name, height in (("leg", [0.2, 0.6]), ("outside", [5, 6])):
    part = {"kind": "skin", "materials": ["Leg"], "height": height}
    Path(f"{name}.json").write_text(json.dumps({"body": {"parts": {"shin": part}}}))
`;

/** Compare an area of a model with the reference. script makes both of them and the settings. */
function compared(
  script: string,
  model: string,
  settings: string,
  area: string,
) {
  const at = mkdtempSync(join(tmpdir(), "compare-"));
  const env = { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at };
  try {
    writeFileSync(join(at, "make.py"), script);
    execFileSync("uv", ["run", join(at, "make.py"), model], { cwd: at, env });
    const { status, stdout, stderr } = spawnSync(
      "uv",
      [
        ...["run", join(ROOT, "tools/sculpt/compare.py"), `${model}.vrm`],
        ...["body.npz", "head.npz", `${settings}.json`],
        ...["result.json", "image.png", area],
      ],
      { cwd: at, env, encoding: "utf8" },
    );
    const lines = stdout.trimEnd().split("\n");
    return { code: status, lines, out: stdout + stderr };
  } finally {
    rmSync(at, { recursive: true });
  }
}

const leg = (model: string, settings: string) =>
  compared(LEGS, model, settings, "shin");

test("a body part with a surface to compare gives the same values as before", {
  timeout,
}, () => {
  const { code, lines, out } = leg("leg", "leg");
  expect(code, out).toBe(0);
  // Without the limits and the places
  expect(lines.map((line) => line.split(" (limit")[0])).toEqual([
    "  shin / distance from the reference (mean mm): 3.017",
    "  shin / distance from the reference (95% mm): 7.096",
    "  shin / dent (99.5% mm): 0",
  ]);
});

test.each<[why: string, model: string, settings: string, shown: string]>([
  [
    ...(["has none at the heights", "leg", "outside"] as const),
    "the model has no surface at the heights 5 to 6 m",
  ],
  [
    ...(["has vertices but no faces", "bare", "leg"] as const),
    "the model has no surface at the heights 0.2 to 0.6 m",
  ],
  [
    ...(["is far from the reference", "moved", "leg"] as const),
    "no surface of the model is within 50 mm of the reference at the heights 0.2 to 0.6 m",
  ],
])(
  "a body part without a surface to compare (%s) fails with its name, the reason and the heights",
  {
    timeout,
  },
  (_, model, settings, shown) => {
    const { code, lines, out } = leg(model, settings);
    expect(code, out).toBe(1);
    expect(lines, out).toEqual([`✗ shin: ${shown}`]);
  },
);

/** Make the settings, a flat plate as the body reference, and pieces of cloth in front of it (120 x 80 mm) with pleats, dents or a groove. */
const CLOTHS = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88"]
# ///
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import numpy as np
from vrm import Writer, material

STEP, PITCH = 0.002, 0.024
x, y = np.meshgrid(np.arange(61) * STEP, np.arange(41) * STEP)
turn = x / PITCH % 1
round_, sharp = (1 - np.cos(2 * np.pi * turn)) / 2, np.minimum(turn / 0.8, (1 - turn) / 0.2)  # 0 in the valley, 1 on the ridge


def cloth(z):
    a = np.arange(x.size).reshape(x.shape)
    a, b, c, d = (k.ravel() for k in (a[:-1, :-1], a[:-1, 1:], a[1:, 1:], a[1:, :-1]))
    return np.stack([x, y + 1, z], -1).reshape(-1, 3), np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])


def dent(at):
    """3 mm deep and 20 mm wide, at half the height of the cloth."""
    return -0.0015 * (1 + np.cos(np.pi * np.minimum(np.hypot(x - at, y - 0.04) / 0.010, 1)))


${SAVE}

v, f = cloth(np.full(x.shape, -0.010))
np.savez("body.npz", vertices=v, triangles=f, weights=np.zeros((len(v), 1)), joint_names=np.array(["head"]))
np.savez("head.npz")
Path("cloth.json").write_text(json.dumps({"body": {"parts": {"skirt": {"kind": "clothes", "materials": ["Cloth"]}}}}))
for name, z in {
    "round": 0.004 * round_,
    "round-valley": 0.004 * round_ + dent(2 * PITCH),
    "round-ridge": 0.004 * round_ + dent(2.5 * PITCH),
    "sharp": 0.003 * sharp,
    "sharp-valley": 0.003 * sharp + dent(2 * PITCH),
    "sharp-ridge": 0.003 * sharp + dent(2.8 * PITCH),
    "deeper": 0.004 * round_ - 0.004 * (np.abs(x / PITCH - 2) < 0.5) * (1 - round_),
    "across": 0.004 * round_ - 0.003 * np.exp(-(((y - 0.04) / 0.004) ** 2)),
    "flat-dent": dent(0.06),
    "seam": -0.003 * np.exp(-(((x - 0.06) / 0.004) ** 2)),
    "wavy": 0.002 * round_,
}.items():
    if name == sys.argv[1]:
        save(f"{name}.vrm", Cloth=cloth(z))
`;

const DENT = "skirt / dent (99.5% mm): ";
const cloth = (model: string) => {
  const { code, lines, out } = compared(CLOTHS, model, "cloth", "skirt");
  const line = lines.find((k) => k.slice(2).startsWith(DENT)) ?? "";
  const [x, y] = JSON.parse(line.match(/\[.*\]$/)?.[0] ?? "[]");
  return {
    ...{ code, out, x, y },
    dent: Number.parseFloat(line.slice(2 + DENT.length)),
    failed: lines.filter((k) => k.startsWith("✗")),
  };
};

test.each(["round", "sharp"])(
  "cloth with regular %s pleats 3 to 4 mm deep passes without an exception",
  { timeout },
  (model) => {
    const { code, out } = cloth(model);
    expect(code, out).toBe(0);
  },
);

test.each([
  ["valley", "round", 0.048],
  ["ridge", "round", 0.06],
  ["valley", "sharp", 0.048],
  ["ridge", "sharp", 0.067],
])(
  "a dent 3 mm deep in the %s of %s pleats fails with its place, and is about as deep as on flat cloth",
  { timeout },
  (place, model, at) => {
    const { code, out, x, y, dent, failed } = cloth(`${model}-${place}`);
    expect(code, out).toBe(1);
    expect(failed, out).toEqual([expect.stringContaining(`✗ ${DENT}`)]);
    expect(Math.hypot(x - at, y - 1.04), out).toBeLessThan(0.005);
    expect(Math.abs(dent - 1.208), out).toBeLessThan(0.25);
  },
);

test.each([
  ["a valley 4 mm deeper than the others", "deeper"],
  ["a groove across the pleats", "across"],
])("%s fails too", { timeout }, (_, model) => {
  const { code, out, dent } = cloth(model);
  expect(code, out).toBe(1);
  expect(dent, out).toBeGreaterThan(1);
});

test.each([
  ["a dent 3 mm deep", "flat-dent", 1.208, 1],
  ["a single groove, such as a bad seam", "seam", 1.873, 1],
  ["shallow waves", "wavy", 0.8122, 0],
])(
  "cloth without pleats gives the same value as before (%s)",
  { timeout },
  (_, model, value, status) => {
    const { code, out, dent } = cloth(model);
    expect(code, out).toBe(status);
    expect(dent, out).toBe(value);
  },
);

/** Make the settings and the head reference from the shared head, and models whose face is that head itself, that head with the chin tip pushed to the front, and that head with one large plate at the chin, without a vertex near the center. */
const FACES = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ["NINGYO_ROOT"])
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools/sculpt"))
import numpy as np
from face_fit import landmarks, load, packed
from vrm import Writer, material

CHIN = 1.4
parts = load(ROOT / "reference/vroid/head.glb")
v, f, _ = parts["skin"]
at = landmarks(v, f)
up = CHIN - v[at["chin"], 1]
place = lambda p: p + [0, up, 0]
np.savez("body.npz", vertices=np.eye(3), triangles=np.array([[0, 1, 2]]))
np.savez("head.npz", **packed(parts, place, place))
v = place(v)
marks = {"brow": 1.51, "mouth": v[at["lip"], 1], "chin": CHIN, "eye": v[at["eye"], :2].tolist()}
Path("art.json").write_text(json.dumps({"body": {"parts": {}, "face": {"marks": marks, "low": CHIN + 0.014, "skip": []}}}))


${SAVE}

eyes = {"Sclera": (place(parts["sclera"][0]), parts["sclera"][1]), "Eye": (place(parts["iris"][0]), parts["iris"][1])}
save("same.vrm", Face=(v, f), **eyes)
tip = (v[:, 1] < CHIN + 0.004) & (np.abs(v[:, 0]) < 0.01) & (v[:, 2] > 0.03)
save("ahead.vrm", Face=(v + np.outer(tip, (0, 0, 0.02)), f), **eyes)
hole = (np.abs(v[f][:, :, 0]) < 0.012).any(1) & (np.abs(v[f][:, :, 1] - CHIN - 0.01) < 0.015).any(1) & (v[f][:, :, 2] > 0.03).all(1)
depth = lambda y: np.interp(y, *v[sorted(at["middle"], key=lambda i: v[i, 1])][:, 1:].T)
plate = np.array([(x, y, depth(y)) for y in (CHIN, CHIN + 0.03) for x in (-0.015, 0.015)])
save("coarse.vrm", Face=(np.concatenate([v, plate]), np.concatenate([f[~hole], len(v) + np.array([[0, 1, 3], [0, 3, 2]])])), **eyes)
`;

const CHIN = "head / chin ahead of the profile above it (mm): ";
const face = (model: string) => {
  const { lines, ...got } = compared(FACES, model, "art", "head");
  const chin = lines.find((line) => line.slice(2).startsWith(CHIN));
  return {
    ...got,
    chin: Number.parseFloat(chin?.slice(2 + CHIN.length) ?? ""),
    failed: lines.filter((line) => line.startsWith("✗")),
  };
};

test("a finished face passes, and fails when its chin tip is pushed 20 mm to the front", {
  timeout,
}, () => {
  const same = face("same");
  expect(same.code, same.out).toBe(0);
  const ahead = face("ahead");
  expect(ahead.code, ahead.out).toBe(1);
  expect(ahead.failed, ahead.out).toEqual([
    expect.stringContaining(`✗ ${CHIN}`),
  ]);
});

test("the chin of a face with large plates there can be measured too", {
  timeout,
}, () => {
  const { chin, out } = face("coarse");
  expect(chin, out).toBeLessThan(5);
});
