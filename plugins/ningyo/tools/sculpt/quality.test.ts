// Checks with color samples that the test for the iris color (like in quality.py) selects only the iris, and not the hair or the shadows of the skin.
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";
import { ROOT } from "../places.ts";

const script = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import numpy as np
from quality import like

# The pixels of an image are in the order blue, green, red
print(json.dumps([[bool(like(iris)(np.array([rgb[::-1]]))[0]) for rgb in colors] for iris, colors in json.loads(sys.argv[1])]))
`;

type Color = [red: number, green: number, blue: number];
const HAIR: Color = [120, 82, 62];
const SHADOW: Color = [226, 178, 160];
const SKIN: Color = [250, 226, 214];

/** For each iris color, whether each color sample is selected as iris. */
function picked(...cases: [iris: string, colors: Color[]][]) {
  const at = mkdtempSync(join(tmpdir(), "quality-"));
  try {
    writeFileSync(join(at, "like.py"), script);
    const args = ["run", join(at, "like.py"), JSON.stringify(cases)];
    const env = { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at };
    return JSON.parse(
      execFileSync("uv", args, { cwd: at, env, encoding: "utf8" }),
    );
  } finally {
    rmSync(at, { recursive: true });
  }
}

test("selects only the pixels with the color of the iris", {
  timeout: 120_000,
}, () => {
  const others = [HAIR, SHADOW, SKIN];
  const [green, blue, brown] = picked(
    // The middle of the iris, and the dark part in the shadow of the upper eyelid
    ["#53653f", [[83, 101, 63], [48, 56, 41], ...others]],
    ["#5b75c2", [[91, 117, 194], [60, 75, 120], ...others]],
    ["#7a5238", [[122, 82, 56], HAIR]],
  );
  expect(green).toEqual([true, true, false, false, false]);
  expect(blue).toEqual([true, true, false, false, false]);
  // Limitation: brown irises and chestnut hair are close in both hue direction and strength, so color alone cannot separate them
  expect(brown).toEqual([true, true]);
});
