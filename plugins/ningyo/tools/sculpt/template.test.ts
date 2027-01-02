// From initializing an empty folder to exporting and checking the VRM of the neutral template, runs the same commands as a user, in an environment that has only the required tools.
// It also adds an accessory to the VRM, and checks that every tool called by the checks of a step (model:pass) runs to the end.
// Both the tools and the project are in temporary folders. init.test.ts and init_test.py cover the detailed cases of the settings that are placed.
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  renameSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterAll, beforeAll, describe, expect, test } from "vitest";
import { readGlb } from "../model/glb.ts";
import { NEEDS } from "../needs.ts";
import { outside } from "../outside.ts";
import { ROOT } from "../places.ts";

// The first time also includes downloading the libraries
const timeout = 600_000;
const NAME = "mina-1";
/** Even a display name with quotes and symbols is not read as code. */
const TITLE = 'ミナ "1" \\ $(x)';
const terms = {
  authors: ["Zoë"],
  licenseUrl: "https://vrm.dev/licenses/1.0/",
  avatarPermission: "everyone",
  allowExcessivelyViolentUsage: false,
  allowExcessivelySexualUsage: false,
  commercialUsage: "personalNonProfit",
  allowPoliticalOrReligiousUsage: false,
  allowAntisocialOrHateUsage: false,
  creditNotation: "required",
  allowRedistribution: false,
  modification: "prohibited",
};

// Made outside, so that node_modules and settings of the folders above do not get in
const project = realpathSync(mkdtempSync(join(tmpdir(), "ningyo project-")));
const tools = outside();
const before = tools.files();
const at = join(project, "characters", NAME);
const vrm = join(at, `dist/${NAME}.vrm`);

const run = (args: string[], env = {}) =>
  tools.run(args, { cwd: project, ...env });
/** Run a command, check that it succeeded, and return the output. */
async function task(...args: string[]) {
  const { code, out } = await run(args);
  expect(code, out).toBe(0);
  return out;
}
const write = (path: string, data: string | object) => {
  mkdirSync(dirname(join(project, path)), { recursive: true });
  writeFileSync(
    join(project, path),
    typeof data === "string" ? data : JSON.stringify(data),
  );
};

/** The character with an accessory added. */
const ACCESSORY = "mina-2";
/** Its modeling. Adds a hair ornament to the VRM of the template: one plate with a single color, and one with a texture. It finishes quickly, because the template is not modeled again. */
const BUILD = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import numpy as np
from quality import Glb
from vrm import Writer, material

glb, w = Glb("characters/${NAME}/dist/${NAME}.vrm"), Writer()
w.g, w.blob = glb.g, bytearray(glb.blob)
head = next(i for i, n in enumerate(w.g["nodes"]) if n["name"] == "head")


def slab(low, high, look):
    """A box with separate vertices for each face. look: (material name, appearance)"""
    v, n, uv, f = [], [], [], []
    for axis in range(3):
        for sign in (-1, 1):
            a, b = np.roll(np.eye(3), -axis, 0)[1:][::sign]
            for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                v.append(np.eye(3)[axis] * sign + a * s + b * t)
                n.append(np.eye(3)[axis] * sign)
                uv.append(((s + 1) / 2, (1 - t) / 2))
            f += [[len(v) - 4 + k for k in t] for t in ((0, 1, 2), (0, 2, 3))]
    v, one = np.array(low) + (np.array(v) + 1) / 2 * np.subtract(high, low), len(v)
    joints, weights = np.zeros((one, 4), "u2"), np.zeros((one, 4), "f4")
    joints[:, 0], weights[:, 0] = head, 1
    at = {"POSITION": w.accessor(v.astype("f4"), "VEC3", True), "NORMAL": w.accessor(np.array(n, "f4"), "VEC3"), "TEXCOORD_0": w.accessor(np.array(uv, "f4"), "VEC2"), "JOINTS_0": w.accessor(joints, "VEC4"), "WEIGHTS_0": w.accessor(weights, "VEC4")}
    return {"attributes": at, "indices": w.accessor(np.array(f, "u4").ravel(), "SCALAR"), "material": material(w, *look)}


