// Checks, with a small VRM of 2 triangles, that the recheck after the tools version was raised (recheck in step.py) treats differences of only rounding error as the same, and finds differences in shape, textures and settings.
import { execFileSync } from "node:child_process";
import {
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, beforeAll, expect, test } from "vitest";
import { mark } from "../mark.ts";
import { ROOT } from "../places.ts";

/** Make VRMs that are each changed in only one place, and leave a record from an older version that passed up to final. */
const PREPARE = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88"]
# ///
import os
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import cv2
import numpy as np
import step
from vrm import Writer

at = Path("characters/mini")
BASE = {"POSITION": np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]), "NORMAL": np.array([(0, 0, 1)] * 4), "TEXCOORD_0": np.array([(0, 0), (1, 0), (1, 1), (0, 1)]), "WEIGHTS_0": np.array([(0.5, 0.5, 0, 0)] * 4), "MOTION": np.array([(0, 0, 0), (0, 0.01, 0), (0, 0.02, 0), (0, 0, 0)])}


def save(name, key="POSITION", by=0.0, face=(0, 1, 2, 0, 2, 3), dot=0, squeeze=1, turn=0.0):
    data = {k: v.astype("f4") for k, v in BASE.items()}
    data[key][2, 1] += by
    w = Writer()
    at_ = {k: w.accessor(data[k], "VEC%d" % data[k].shape[1], k == "POSITION") for k in ("POSITION", "NORMAL", "TEXCOORD_0", "WEIGHTS_0")}
    image = np.random.default_rng(1).integers(0, 9, (64, 64, 3), np.uint8)
    image[0, 0] += np.uint8(dot)
    w.g["images"].append({"name": "Skin", "mimeType": "image/png", "bufferView": w.view(cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, squeeze])[1].tobytes())})
    p = {"attributes": at_, "indices": w.accessor(np.array(face, "u4"), "SCALAR"), "targets": [{"POSITION": w.moved(data["MOTION"])}]}
    w.g["meshes"].append({"name": "Face", "primitives": [p]})
    w.g["nodes"].append({"name": "Face", "mesh": 0, "rotation": [turn, 0.0, 0.0, 1.0]})
    w.save(name)


save("same.vrm")
(at / "dist").mkdir()
shutil.copyfile("same.vrm", at / "dist/mini.vrm")
save("normal.vrm", "NORMAL", 3e-5)
save("weight.vrm", "WEIGHTS_0", 3e-7)
save("position.vrm", "POSITION", 5e-7)
save("png.vrm", squeeze=9)
save("moved.vrm", "POSITION", 1e-5)
save("tilted.vrm", "NORMAL", 1e-2)
save("weighed.vrm", "WEIGHTS_0", 1e-3)
save("expression.vrm", "MOTION", 1e-5)
save("nan.vrm", "NORMAL", np.nan)
save("flipped.vrm", face=(0, 2, 1, 0, 2, 3))
save("painted.vrm", dot=1)
save("turned.vrm", turn=1e-7)
work = step.Work("mini")
work.passed("reference", {}, work.hashes("reference"))
step.VERSION = "0.0.1"
work.passed("final", {"triangle count": 1.0}, work.hashes("final"))
work.write("final", lambda old: old | {"visual_review": {"verdict": "approve", "note": "no flaws"}})
`;

const timeout = 120_000;
const at = mkdtempSync(join(tmpdir(), "same-"));
const own = join(at, "characters/mini");
const book = join(own, "progress.json");
const vrm = join(own, "dist/mini.vrm");
const env: NodeJS.ProcessEnv = {
  ...process.env,
  NINGYO_ROOT: ROOT,
  NINGYO_PROJECT: at,
};
const uv = (...args: string[]) =>
  execFileSync("uv", ["run", ...args], { cwd: at, env, encoding: "utf8" });
let record: string;
let kept: Buffer;

beforeAll(() => {
  const write = (path: string, text: string) => {
    mkdirSync(join(own, path, ".."), { recursive: true });
    writeFileSync(join(own, path), text);
  };
  for (const path of [
    "build/skeleton.py",
    "design/turnaround.png",
    "reference/body.npz",
    "reference/head.npz",
  ])
    write(path, path);
  write(
    "build/art.json",
    JSON.stringify({
      image: "../design/turnaround.png",
      metres_per_pixel: 0.001,
      ground: 0,
      views: {},
      body: { fit: {}, face: { marks: {} } },
    }),
  );
  // Instead of rebuilding, copy the VRM in the environment variable MADE
  write(
    "build/build.py",
    'import os, shutil, sys\nshutil.copyfile(os.environ["MADE"], sys.argv[1])\n',
  );
  writeFileSync(join(at, "prepare.py"), PREPARE);
  uv("prepare.py");
  record = readFileSync(book, "utf8");
  kept = readFileSync(vrm);
}, timeout);
afterAll(() => rmSync(at, { recursive: true }));

/** The exit code and the output of the recheck. First restore what an earlier test replaced. */
function recheck(name: string) {
  writeFileSync(book, record);
  writeFileSync(vrm, kept);
  env.MADE = `${name}.vrm`;
  try {
    return {
      code: 0,
      out: uv(join(ROOT, "tools/sculpt/step.py"), "recheck", "mini"),
    };
  } catch (e) {
    const { status, stdout } = e as { status: number; stdout: string };
    return { code: status, out: stdout };
  }
}

test.each(["normal", "weight", "position", "png"])(
  "a difference of only rounding error or compression (%s) is the same: it does not replace the VRM and records only the version",
  {
    timeout,
  },
  (name) => {
    expect(mark(join(at, `${name}.vrm`))).not.toBe(mark(vrm));
    const { code, out } = recheck(name);
    expect(code, out).toBe(0);
    expect(out).toContain("was not replaced");
    expect(readFileSync(vrm).equals(kept)).toBe(true);
    const version = readFileSync(
      join(ROOT, "tools/version.txt"),
      "utf8",
    ).trim();
    expect(readFileSync(book, "utf8")).toBe(record.replace("0.0.1", version));
  },
);

test.each([
  ["moved", "POSITION"],
  ["tilted", "NORMAL"],
  ["weighed", "WEIGHTS_0"],
  ["expression", "morph deltas"],
  ["nan", "NORMAL"],
  ["flipped", "faces or bones"],
  ["painted", "texture Skin"],
  ["turned", "nodes"],
])(
  "a difference in shape, textures or settings (%s) is found: the VRM is replaced and the record stays",
  {
    timeout,
  },
  (name, what) => {
    const { code, out } = recheck(name);
    expect(code, out).toBe(1);
    expect(out).toContain("the shape changed");
    expect(out).toContain(what);
    expect(mark(vrm)).toBe(mark(join(at, `${name}.vrm`)));
    expect(readFileSync(book, "utf8")).toBe(record);
  },
);
