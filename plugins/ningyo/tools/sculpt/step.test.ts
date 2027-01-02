// Checks, by running real steps on a small model, that a value that could not be measured (infinity or NaN) never lets a step pass, and that the record stays valid JSON and says which value it was.
// It also checks that a reused comparison gives the same verdict and record as running it again, and that model:pass-all goes through every step. step_test.py covers what is reused and what is not.
import { spawnSync } from "node:child_process";
import {
  appendFileSync,
  chmodSync,
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, dirname, join } from "node:path";
import {
  afterAll,
  beforeAll,
  beforeEach,
  describe,
  expect,
  test,
} from "vitest";
import { ROOT } from "../places.ts";
import { parseBook, STEPS, unmeasured } from "../records.ts";

/** Make a model with a box as the body and the front half of an egg as the face, a head reference of the same shape, and design sheets. Nothing is drawn at the mouth, so its line cannot be measured. */
const PREPARE = `# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88"]
# ///
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
import cv2
import numpy as np
from vrm import Writer, material

at = Path("characters/mini")
for folder in ("build", "design", "dist", "reference"):
    (at / folder).mkdir(parents=True)
SIZE = 41
turn, tilt = (a.ravel() for a in np.meshgrid(*[np.radians(np.linspace(-80, 80, SIZE))] * 2))
face = np.stack([0.08 * np.sin(turn) * np.cos(tilt), 1.5 + 0.1 * np.sin(tilt), 0.08 * np.cos(turn) * np.cos(tilt)], 1)
a = np.arange(SIZE * SIZE).reshape(SIZE, SIZE)
a, b, c, d = (q.ravel() for q in (a[:-1, :-1], a[:-1, 1:], a[1:, 1:], a[1:, :-1]))
front = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
box = np.array([(x, y, z) for x in (-0.15, 0.15) for y in (0, 1.42) for z in (-0.1, 0.1)])
sides = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])

w = Writer()
for name, v, f in (("Face", face, front), ("Shirt", box, sides)):
    data = {"POSITION": v, "NORMAL": v * 0 + (0, 0, 1), "TEXCOORD_0": v[:, :2] * 0, "WEIGHTS_0": np.tile((1, 0, 0, 0), (len(v), 1))}
    p = {k: w.accessor(q.astype("f4"), f"VEC{q.shape[1]}", k == "POSITION") for k, q in data.items()} | {"JOINTS_0": w.accessor(np.zeros((len(v), 4), "u2"), "VEC4")}
    w.g["meshes"].append({"name": name, "primitives": [{"attributes": p, "indices": w.accessor(f.astype("u4").ravel(), "SCALAR"), "material": material(w, name, {"color": (90, 90, 90)})}]})
    w.g["nodes"].append({"name": name, "mesh": len(w.g["meshes"]) - 1})
w.save(at / "dist/mini.vrm")
(at / "build/skeleton.py").write_text("")
np.savez(at / "reference/body.npz", vertices=box)
inside = {f"{part}/{k}": q for part in ("sclera", "iris") for k, q in (("v", face - (0, 0, 0.05)), ("f", front))}
np.savez(at / "reference/head.npz", **{"skin/v": face, "skin/f": front}, **inside)

# 1 pixel is 1.5mm. The figures are a little wider than the model
K, GROUND = 0.0015, 1500
blank = lambda h, w: np.full((h, w, 3), 220, np.uint8)
sheet, views = blank(1900, 3410), {}
for name, middle, across, toward in (("front", 430, [1, 0, 0], [0, 0, 1]), ("left", 1280, [0, 0, -1], [1, 0, 0]), ("back", 2130, [-1, 0, 0], [0, 0, -1]), ("right", 2980, [0, 0, 1], [-1, 0, 0])):
    views[name] = {"middle": middle, "across": across, "toward": toward}
    wide = 104 if across[0] else 70
    sheet[GROUND - 1067 : GROUND, middle - wide : middle + wide] = 90
for name, im in (("turnaround", sheet), ("face", blank(1900, 1900)), ("expressions", blank(1300, 1950)), ("gestures", blank(1300, 1950))):
    cv2.imwrite(str(at / f"design/{name}.png"), im)
rim = face[a[:4]].tolist()
marks = {"low": 1.42, "brow": 1.55, "nose": 1.47, "mouth": 1.45, "chin": 1.4, "eye": [p[:2] for p in rim], "tip": 0.08}
(at / "build/art.json").write_text(json.dumps({
    "image": "../design/turnaround.png", "metres_per_pixel": K, "ground": GROUND, "hands": 0.43, "skip": [], "views": views,
    "face": {"image": "../design/face.png", "metres_per_pixel": 0.0002, "middle": 950, "chin": 1.4, "chin_row": 1200, "box": [700, 700, 1200, 1250], "eyes": [1000, 750, 1150, 900], "iris": "#7288ae", "eye_shift": [0, 0], "mouth": [900, 1000, 1000, 1050]},
    "body": {"fit": {}, "parts": {}, "face": {"marks": marks, "low": 1.42, "skip": []}},
}))
Path("docs/business").mkdir(parents=True)
Path("docs/business/mini.md").write_text("# Mini\\n")
`;
/** Start the record again, with only these steps as passed, without running their checks. */
const SKIP = `import os
import sys

sys.path.insert(0, os.environ["NINGYO_ROOT"] + "/tools/sculpt")
from step import Work

work = Work("mini")
work.book.unlink(missing_ok=True)
for step in sys.argv[1:]:
    work.passed(step, {}, work.hashes(step))
`;