picture = np.full((32, 64, 3), (60, 170, 220), np.uint8)
picture[:, 32:] = (150, 90, 40)
pin = [
    slab((0.10, 1.56, 0.08), (0.118, 1.575, 0.084), ("PinBase", {"color": (176, 60, 80)})),
    slab((0.122, 1.56, 0.08), (0.14, 1.575, 0.084), ("PinPlate", {"texture": w.texture("PinPlate", picture)})),
]
w.g["meshes"].append({"name": "AccessoryPin", "primitives": pin})
w.g["nodes"].append({"name": "AccessoryPin", "mesh": len(w.g["meshes"]) - 1, "skin": 0})
w.g["scenes"][0]["nodes"].append(len(w.g["nodes"]) - 1)
w.save(sys.argv[1])
`;
/** The template has no design sheets. So the model itself is drawn at the scale of the design sheets, and used as the turnaround, the face and the accessory sample. The expression and gesture samples are not measured by the checks, so they are images with only the background. */
const DESIGN = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import cv2
import numpy as np
from quality import Glb, paint

GROUND = 220
at, glb = Path(sys.argv[1]), Glb(sys.argv[2])
art = json.loads((at / "build/art.json").read_text())
X, Y, Z = np.eye(3)


def draw(across, up, toward, box, k, skip=()):
    im, made = paint(glb, *(np.array(a, float) for a in (across, up, toward)), box, 1 / k, skip)
    im[~made] = GROUND
    return im


def save(name, im):
    (at / "design").mkdir(exist_ok=True)
    cv2.imwrite(str(at / "design" / name), im)


blank = lambda: np.full((1300, 1950, 3), GROUND, np.uint8)
for name in ("expressions.png", "gestures.png"):
    save(name, blank())

f = art["face"]
# Use measured values. With the values of the template, it would stop with "not measured yet"
art["ground"] += 1
f["chin_row"] += 1
art["body"]["face"]["marks"]["nose"] += 0.00001
k, left, top = f["metres_per_pixel"], f["middle"], f["chin"] / f["metres_per_pixel"] + f["chin_row"]
save("face.png", draw(X, Y, Z, (-left * k, top * k, left * k, (top - 1900) * k), k, ["Hair", "AccessoryPin"]))

k, half, views = art["metres_per_pixel"], 480, art["views"].values()
sheet = np.full((art["ground"] + 60, max(v["middle"] for v in views) + half, 3), GROUND, np.uint8)
for v in views:
    sheet[:, v["middle"] - half : v["middle"] + half] = draw(v["across"], Y, v["toward"], (-half * k, art["ground"] * k, half * k, -60 * k), k)
save("turnaround.png", sheet)

# The accessory sample. (0.09, 1.585) of the model comes to (100, 300) of the sample
k, sheet = 0.0001, blank()
others = [n["name"] for n in glb.g["nodes"] if n["name"] != "AccessoryPin"]
sheet[300:650, 100:700] = draw(X, Y, Z, (0.09, 1.585, 0.15, 1.55), k, others)
save("accessory-pin.png", sheet)
view = {"metres_per_pixel": k, "across": [1, 0, 0], "up": [0, 1, 0]}
art["accessories"] = {"AccessoryPin": {"image": "../design/accessory-pin.png", "views": {
    "front": view | {"box": [100, 300, 700, 650]},
    "textured side": view | {"box": [405, 300, 700, 650], "only": ["PinPlate"]},
}}}
# A center column and the row of the feet may also be between two pixels
art["views"]["back"]["middle"] += 0.5
art["ground"] += 0.5
(at / "build/art.json").write_text(json.dumps(art, ensure_ascii=False))
`;

/** Import the modeling code of the template, and measure what the exported VRM alone does not show. */
const PROBE = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "triangle==20250106", "numba==0.62.1"]
# ///
import json
import os
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path[:0] = [sys.argv[1] + "/build", os.environ["NINGYO_ROOT"] + "/tools/sculpt"]
import places  # noqa: F401
import body
import build
import face
import face_art
import hair
import numpy as np
import skeleton
import vrm
from mannequin import Bare
from mesh import Mesh, smoothstep
from paint import Canvas, sample
from scipy.optimize import least_squares

