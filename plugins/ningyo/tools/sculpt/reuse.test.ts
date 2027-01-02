// Checks with the real export (vrm.py) that a VRM made from reused parts is the same file as one where everything was rebuilt. reuse_test.py covers the detailed cases.
import { execFileSync } from "node:child_process";
import {
  cpSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, expect, test } from "vitest";
import { ROOT } from "../places.ts";

const project = realpathSync(mkdtempSync(join(tmpdir(), "reuse-")));
afterAll(() => rmSync(project, { recursive: true }));
const build = join(project, "characters/mini/build");
mkdirSync(build, { recursive: true });
for (const name of ["art.json", "skeleton.py"])
  cpSync(join(ROOT, "tools/sculpt/template/build", name), join(build, name));
const picture = join(project, "picture.png");
const vrm = join(project, "mini.vrm");

const MAIN = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
import copy
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import reuse
import shapes
import skeleton
import vrm


def body(sk):
    return shapes.board(sk, "hips", shapes.WIDE), shapes.cloth()


def hair(sk, under):
    return shapes.board(sk, "strand", under.v.max()), shapes.picture()


if __name__ == "__main__":
    sk, tips = skeleton.build()
    still = copy.deepcopy(sk)
    sk.add("strand", "head", sk.at["head"])
    made = reuse.make({"Body": (body, still)})
    made |= reuse.make({"Hair": (hair, sk, made["Body"][0])})
    parts = {name: [(name, m, {})] for name, (m, _) in made.items()}
    looks = {name: {"texture": name} for name in made}
    vrm.export(sys.argv[1], {}, sk, tips, parts, looks, {name: image for name, (_, image) in made.items()}, {}, {"colliders": {}, "chains": []}, [])
`;
const shapes = (wide: number, color: number) => `import cv2
import numpy as np
from mesh import lattice
from scipy.spatial import cKDTree

WIDE = ${wide}


def board(sk, bone, wide):
    u, v = np.meshgrid(np.linspace(0, 1, 9), np.linspace(0, 1, 9))
    m = lattice(np.stack([u * wide, v, 0.1 * u * v], -1), attrs={"uv": np.stack([u, v], -1)})
    m.a["W"] = np.zeros((len(m.v), len(sk.names)))
    m.a["W"][:, sk.index(bone)] = 1
    m.near = cKDTree(m.v)  # it is written differently every time although it holds the same
    return m


def cloth():
    return np.random.default_rng(1).integers(${color}, 256, (64, 64, 3), np.uint8)


def picture():
    return cv2.imread(${JSON.stringify(picture)})
`;

/** Build, and return which parts were reused or rebuilt, and the VRM. */
function make(env = {}) {
  const out = execFileSync("uv", ["run", join(build, "build.py"), vrm], {
    cwd: project,
    env: { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: project, ...env },
    encoding: "utf8",
  });
  const said = [...out.matchAll(/^(\w+): (reused|rebuilt)$/gm)];
  return {
    out,
    parts: Object.fromEntries(said.map(([, name, how]) => [name, how])),
    file: readFileSync(vrm).toString("base64"),
  };
}
/** A plain image. Its bytes are written here, because the build must notice the file through cv2.imread. */
const draw = (level: number) =>
  writeFileSync(
    picture,
    `P6 2 2 255\n${String.fromCharCode(level).repeat(12)}`,
  );

test("a VRM made from reused parts is the same file as one where everything was rebuilt", {
  timeout: 300_000,
}, () => {
  writeFileSync(join(build, "build.py"), MAIN);
  writeFileSync(join(build, "shapes.py"), shapes(0.2, 0));
  draw(20);
  const first = make();
  expect(first.parts).toEqual({ Body: "rebuilt", Hair: "rebuilt" });
  const again = make();
  expect(again.parts, again.out).toEqual({ Body: "reused", Hair: "reused" });
  expect(again.file).toBe(first.file);

  const same = (expected: object) => {
    const made = make();
    expect(made.parts, made.out).toEqual(expected);
    const whole = make({ NINGYO_FRESH: `${Math.random()}` });
    expect(whole.parts).toEqual({ Body: "rebuilt", Hair: "rebuilt" });
    expect(whole.out).not.toContain("✗");
    expect(made.file === whole.file).toBe(true);
    expect(made.file === first.file).toBe(false);
  };
  // An image outside the folder of the character, which Python does not see being opened
  draw(90);
  same({ Body: "reused", Hair: "rebuilt" });
  // The shape of the clothes. The hair gets it as an argument
  writeFileSync(join(build, "shapes.py"), shapes(0.3, 0));
  same({ Body: "rebuilt", Hair: "rebuilt" });
});