const timeout = 300_000;
const at = mkdtempSync(join(tmpdir(), "step-"));
const own = join(at, "characters/mini");
const book = join(own, "progress.json");
type Settings = {
  views: { back: { middle: number } };
  limits: { design: { for: string[]; min: number; why: string }[] };
};
type Run = { code: number | null; out: string };

const write = (path: string, text: string) => {
  mkdirSync(dirname(join(at, path)), { recursive: true });
  writeFileSync(join(at, path), text);
};
function uv(...args: string[]): Run {
  const { status, stdout, stderr } = spawnSync("uv", ["run", ...args], {
    cwd: at,
    env: { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at },
    encoding: "utf8",
  });
  return { code: status, out: stdout + stderr };
}
const step = (...args: string[]) =>
  uv(join(ROOT, "tools/sculpt/step.py"), ...args);
const skip = (...steps: string[]) => {
  const { code, out } = uv("skip.py", ...steps);
  expect(code, out).toBe(0);
};
const art = join(own, "build/art.json");
/** Change the settings with this function. */
const set = (change: (kept: Settings) => void) => {
  const kept = JSON.parse(readFileSync(art, "utf8"));
  change(kept);
  writeFileSync(art, JSON.stringify(kept));
};
const before = (id: string) => STEPS.slice(0, STEPS.indexOf(id));

const MOUTH = "face / mouth line / center offset (mm)";
const COLOR = "turnaround / back / color difference (median ΔE)";

beforeAll(() => {
  write("prepare.py", PREPARE);
  write("skip.py", SKIP);
  const { code, out } = uv("prepare.py");
  expect(code, out).toBe(0);
  // Without an upper limit, only the infinity itself can make the step fail
  set((kept) => {
    const why = "there is no line yet";
    kept.limits = { design: [{ for: ["face / mouth"], min: 0, why }] };
  });
}, timeout);
afterAll(() => rmSync(at, { recursive: true }));

