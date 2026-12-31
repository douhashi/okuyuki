// Checks that the functions that make solids from cross sections (section and tube in mesh.py) return the distance from the surface, and make surfaces with the sizes written in the table.
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";
import { ROOT } from "../places.ts";

const script = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3"]
# ///
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import numpy as np
from mesh import sculpt, section, smax, tube

out = {}
# From a circle with a radius of 0.1, 0.02 outward and 0.03 inward
out["circle"] = section(np.array([0.12, 0.0]), np.array([0.0, 0.07]), 0.1, 0.1, -0.1, power=2).tolist()
TABLE = [[0.0, 0.05, 0.04, -0.02, 0.1], [0.1, 0.03, 0.03, -0.03, 0.1], [0.2, 0.06, 0.05, -0.04, 0.1]]
m = sculpt(lambda p: smax(tube(p, TABLE), np.maximum(-p[:, 1], p[:, 1] - 0.2), 0.0005), (0.02, -0.02, -0.07), (0.18, 0.22, 0.08), 0.005)
ring = m.v[np.abs(m.v[:, 1] - 0.1) < 0.004]
out["middle"] = [float(v) for v in (ring[:, 0].min(), ring[:, 0].max(), ring[:, 2].min(), ring[:, 2].max())]
print(json.dumps(out))
`;

test("makes a tube with the given sizes from a table of cross sections", {
  timeout: 120_000,
}, () => {
  const at = mkdtempSync(join(tmpdir(), "mesh-"));
  try {
    writeFileSync(join(at, "mesh_probe.py"), script);
    const env = { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at };
    const got = JSON.parse(
      execFileSync("uv", ["run", join(at, "mesh_probe.py")], {
        cwd: at,
        env,
        encoding: "utf8",
      }),
    );
    const near = (values: number[], digits: number) =>
      values.map((v) => expect.closeTo(v, digits));
    expect(got.circle).toEqual(near([0.02, -0.03], 6));
    // Within 1 mm
    expect(got.middle).toEqual(near([0.07, 0.13, -0.03, 0.03], 2.7));
  } finally {
    rmSync(at, { recursive: true });
  }
});
