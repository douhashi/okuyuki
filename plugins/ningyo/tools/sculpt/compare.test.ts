// Checks, with a small face made only of plates, that the range for comparing the head outline (Head in compare.py) fills the eye holes and leaves open the places of the skin that is outside the range.
import { execFileSync } from "node:child_process";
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