/** Run a step that has a value that cannot be measured, and check everything that shows whether it passed. */
function fails(id: string, name: string, measured: string) {
  skip(...before(id));
  const { code, out } = step("pass", "mini", id);
  const text = readFileSync(book, "utf8");
  // JSON.parse also shows that the file is valid JSON
  const record: ReturnType<typeof parseBook> = JSON.parse(text);
  expect(Object.keys(record), out).toContain(id);
  expect(record[id]?.design_values, out).toHaveProperty([name], null);
  expect(code, out).toBe(1);
  expect(out).toContain(`✗ ${name}: could not be measured (${measured})`);
  const next = STEPS[STEPS.indexOf(id) + 1];
  const refused = `needs re-check\t${id}  could not be measured: `;
  // A record written by an older version has the bare words
  for (const old of ["null", "Infinity", "-Infinity", "NaN"]) {
    const written = text.replaceAll(": null", `: ${old}`);
    expect(unmeasured(parseBook(written))).toContain(`${id} / ${name}`);
    writeFileSync(book, written);
    const state = step("status", "mini").out;
    const line = state.split("\n").find((k) => k.includes(`\t${id}`));
    expect(line, state).toContain(refused);
    expect(line).toContain(name);
  }
  // A later step cannot start
  const ready = step("ready", "mini", next);
  expect(ready.code, ready.out).toBe(1);
  expect(ready.out).toContain(`the earlier step \`${id}\`: needs re-check`);
}

test("a step with an infinite value does not pass, and the value stays in the record as null", {
  timeout,
}, () => {
  fails("head", MOUTH, "inf");
});

test("a step with a NaN does not pass, and the value stays in the record as null", {
  timeout,
}, () => {
  // The model is placed beside the figure, so there is no pixel whose color can be compared
  const shift = (by: number) =>
    set(({ views }) => {
      views.back.middle += by;
    });
  shift(-250);
  try {
    fails("texture", COLOR, "nan");
  } finally {
    shift(250);
  }
});

test("a failure with only finite values deletes the record, and whole center columns are measured as before", {
  timeout,
}, () => {
  skip(...before("hair"), "hair");
  const { code, out } = step("pass", "mini", "hair");
  expect(code, out).toBe(1);
  expect(out).toContain("✗ turnaround / left / overlap: ");
  expect(Object.keys(JSON.parse(readFileSync(book, "utf8")))).toEqual(
    before("hair"),
  );
  const made = readFileSync(join(at, ".tmp/mini-check/art.json"), "utf8");
  const got = Object.entries(JSON.parse(made.replaceAll("Infinity", "null")))
    .filter(([name]) => name.startsWith("turnaround"))
    .map(([, value]) => value);
  // For each view: overlap, outline error (mean and 95%) and color difference
  const kept = [
    [0.90014, 14.81256, 81, 0.42143],
    [0.87874, 11.23592, 55.82477, 0.42143],
    [0.8534, 20.24873, 154.79535, 0.42143],
    [0.87874, 11.23592, 55.82477, 0.42143],
  ].flat();
  expect(got).toHaveLength(kept.length);
  got.forEach((value, i) => {
    expect(value).toBeCloseTo(kept[i], 3);
  });
});

test("a step gives the same verdict, record and files with a reused comparison as after running it again", {
  timeout,
}, () => {
  const kept = join(at, ".tmp/cache/checks/mini");
  const results = () => {
    skip(...before("eyes"));
    const { code, out } = step("pass", "mini", "eyes");
    return {
      how: out.match(/^(?:measured|reused) art\b/m)?.[0],
      out,
      result: {
        code,
        // From here on, the verdict of this step: the values next to their limits
        verdict: out.split("\ndesign sheets\n")[1],
        book: readFileSync(book, "utf8"),
        ...Object.fromEntries(
          ["art.json", "art.png", "art.txt"].map((name) => [
            name,
            readFileSync(join(at, ".tmp/mini-check", name), "base64"),
          ]),
        ),
      },
    };
  };
  rmSync(kept, { recursive: true, force: true });
  const first = results();
  const reused = results();
  rmSync(kept, { recursive: true });
  const again = results();
  // The output says why a result was not kept or not used
  const said = [first.out, reused.out, again.out].join("\n");
  expect([first.how, reused.how, again.how], said).toEqual([
    "measured art",
    "reused art",
    "measured art",
  ]);
  expect(reused.result).toEqual(again.result);
  expect(first.result).toEqual(again.result);
  expect(reused.result.verdict).toContain("✗ ");
});

