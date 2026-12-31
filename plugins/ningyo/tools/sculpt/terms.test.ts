// Checks that the settings for the authors and the terms of use go into the exported VRM, and that the build stops before modeling if any are missing.
// terms_test.py covers the detailed cases of reading the settings.
import { execFile } from "node:child_process";
import {
  appendFileSync,
  globSync,
  mkdirSync,
  mkdtempSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import {
  afterAll,
  beforeAll,
  describe,
  expect,
  onTestFinished,
  test,
} from "vitest";
import { readGlb } from "../model/glb.ts";
import { ROOT } from "../places.ts";

const timeout = 120_000;
const START = join(ROOT, "tools/sculpt/start.py");
// Use values that differ from the template and the defaults, to see that they came from the settings
const settings = {
  version: "0.3.1",
  authors: ["Zoë", "Café Studio"],
  licenseUrl: "https://vrm.dev/licenses/1.0/",
  avatarPermission: "everyone",
  allowExcessivelyViolentUsage: true,
  allowExcessivelySexualUsage: true,
  commercialUsage: "corporation",
  allowPoliticalOrReligiousUsage: true,
  allowAntisocialOrHateUsage: true,
  creditNotation: "unnecessary",
  allowRedistribution: true,
  modification: "allowModification",
};

/** An empty project. */
function project() {
  const at = mkdtempSync(join(tmpdir(), "terms-"));
  const write = (path: string, text: string) => {
    mkdirSync(dirname(join(at, path)), { recursive: true });
    writeFileSync(join(at, path), text);
  };
  const run = (script: string, ...args: string[]) =>
    new Promise<{ code: number; out: string }>((done) => {
      const env = { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at };
      execFile(
        "uv",
        ["run", script, ...args],
        { cwd: at, env },
        (error, stdout, stderr) =>
          done({
            code: error ? Number(error.code) || 1 : 0,
            out: stdout + stderr,
          }),
      );
    });
  return { at, write, run };
}

// A body with only separated bones and one triangle
const smallest = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88"]
# ///
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import numpy as np
import terms
import vrm
from mesh import Mesh

sk, tips = vrm.Skeleton(), {}
for k, bone in enumerate(vrm.CENTER):
    sk.add(bone, vrm.CENTER[k - 1] if k else None, (0, 1 + k / 10, 0))
for side, x in zip(vrm.SIDES, (1, -1)):
    for bones, up, at, step in (
        (("Shoulder", "UpperArm", "LowerArm", "Hand"), "upperChest", (0.1, 1.3, 0), (0.2, 0, 0)),
        (("UpperLeg", "LowerLeg", "Foot", "Toes"), "hips", (0.1, 0.9, 0), (0, -0.3, 0)),
        (("Eye",), "head", (0.1, 1.6, 0), (0, 0, 0)),
        *(([f + j for j in js], side + "Hand", (0.8, 1.3, k / 50), (0.1, 0, 0)) for k, (f, js) in enumerate(vrm.FINGERS.items())),
    ):
        for k, bone in enumerate(bones):
            sk.add(side + bone, up, (np.array(at) + np.multiply(step, k)) * (x, 1, 1))
            up = side + bone
        tips[up] = sk.at[up] + np.multiply(step, (x, 1, 1))
weight = np.eye(len(sk.names))[[0, 0, 0]]
face = Mesh(np.eye(3), np.array([[0, 1, 2]]), np.eye(3), {"uv": np.zeros((3, 2)), "W": weight})
vrm.export(sys.argv[1], terms.meta("Mina v2", "mina"), sk, tips, {"Body": [("Skin", face, {})]}, {"Skin": {}}, {}, {}, {"colliders": {}, "chains": []}, [])
`;

test("the settings go into the VRM", { timeout }, async () => {
  const { at, write, run } = project();
  onTestFinished(() => rmSync(at, { recursive: true }));
  write(
    "characters/vrm-meta.json",
    JSON.stringify({ ...settings, generator: "Zoë's Workshop" }),
  );
  write("export.py", smallest);
  const { code, out } = await run(join(at, "export.py"), join(at, "mina.vrm"));
  expect(code, out).toBe(0);
  const { asset, extensions } = readGlb(join(at, "mina.vrm")).json;
  expect(asset.generator).toBe("Zoë's Workshop sculpt");
  expect(extensions.VRMC_vrm.meta).toEqual({ name: "Mina v2", ...settings });
});

describe("build.py of a character started from the template", () => {
  const { at, write, run } = project();
  afterAll(() => rmSync(at, { recursive: true }));
  beforeAll(async () => {
    const { code, out } = await run(START, "mina", "Mina");
    expect(code, out).toBe(0);
    // Modeling starts from the bones. Only record that it got there, and end
    appendFileSync(
      join(at, "characters/mina/build/skeleton.py"),
      '\n\ndef build():\n    raise SystemExit("modeling started")\n',
    );
  }, timeout);

  test.each([
    [
      "with a missing setting, it stops before modeling",
      { licenseUrl: undefined },
    ],
    [
      "with a value that the viewer cannot open, it stops before modeling",
      { licenseUrl: "https://example.com/license" },
    ],
    ["with all settings, it goes on to modeling", {}],
  ])("%s", { timeout }, async (_, change) => {
    // Put them in the settings of the character, to also see that the folder name is passed correctly
    write(
      "characters/mina/vrm-meta.json",
      JSON.stringify({ ...settings, ...change }),
    );
    const { code, out } = await run(
      join(at, "characters/mina/build/build.py"),
      join(at, "out.vrm"),
    );
    expect(code, out).toBe(1);
    expect(out.includes("modeling started"), out).toBe(
      !("licenseUrl" in change),
    );
    expect(out.includes("licenseUrl"), out).toBe("licenseUrl" in change);
    expect(globSync("**/*.vrm", { cwd: at })).toEqual([]);
  });
});
