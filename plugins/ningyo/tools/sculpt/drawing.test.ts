// Checks, with a turnaround made of plain rectangles, that the figure check (sheet in step.py), the table of measure.py and the measurements of drawing.py work with a center column that is a fraction, and that they still give the same values for whole numbers.
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, beforeAll, expect, test } from "vitest";
import { ROOT } from "../places.ts";

// 1 pixel is 2mm. Each figure is 60 pixels wide above and 100 pixels wide below, and the front one has a patch of skin 40 pixels wide
const script = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
import contextlib
import io
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import cv2
import numpy as np
from drawing import Drawing
from measure import main
from step import sheet

middles = json.loads(sys.argv[1])
im = np.full((1000, 2800, 3), 220, np.uint8)
for left in (300, 1000, 1700, 2400):
    im[100:500, left + 20 : left + 80] = im[500:900, left : left + 100] = 60
im[300:350, 330:370] = (180, 200, 240)
cv2.imwrite("turnaround.png", im)
across = {"front": [1, 0, 0], "left": [0, 0, -1], "back": [-1, 0, 0], "right": [0, 0, 1]}
views = {name: {"middle": m, "across": a} for m, (name, a) in zip(middles, across.items())}
Path("art.json").write_text(json.dumps({"image": "turnaround.png", "metres_per_pixel": 0.002, "ground": 900, "views": views, "body": {"face": {"marks": {}}}}))


def printed(work, *args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        got = work(*args)
    return got, out.getvalue().splitlines()


drawing = Drawing("art.json")
plain = lambda found: [[float(a), float(b)] for a, b in found]
print(json.dumps({
    "sheet": printed(sheet, "art.json"),
    "table": printed(main, "art.json", 400, 0.3, 1.5)[1],
    "row": {name: plain(drawing.row(name, 0.4, 0.3)) for name in views},
    "skin": plain(drawing.skin("front", 1.15, 0.3)),
    "column": [plain(drawing.column("front", x, 0.2, 1.7)) for x in (0, 0.08, 0.12)],
    "bare": [drawing.bare("front", x, 1.12, 1.18) for x in (0, 0.05)],
}))
`;

const at = mkdtempSync(join(tmpdir(), "drawing-"));
const timeout = 120_000;
type Section = [start: number, end: number];
type Measured = {
  sheet: [bad: boolean, printed: string[]];
  table: string[];
  row: Record<string, Section[]>;
  skin: Section[];
  column: Section[][];
  bare: number[];
};
const measure = (...middles: number[]): Measured =>
  JSON.parse(
    execFileSync("uv", ["run", "draw.py", JSON.stringify(middles)], {
      cwd: at,
      env: { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at },
      encoding: "utf8",
    }),
  );
beforeAll(() => writeFileSync(join(at, "draw.py"), script));
afterAll(() => rmSync(at, { recursive: true }));

/** The sections, rounded to 1/1000 mm. */
const mm = (sections: Section[]) =>
  sections.map((ends) => ends.map((m) => Math.round(m * 1e6) / 1e3));

const SHEET = [
  "  height difference between the 4 views (max mm): 0 (limit 12 or less)",
  "  offset from the ground row (max mm): 0 (limit 12 or less)",
];
/** These do not depend on the fraction, because it is less than 1 pixel. */
const same = ({ sheet, column, bare }: Measured) => {
  expect(sheet).toEqual([false, SHEET]);
  expect(column.map(mm)).toEqual([[[200, 1600]], [[200, 800]], []]);
  expect(bare).toEqual([1, 0]);
};

test("measures the same values as before when the center columns are whole numbers", {
  timeout,
}, () => {
  const got = measure(350, 1050, 1750, 2450);
  same(got);
  for (const sections of Object.values(got.row))
    expect(mm(sections)).toEqual([[-100, 100]]);
  expect(mm(got.skin)).toEqual([[-40, 40]]);
  expect(got.table).toEqual([
    "1 pixel is 2.000mm. The highest point is 1600mm",
    "height mm | front | left | back | right | skin in the front view",
    "1500 | -60 to 60 | -60 to 60 | -60 to 60 | -60 to 60 | —",
    "1100 | -60 to 60 | -60 to 60 | -60 to 60 | -60 to 60 | —",
    "700 | -100 to 100 | -100 to 100 | -100 to 100 | -100 to 100 | —",
  ]);
});

test("measures from the exact center when the center columns are fractions", {
  timeout,
}, () => {
  const got = measure(350.5, 1050.25, 1750.75, 2449.5);
  same(got);
  expect(Object.values(got.row).map(mm)).toEqual([
    [[-101, 99]],
    [[-100.5, 99.5]],
    [[-101.5, 98.5]],
    [[-99, 101]],
  ]);
  expect(mm(got.skin)).toEqual([[-41, 39]]);
  expect(got.table.slice(2).map((line) => line.split(" | ")[4])).toEqual([
    "-59 to 61",
    "-59 to 61",
    "-99 to 101",
  ]);
});