/** Stands in for uv and node, so that only step.py itself is real. They write down what was run, write results that are within the limits, and do what the test put in <name>.sh. */
const UV = `#!/bin/sh
here=$(dirname "$0")
case "$1" in
--version) echo "uv 1"; exit ;;
sync) exit ;;
python) echo "$here/env/bin/python"; exit ;;
esac
name=$(basename "$2" .py)
for arg; do
  case "$arg" in
  */cache/checks/*/art.json) cp "$here/values.json" "$arg" ;;
  */cache/checks/*.json) echo "{\\"$name\\": {}}" > "$arg" ;;
  */cache/checks/*) echo "$name" > "$arg" ;;
  esac
done
case "$arg" in body | head | expressions) echo "$name $arg" ;; *) echo "$name" ;; esac >> "$here/calls"
if [ -e "$here/$name.sh" ]; then . "$here/$name.sh"; fi
`;
const NODE = `#!/bin/sh
here=$(dirname "$0")
name=$2
case "$2" in
JSON*) echo 24; exit ;;
model:build) cat characters/mini/build/shape.txt > characters/mini/dist/mini.vrm ;;
run) name=$(basename "$3" .ts) ;;
esac
echo "$name" >> "$here/calls"
if [ -e "$here/$name.sh" ]; then . "$here/$name.sh"; fi
`;
const VALUES = {
  "turnaround / front / overlap": 0.95,
  "turnaround / front / outline error (mean mm)": 1,
  "turnaround / front / outline error (95% mm)": 2,
  "turnaround / front / color difference (median ΔE)": 1,
  "turnaround / left / skin in the profile": 1,
  [MOUTH]: 0.5,
  "hair / background seen through hair (worst view mm²)": 0,
  "hair / eyebrow ratio hidden by bangs (worst expression and strength)": 0,
  "mesh and weights / area flipped by an expression (mm²)": 0,
  "mesh and weights / folded hair strand area (mm²)": 0,
  "mesh and weights / weight sum error": 0,
  "mesh and weights / non-finite values": 0,
  "mesh and weights / UV outside the texture": 0,
};