out, bare = {}, body.bare_body()
out["range"] = float(abs(2 * bare.lo[0] + (bare.grid.shape[0] - 1) * Bare.STEP))

skin, moves = face.skin()
out["moves"] = list(moves)
np.stack(list(moves.values())).astype("<f4").tofile(sys.argv[2])
rows = face.rows
out["rounding"] = 0.0
for gap in (1e-9, -1e-9):
    face.rows = lambda y: (lambda a, z, b: (a, z + gap, b))(*rows(y))
    other = face.skin()[1]
    out["rounding"] = max(out["rounding"], *(float(np.abs(other[e] - moves[e]).max()) for e in moves))
face.rows = rows


def ahead_of_iris(v, tri, p):
    """The smallest distance (m) from the points p of the iris forward to the surface in front of them. If a point has no surface in front of or behind it, the result is -1."""
    corner = v[tri]
    corner = corner[(corner[..., :2].min(1) <= p[:, :2].max(0)).all(1) & (corner[..., :2].max(1) >= p[:, :2].min(0)).all(1)]
    a, b = corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]
    d, area = p[:, None, :2] - corner[None, :, 0, :2], a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    keep = area > 1e-12  # the triangles that face the front
    a, b, d, area, z = a[keep], b[keep], d[:, keep], area[keep], corner[keep, 0, 2]
    s, t = (d[..., 0] * b[:, 1] - d[..., 1] * b[:, 0]) / area, (a[:, 0] * d[..., 1] - a[:, 1] * d[..., 0]) / area
    at = np.where((s >= -1e-9) & (t >= -1e-9) & (s + t <= 1 + 1e-9), z + s * a[:, 2] + t * b[:, 2], -np.inf).max(1)
    return max(float((at - p[:, 2]).min()), -1.0)


def eyelids(ball):
    """With the sphere of the iris centered at ball: for every expression that closes an eye and each eye it closes, how far the eyelid stays in front of the iris (m). The smallest value over the gaze limits."""
    face.BALL = ball
    skin, moves = face.skin()
    iris = face.eyeball()[2].v
    closed = {e: ("left", "right") for e, how in face.FACES.items() if face.shut(how)} | {"blinkLeft": ("left",), "blinkRight": ("right",)}
    (_, _, moves), = vrm.one_eyed({"Face": [("Face", skin, moves)]}, {e: {} for e in moves})[0]["Face"]
    front, got = skin.f[(skin.v[skin.f, 2] > 0).all(1)], {}
    for e, sides in closed.items():
        for side in sides:
            flip = np.array([1 if side == "left" else -1, 1, 1])
            gaps = []
            for yaw, pitch in np.radians([(a * face.GAZE[0], b * face.GAZE[1]) for a in (-1, 0, 1) for b in (-1, 0, 1)]):
                turn = np.array([[np.cos(yaw), 0, np.sin(yaw)], [0, 1, 0], [-np.sin(yaw), 0, np.cos(yaw)]]) @ np.array([[1, 0, 0], [0, np.cos(pitch), -np.sin(pitch)], [0, np.sin(pitch), np.cos(pitch)]])
                gaps.append(ahead_of_iris(skin.v + moves[e], front, ((iris - ball) @ turn.T + ball) * flip))
            got[f"{e} / {side}"] = min(gaps)
    return got


# Move the sphere of the iris 1 mm forward: from the place of the template, and from the place where it lies on the iris of the reference
rest = face.BALL
iris = np.load(face.REFERENCE)["iris/v"].astype(float)
iris = iris[np.hypot(*(iris[:, :2] - face.iris_center()).T) < face.IRIS_WIDE[0] * face.PX]
fitted = least_squares(lambda c: np.linalg.norm(iris - c, axis=1) - face.BALL_R, rest).x
out["eyelids"] = {name: eyelids(ball + [0, 0, 0.001]) for name, ball in (("template", rest), ("reference", fitted))}
face.BALL = rest

# How dark the shadow is, assuming that the bangs cover the whole face
hair.hairline = lambda alpha: np.full(np.shape(alpha), face.CHIN)
c = Canvas((face.MIDDLE - 600, face_art.row(face.TOP), face.MIDDLE + 600, face_art.row(face.CHIN)), (1200, 1000), (0, 0, 0))
at = c.px(np.stack([face.MIDDLE + skin.v[:, 0] / face.PX, face_art.row(skin.v[:, 1])], -1))
shade = sample(face_art.hair_shadow(c), at[:, None, 0], at[:, None, 1])[:, 0]
ahead = skin.v[:, 2] > rows(skin.v[:, 1])[1]
moving = np.hypot(*moves["blink"].T[:2]) > 1e-5
out["eyelid"] = float(shade[ahead & moving].max())
out["forehead"] = float(np.median(shade[ahead & ~moving & (skin.v[:, 1] > face.EYE)]))

# When the sleeves reach past the elbows, how the weight is divided at the elbow depends only on the position along the arm axis, on both the left and the right
body.SLEEVE = 1.5
for name in ("neck", "pants", "legs", "shoe", "arm", "nails"):  # use a light plate for the parts that have nothing to do with the sleeves
    setattr(body, name, lambda: Mesh(np.array([[0.1, 0.5, 0], [0.11, 0.5, 0], [0.1, 0.51, 0]]), np.array([[0, 1, 2]])))
body.bare_hand = lambda: SimpleNamespace(weights=lambda m, sk, *_: np.zeros((len(m.v), len(sk.names))))
sk, tips = skeleton.build()
shirt = next(m for name, m, _ in build.dressed(sk, tips).items if name == "Shirt")
k = smoothstep(body.UPPER - 0.070, body.UPPER + 0.070, body.along(shirt.v)[0])
out["sleeve"] = {}
for side in ("left", "right"):
    upper, fore = (shirt.a["W"][:, sk.index(side + b)] for b in ("UpperArm", "LowerArm"))
    assert fore.max() > 0.5
    out["sleeve"][side] = float(np.abs(fore - (upper + fore) * k).max())
print(json.dumps(out, ensure_ascii=False))
`;

/** Where the probe writes how far each expression moves the skin of the face, before the export. */
const MOVES = ".tmp/moves.f4";

/** The motion to use, its settings and the decision record. The role uses the shared motion as it is. */
const motions = {
  set: (name: string) => {
    write(
      `docs/business/${name}.md`,
      "## Motions\n\n| Role | Motion | Expression |\n|---|---|---|\n| `Greeting` | Wave a hand | `happy` (50%) |\n",
    );
    const face = { expression: "happy", exprWeight: 50, blink: "auto" };
    write(`characters/${name}/motions.json`, {
      motions: { Greeting: { id: "greeting-wave", ...face } },
    });
  },
  judge: (name: string) =>
    write(`characters/${name}/motions-review.json`, {
      manner: {},
      roles: { Greeting: { use: "shared", why: "fits the behavior" } },
    }),
};

describe("a character started from the template", () => {
  beforeAll(async () => {
    for (const name of ["mise", "pnpm", "python3", "python"]) {
      const { code } = await tools.exec("sh", ["-c", `command -v ${name}`]);
      expect(code, `${name} is on the PATH`).not.toBe(0);
    }
    await task("init");
    const { code, out } = await tools.exec("npm", ["ci"], { cwd: project });
    expect(code, out).toBe(0);
    write("characters/vrm-meta.json", terms);
    await task("model:start", NAME, TITLE);
    // These do not wait for each other
    await Promise.all([task("model:build", NAME), task("motions:build")]);
  }, timeout);
  afterAll(() => {
    // Look at this after all the tests below have finished
    try {
      expect(tools.files()).toEqual(before);
    } finally {
      tools.remove();
      rmSync(project, { recursive: true });
    }
  });

  test("the given display name, the version, the terms of use and the name of the tool go into the VRM", () => {
    const { asset, extensions } = readGlb(vrm).json;
    expect(asset.generator).toBe("ningyo sculpt");
    expect(extensions.VRMC_vrm.meta).toMatchObject({
      name: TITLE,
      version: "0.1.0",
      ...terms,
    });
  });

  test("a VRM without the blink of one eye fails the check", {
    timeout,
  }, async () => {
    const lost = "characters/lost";
    const names = ["blinkLeft", "blinkRight"];
    try {
      write(
        `${lost}/lost.test.ts`,
        `import { resolve } from "node:path";