describe("model:pass-all", () => {
  const project = join(at, "all");
  const own = join(project, "characters/mini");
  const bin = join(at, "bin");
  const calls = join(bin, "calls");
  const shape = join(own, "build/shape.txt");
  let python = "";
  const records = () =>
    JSON.parse(readFileSync(join(own, "progress.json"), "utf8"));
  /** Run a command of step.py, and return what it ran. */
  const run = (...args: string[]) => {
    rmSync(calls, { force: true });
    const path = join(ROOT, "tools/sculpt/step.py");
    const { status, stdout, stderr } = spawnSync(python, [path, ...args], {
      cwd: project,
      env: {
        ...process.env,
        NINGYO_PROJECT: project,
        PATH: `${bin}${delimiter}${process.env.PATH}`,
      },
      encoding: "utf8",
    });
    return {
      code: status,
      out: stdout + stderr,
      ran: existsSync(calls)
        ? readFileSync(calls, "utf8").trim().split("\n").sort()
        : [],
    };
  };

  beforeAll(() => {
    const path = join(ROOT, "tools/sculpt/step.py");
    expect(step("status", "mini").code).toBe(0); // so that its libraries are there
    python = spawnSync("uv", ["python", "find", "--script", path], {
      encoding: "utf8",
    }).stdout.trim();
    for (const part of ["characters", "docs"])
      cpSync(join(at, part), join(project, part), { recursive: true });
    for (const [path, text] of Object.entries({
      "bin/uv": UV,
      "bin/node": NODE,
      "bin/values.json": JSON.stringify(VALUES),
      "bin/env/pyvenv.cfg": "",
      "all/node_modules/a.js": "",
      "all/motions/wave.vrma": "",
      "all/characters/mini/mini.test.ts": "",
      "all/characters/mini/motions.json": JSON.stringify({
        motions: { Greeting: { id: "wave" } },
      }),
      "all/characters/mini/reference/hand.npz": "",
    }))
      write(path, text);
    for (const name of ["uv", "node"]) chmodSync(join(bin, name), 0o755);
    const art = join(own, "build/art.json");
    const settings = JSON.parse(readFileSync(art, "utf8"));
    writeFileSync(art, JSON.stringify({ ...settings, hand: {} }));
  }, timeout);
  beforeEach(() => {
    for (const path of [join(own, "progress.json"), join(project, ".tmp")])
      rmSync(path, { recursive: true, force: true });
    for (const name of ["bend_check", "hand_check", "swing"])
      rmSync(join(bin, `${name}.sh`), { force: true });
    writeFileSync(shape, "first shape");
    writeFileSync(join(own, "dist/mini.vrm"), "first shape");
  });

  test("passes every step with one rebuild, and runs each check once", {
    timeout,
  }, () => {
    const { code, out, ran } = run("pass-all", "mini");
    expect(code, out).toBe(0);
    expect(ran, out).toEqual([
      "accessory_check",
      "bend_check",
      "compare",
      "compare body",
      "compare expressions",
      "compare head",
      "eye_check",
      "hand_check",
      "model:build",
      "model:reference",
      "quality",
      "quality body",
      "reference_view",
      "review",
      "swing",
      "test",
    ]);
    expect(Object.keys(records())).toEqual(STEPS);
    // All the images are named once, at the end
    expect(out.match(/open these images/g)).toHaveLength(1);
    expect(out).toContain("`final`: needs visual review");

    // The verdict stays as long as the VRM is the same. Nothing but the rebuild runs again
    expect(run("judge", "mini", "approve", "no flaws").code).toBe(0);
    const book = records();
    const second = run("pass-all", "mini");
    expect(second.code, second.out).toBe(0);
    expect(second.ran).toEqual(["model:build"]);
    expect(records()).toEqual(book);
    expect(run("status", "mini").out).toContain("passed\tfinal\n");

    // With another VRM, the verdict has to be made again
    appendFileSync(shape, "another shape");
    const third = run("pass-all", "mini");
    expect(third.code, third.out).toBe(0);
    expect(third.ran).toContain("quality");
    expect(records().final.visual_review).toBeUndefined();
  });

  test("stops at the first step that fails", { timeout }, () => {
    write("bin/hand_check.sh", "exit 1");
    const { code, out, ran } = run("pass-all", "mini");
    expect(code, out).toBe(1);
    expect(out).toContain("stopped at `hand`");
    expect(ran).toEqual([
      "compare",
      "hand_check",
      "model:build",
      "model:reference",
    ]);
    expect(Object.keys(records())).toEqual(["reference", "skin"]);
  });

  test("`weights` fails when the record of the swinging parts does not match the VRM", {
    timeout,
  }, () => {
    write("bin/swing.sh", "exit 1");
    const { code, out, ran } = run("pass-all", "mini");
    expect(code, out).toBe(1);
    expect(out).toContain("stopped at `weights`");
    expect(ran).toContain("swing");
    expect(Object.keys(records())).toEqual(before("weights"));
  });

  test("rebuilds the VRM for final if what it is made from changed during the run, and does not pass steps checked with the older one", {
    timeout,
  }, () => {
    write("bin/bend_check.sh", `printf more >> "${shape}"`);
    const { code, out, ran } = run("pass-all", "mini");
    expect(code, out).toBe(1);
    expect(ran.filter((name) => name === "model:build")).toHaveLength(2);
    expect(out).toContain("the VRM changed during the run");
  });
});