import { checkVrm } from "@ningyo/model/check-vrm.ts";
for (const name of ${JSON.stringify(names)})
  checkVrm(\`no \${name}\`, resolve(import.meta.dirname, \`\${name}.vrm\`), ["back"]);
`,
      );
      const kept = readFileSync(vrm, "latin1");
      for (const name of names) {
        // A key of the same length, so that nothing else in the file moves
        const cut = kept.replace(`"${name}":`, `"${"x".repeat(name.length)}":`);
        expect(cut).not.toBe(kept);
        writeFileSync(join(project, lost, `${name}.vrm`), cut, "latin1");
      }
      const { code, out } = await run([
        "test",
        "lost.test.ts",
        "-t",
        "has all expressions",
      ]);
      expect(code, out).not.toBe(0);
      expect(out).toMatch(/Tests\s+2 failed/);
    } finally {
      rmSync(join(project, lost), { recursive: true });
    }
  });

  test("a VRM without springs of the name given as skirt fails, and shows that name and the names it has", {
    timeout,
  }, async () => {
    const other = "characters/other";
    try {
      write(
        `${other}/other.test.ts`,
        `import { checkVrm } from "@ningyo/model/check-vrm.ts";
checkVrm("other", ${JSON.stringify(vrm)}, ["back"], { skirt: "Hem" });
`,
      );
      const args = ["test", "other.test.ts", "-t", "of the cloth"];
      const { code, out } = await run(args);
      expect(code, out).not.toBe(0);
      expect(out).toContain('"Hem" and a number ("Hem0", "Hem1", …)');
      expect(out).toContain('The names of the springs in the VRM: "back"');
    } finally {
      rmSync(join(project, other), { recursive: true });
    }
  });

  // Before the base images are captured, because every part is made again when a file in design/ changes
  test("after the color of the hair changes, only the hair is rebuilt, and with the old color the VRM is the same file again", {
    timeout,
  }, async () => {
    const hair = join(at, "build/hair.py");
    const code = readFileSync(hair, "utf8");
    const first = readFileSync(vrm);
    const parts = async () => {
      const out = await task("model:build", NAME);
      const said = out.matchAll(/^(\w+): (reused|rebuilt)$/gm);
      return Object.fromEntries([...said].map(([, name, how]) => [name, how]));
    };
    try {
      const other = code.replace(
        /^COLOR, DARK = .*$/m,
        "COLOR, DARK = (90, 60, 40), (60, 40, 30)",
      );
      expect(other).not.toBe(code);
      writeFileSync(hair, other);
      expect(await parts()).toEqual({
        Face: "reused",
        Hair: "rebuilt",
        BodyMesh: "reused",
      });
      expect(readFileSync(vrm).equals(first)).toBe(false);
    } finally {
      writeFileSync(hair, code);
    }
    expect(await parts()).toEqual({
      Face: "reused",
      Hair: "reused",
      BodyMesh: "reused",
    });
    expect(readFileSync(vrm).equals(first)).toBe(true);
  });

  // Skipped only on a developer's machine without Chrome. In CI it always runs
  test.skipIf(!process.env.CI && "lost" in NEEDS.chrome.look())(
    "the command in the document captures the base images for the design sheets from 4 directions",
    { timeout },
    async () => {
      const page = readFileSync(join(ROOT, "docs/character-design.md"), "utf8");
      const lines = page
        .split("### Base images\n")[1]
        .split("```sh\n")[1]
        .split("\n```")[0]
        .split("\n")
        .map((line) => line.replace(/ +#.*/, "").replaceAll("<name>", NAME));
      // The first 2 have already run above
      expect(lines.slice(0, 2)).toEqual([
        `ningyo model:start ${NAME} <display name>`,
        `ningyo model:build ${NAME}`,
      ]);
      expect(lines).toHaveLength(3);
      const [command, ...args] = lines[2].split(" ");
      expect(command).toBe("ningyo");
      // Without a GPU, more pixels take more time. So only here, use a window smaller than the default
      const { code, out } = await run(args, { SIZE: "800x700" });
      expect(code, out).toBe(0);
      const images = ["front", "left", "back", "right"].map((view) => {
        const image = readFileSync(join(at, `design/base/${view}.png`));
        // The panels of the viewer take a part of the window, so the image is smaller than SIZE
        const [width, height] = [16, 20].map((at) => image.readUInt32BE(at));
        expect(width, out).toBeGreaterThanOrEqual(480);
        expect(height, out).toBeGreaterThanOrEqual(600);
        // An image with only the background is less than 5 KB
        expect(image.length, `${view}: ${out}`).toBeGreaterThan(15_000);
        return image.toString("base64");
      });
      expect(new Set(images).size).toBe(4);
    },
  );

  test("the references are not recorded, and later steps do not pass until they are fitted to the design sheets", async () => {
    expect(existsSync(join(at, "progress.json"))).toBe(false);
    expect(await task("model:status", NAME)).toMatch(/^not done\tfinal$/m);
  });

  test("the shared motions cause no flaws, and the checks of the project pass", {
    timeout,
  }, async () => {
    const out = await task("check");
    // The checks that are skipped without a VRM are running
    const passed = out.match(/Tests\s+(\d+) passed/)?.[1];
    expect(Number(passed), out).toBeGreaterThan(10);

    // The motion check
    motions.set(NAME);
    const review = [join(tools.at, "tools/motion/review.ts"), NAME];
    const inspect = () => run(["run", ...review]);
    const lost = await inspect();
    expect(lost.code).not.toBe(0);
    expect(lost.out).toContain("motions-review.json is missing");
    motions.judge(NAME);
    const got = await inspect();
    expect(got.code, got.out).toBe(0);
  });

  test("without the shared idle motion, it fails and shows how to write it", {
    timeout,
  }, async () => {
    const idle = join(project, "motions/graceful-idle.vrma");
    renameSync(idle, `${idle}.away`);
    try {
      const { code, out } = await run([
        ...[
          "test",
          `${NAME}.test.ts`,
          "-t",
          "with the arms down, the body widens",
        ],
      ]);
      expect(code).not.toBe(0);
      expect(out).toContain("ningyo motions:build");
      expect(out).not.toContain("ENOENT");
    } finally {
      renameSync(`${idle}.away`, idle);
    }
  });

  test("even if NINGYO_ROOT still points to an old place, it uses the tools of the command that was run", {
    timeout,
  }, async () => {
    const { code, out } = await run(["test", `${NAME}.test.ts`], {
      NINGYO_ROOT: join(tools.at, "none"),
    });
    expect(code, out).toBe(0);
  });

  test("the checks of a VRM pass even where the project allows a test only 1 ms", {
    timeout,
  }, async () => {
    const args = ["test", `${NAME}.test.ts`, "--testTimeout=1"];
    const { code, out } = await run(args);
    expect(code, out).toBe(0);
  });

  // Uses all of the CPU, like the export. So it is a separate task, and CI runs it on another machine
  describe("probes the modeling code", () => {
    /** What the probe measured. */
    let measured: ReturnType<typeof JSON.parse>;
    beforeAll(async () => {
      write(".tmp/probe.py", PROBE);
      const out = await task(
        "run",
        ".tmp/probe.py",
        `characters/${NAME}`,
        MOVES,
      );
      // Lines from uv about what it installed are mixed in
      measured = JSON.parse(
        out.split("\n").find((l) => l.startsWith("{")) ?? "",
      );
    }, timeout);

    test("the shapes are decided so that rounding error of the CPU, left and right, eyelids and elbows cause no flaws", () => {
      expect(measured.range).toBeLessThan(1e-6);
      expect(measured.rounding).toBeLessThan(1e-6);
      expect(measured.eyelid).toBe(0);
      expect(measured.forehead).toBe(1);
      for (const side of ["left", "right"])
        expect(measured.sleeve[side], side).toBeLessThan(1e-6);
    });

    test.each(["template", "reference"])(
      "with the iris 1 mm in front of its place in the %s, the closed eyelids stay in front of it",
      (place) => {
        const gaps: Record<string, number> = measured.eyelids[place];
        expect(Object.keys(gaps).sort()).toEqual([
          "blink / left",
          "blink / right",
          "blinkLeft / left",
          "blinkRight / right",
          "happy / left",
          "happy / right",
        ]);
        for (const [eye, gap] of Object.entries(gaps))
          expect(gap, eye).toBeGreaterThan(0);
      },
    );

    test("the export splits the blink into left and right, and does not change the modeled expressions", () => {
      const { json, accessor } = readGlb(vrm);
      const { preset } = json.extensions.VRMC_vrm.expressions;
      const node = json.nodes.findIndex((n) => n.name === "Face");
      const skin = json.meshes[json.nodes[node].mesh as number].primitives.find(
        (p) => json.materials[p.material].name === "Face",
      );
      const names: string[] = measured.moves;
      expect(Object.keys(preset)).toEqual([
        ...names,
        "blinkLeft",
        "blinkRight",
        "neutral",
      ]);
      const made = new Float32Array(
        new Uint8Array(readFileSync(join(project, MOVES))).buffer,
      );
      const size = made.length / names.length;
      names.forEach((name, k) => {
        const bind = preset[name].morphTargetBinds.find(
          (b: { node: number }) => b.node === node,
        );
        const got = accessor(skin?.targets?.[bind.index].POSITION as number);
        expect(got.length).toBe(size);
        let gap = 0;
        got.forEach((d, i) => {
          gap = Math.max(gap, Math.abs(d - made[k * size + i]));
        });
        expect(gap, name).toBeLessThanOrEqual(1e-6);
      });
    });
  });

  describe("adds an accessory and runs the checks of the steps", () => {
    const own = `characters/${ACCESSORY}`;
    const made = (path: string) =>
      join(project, `.tmp/${ACCESSORY}-check`, path);
    const read = (name: string) =>
      JSON.parse(readFileSync(made(`${name}.json`), "utf8"));
    const passed = { reference: "", final: "" };
    beforeAll(async () => {
      // The checks of the step make the references from the design sheets
      for (const path of ["build", "vrm-meta.json"])
        cpSync(join(at, path), join(project, own, path), { recursive: true });
      cpSync(
        join(at, `${NAME}.test.ts`),
        join(project, own, `${ACCESSORY}.test.ts`),
      );
      motions.set(ACCESSORY);
      motions.judge(ACCESSORY);
      // The template has only the strand at the back
      write(`${own}/swing-review.json`, {
        absent: "ears pendant tail ribbon necklace cape wings".split(" "),
        parts: {
          "strand at the back": {
            kind: "hair",
            from: "turnaround.png, back",
            swing: true,
            why: "a long strand that hangs free",
            springs: ["back"],
            colliders: ["neck", "chest"],
          },
        },
      });
      write(`${own}/build/build.py`, BUILD);
      write(".tmp/design.py", DESIGN);
      await task("model:build", ACCESSORY);
      const file = `${own}/dist/${ACCESSORY}.vrm`;
      const drew = await run(["run", ".tmp/design.py", own, file]);
      expect(drew.code, drew.out).toBe(0);
      passed.reference = await task("model:pass", ACCESSORY, "reference");
      // The steps in between are skipped with only their records. final includes all of their checks
      write(
        ".tmp/skip.py",
        `import os
import sys

sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
from step import STEPS, Work

work = Work(sys.argv[1])
for step in list(STEPS)[1:-1]:
    work.passed(step, {}, work.hashes(step))
`,
      );
      await task("run", ".tmp/skip.py", ACCESSORY);
      // Whether the values are within the limits depends on the shape of the template, so do not look at the exit code
      passed.final = (await run(["model:pass", ACCESSORY, "final"])).out;
    }, timeout);

    test("the reference step makes the references from the design sheets", () => {
      for (const part of ["body", "head", "hand"])
        expect(existsSync(join(project, own, `reference/${part}.npz`))).toBe(
          true,
        );
      expect(existsSync(made("fit-hand.png"))).toBe(true);
    });

    test("the final check ends without crashing in the middle", () => {
      expect(passed.final).not.toMatch(/Traceback|did not finish/);
      expect(passed.final).toMatch(
        /step `final`: the checks (?:failed|passed)/,
      );
    });

    test("comparing each area on its own gives the same values and images as comparing all at once", {
      timeout,
    }, async () => {
      const results = () =>
        ["", "-head", "-expressions"]
          .map((part) => `reference${part}.png`)
          .concat("reference.json")
          .map((name) => readFileSync(made(name), "base64"));
      const apart = results();
      await run(["model:check", ACCESSORY]);
      expect(results()).toEqual(apart);
    });

    test("the final check gives the same values and record when it uses the kept results", {
      timeout,
    }, async () => {
      const results = () => [
        readFileSync(join(project, own, "progress.json"), "utf8"),
        ...["art", "reference", "hand", "eye", "bend", "accessory"].map(
          (name) => readFileSync(made(`${name}.json`), "utf8"),
        ),
      ];
      const verdict = (out: string) => out.split("\ndesign sheets\n")[1];
      const first = results();
      const { out } = await run(["model:pass", ACCESSORY, "final"]);
      expect(out).toMatch(/^reused art /m);
      expect(out).toMatch(/^reused test /m);
      expect(verdict(out)).toBe(verdict(passed.final));
      expect(results()).toEqual(first);
    });

    test.each([
      ["quality.py", "art"],
      ["compare.py", "reference"],
      ["hand_check.py", "hand"],
      ["eye_check.py", "eye"],
      ["bend_check.py", "bend"],
      ["accessory_check.py", "accessory"],
    ])("%s leaves its results and image", (_, name) => {
      expect(existsSync(made(`${name}.json`)), passed.final).toBe(true);
      expect(Object.keys(read(name))).not.toEqual([]);
      if (name !== "bend") expect(existsSync(made(`${name}.png`))).toBe(true);
    });

    // For tools without a result file, look at the last thing they print
    test.each([
      ["pierce.py", /T-pose \/ Hair \+ Shirt \/ intersections: \d+/],
      ["review.ts", new RegExp(`motion check of ${ACCESSORY}: passed`)],
      ["swing.ts", new RegExp(`swing check of ${ACCESSORY}: passed`)],
      ["automated tests", /Tests\s+\d+ passed/],
    ])("%s runs to the end", (_, last) => {
      expect(passed.final).toMatch(last);
    });

    test("reference_view.py draws up to the last image", () => {
      expect(existsSync(made("fit-expressions.png"))).toBe(true);
    });

    test("compares the accessory with the sample for each view, using the texture and color of the material", () => {
      const got = read("accessory");
      // The sample is a drawing of the model itself, so they overlap almost completely
      for (const view of ["front", "textured side"]) {
        const value = (key: string) => got[`AccessoryPin / ${view} / ${key}`];
        expect(value("overlap"), view).toBeGreaterThan(0.95);
        expect(value("color difference (median ΔE)"), view).toBeLessThan(2);
      }
    });

    test("the eye check can read the lines and the irises even with single-color lashes without a texture", () => {
      // The design sheet is a drawing of the model itself, so the differences of the lines and the irises are small
      const got = read("eye");
      expect(got["design / lash band thickness difference (mm)"]).toBeLessThan(
        0.6,
      );
      expect(got["design / iris center offset (mm)"]).toBeLessThan(0.6);
      expect(got["design / iris color difference (median ΔE)"]).toBeLessThan(5);
    });
  });
});
