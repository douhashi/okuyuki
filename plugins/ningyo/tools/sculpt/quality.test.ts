// Checks with color samples that the test for the iris color (like in quality.py) selects only the iris, and not the hair or the shadows of the skin. Then compares small models made of boxes with design sheets that are drawn separately, to check how see-through parts, gaps and thin mouth lines are measured.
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

/** Run a script that prints JSON, with the tools of this folder. */
function run(script: string, ...args: string[]) {
  const at = mkdtempSync(join(tmpdir(), "quality-"));
  try {
    writeFileSync(join(at, "run.py"), script);
    const env = { ...process.env, NINGYO_ROOT: ROOT, NINGYO_PROJECT: at };
    return JSON.parse(
      execFileSync("uv", ["run", join(at, "run.py"), ...args], {
        cwd: at,
        env,
        encoding: "utf8",
      }),
    );
  } finally {
    rmSync(at, { recursive: true });
  }
}

/** For each iris color, whether each color sample is selected as iris. */
const picked = (...cases: [iris: string, colors: Color[]][]) =>
  run(script, JSON.stringify(cases));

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

/** Python: write a model of boxes. Each box is (name, low corner, high corner, appearance), with its own node and material. */
const HEAD = `# /// script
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
from quality import Glb, face, judge, limits, main, paint
from vrm import Writer, material

GROUND = 224


def save(path, boxes):
    w = Writer()
    for name, low, high, look in boxes:
        v, f = [], []
        for axis in range(3):
            for sign in (-1, 1):
                a, b = np.roll(np.eye(3), -axis, 0)[1:][::sign]
                v += [np.eye(3)[axis] * sign + a * s + b * t for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                f += [[len(v) - 4 + k for k in t] for t in ((0, 1, 2), (0, 2, 3))]
        v = np.array(low) + (np.array(v) + 1) / 2 * np.subtract(high, low)
        data = {"POSITION": v, "NORMAL": v, "TEXCOORD_0": np.zeros((len(v), 2)), "WEIGHTS_0": np.tile((1, 0, 0, 0), (len(v), 1))}
        p = {k: w.accessor(q.astype("f4"), f"VEC{q.shape[1]}", k == "POSITION") for k, q in data.items()} | {"JOINTS_0": w.accessor(np.zeros((len(v), 4), "u2"), "VEC4")}
        w.g["meshes"].append({"name": name, "primitives": [{"attributes": p, "indices": w.accessor(np.array(f, "u4").ravel(), "SCALAR"), "material": material(w, name, look)}]})
        w.g["nodes"].append({"name": name, "mesh": len(w.g["meshes"]) - 1})
    w.save(path)


def caught(check):
    """What a check returns, and the names of the values outside the limits."""
    with contextlib.redirect_stdout(io.StringIO()) as shown:
        bad = check()
    return {"bad": bool(bad), "failed": [line[2:].split(": ")[0] for line in shown.getvalue().splitlines() if line.startswith("✗")]}
`;

/** A body with a white shirt that has exactly the color of the background, and a tail of hair behind it. The tail is joined to the body at the top and at the bottom, so the side views show the background between them. The left view closes that gap, and the right view leaves it open by a thin slit. An arm on the hip closes a gap in both the front and the back view. */
const FIGURE = `${HEAD}
K = 0.002
NAVY, WHITE, GOLD = (50, 60, 110), (GROUND,) * 3, (200, 150, 60)
VIEWS = {"front": ((1, 0, 0), (0, 0, 1)), "left": ((0, 0, -1), (1, 0, 0)), "back": ((-1, 0, 0), (0, 0, -1)), "right": ((0, 0, 1), (-1, 0, 0))}
BODY = [
    ("Body", (-0.12, 0, -0.08), (0.12, 1.5, 0.08), {"color": NAVY}),
    ("Shirt", (-0.09, 0.7, -0.082), (0.09, 1.25, 0.082), {"color": WHITE}),
]
TAIL = [
    ("Tail", (-0.03, 0.4, -0.25), (0.03, 1.3, -0.19), {"color": GOLD}),
    ("Top", (-0.03, 1.2, -0.19), (0.03, 1.3, -0.08), {"color": GOLD}),
    ("Tip", (-0.03, 0.4, -0.19), (0.03, 0.5, -0.08), {"color": GOLD}),
]
ARM = [
    ("Arm", (0.3, 0.7, -0.03), (0.36, 1.4, 0.03), {"color": NAVY}),
    ("Shoulder", (0.12, 1.3, -0.03), (0.3, 1.4, 0.03), {"color": NAVY}),
    ("Hand", (0.12, 0.7, -0.03), (0.3, 0.8, 0.03), {"color": NAVY}),
]
SHEER = [("Sheer", (-0.25, 0.1, -0.1), (0.25, 1.1, 0.1), {"color": (150, 90, 200), "alpha": "BLEND", "opacity": 0.6})]


def draw(boxes, slit=False):
    """The turnaround, painted box by box from the back to the front."""
    sheet = np.full((840, 2400, 3), GROUND, np.uint8)
    for i, (across, toward) in enumerate(VIEWS.values()):
        for _, low, high, look in sorted(boxes, key=lambda b: max(np.dot(b[1], toward), np.dot(b[2], toward))):
            x = sorted(round(np.dot(p, across) / K) + 300 + 600 * i for p in (low, high))
            y = [800 - round(p[1] / K) for p in (high, low)]
            at, a = np.s_[y[0] : y[1], x[0] : x[1]], look.get("opacity", 1)
            sheet[at] = np.round(sheet[at] * (1 - a) + np.array(look["color"][::-1]) * a)
    if slit:
        sheet[550:600, 2030:2033] = GROUND  # through the lower bar
    return sheet


def check(model, sheet, told=(), settings={}):
    save("model.vrm", model)
    cv2.imwrite("sheet.png", sheet)
    views = {n: {"middle": 300 + 600 * i, "across": a, "toward": t} for i, (n, (a, t)) in enumerate(VIEWS.items())}
    views["front"]["open"] = told
    Path("art.json").write_text(json.dumps({"image": "sheet.png", "metres_per_pixel": K, "ground": 800, "hands": 1, "skip": [], "views": views, "face": {"iris": "#5b75c2"}} | settings))
    got = caught(lambda: main("model.vrm", "art.json", "result.json"))
    return got | {"values": {k.removeprefix("turnaround / "): v for k, v in json.loads(Path("result.json").read_text()).items()}}


moved = lambda boxes, *by: [(n, np.add(low, by), np.add(high, by), look) for n, low, high, look in boxes]
fill = [("Fill", (-0.03, 0.5, -0.19), (0.03, 1.2, -0.08), {"color": GOLD})]
tail, arm, sheer = draw(BODY + TAIL, slit=True), draw(BODY + ARM), draw(BODY + SHEER)
out = {
    "body": check(BODY, draw(BODY)),
    "bodyMoved": check(moved(BODY, 0.03, 0, 0), draw(BODY)),
    "tail": check(BODY + TAIL, tail),
    "tailFilled": check(BODY + TAIL + fill, tail),
    "tailFilledWhite": check(BODY + TAIL + [(*fill[0][:3], {"color": WHITE})], tail),
    "tailMoved": check(BODY + moved(TAIL, 0, 0.1, 0), tail),
    "arm": check(BODY + ARM, arm, [[400, 300]]),
    "armFilled": check(BODY + ARM + [("Fill", (0.12, 0.8, -0.03), (0.3, 1.3, 0.03), {"color": WHITE})], arm, [[400, 300]]),
    "sheer": check(BODY + SHEER, sheer),
    "sheerGone": check(BODY, sheer),
}
try:
    check(BODY + ARM, arm, [[300, 200], [300, 50]])
except AssertionError as e:
    out["wrongPoint"] = str(e)
print(json.dumps(out))
`;

type Checked = {
  bad: boolean;
  failed: string[];
  values: Record<string, number>;
};
const figure = once<Record<string, Checked> & { wrongPoint: string }>(FIGURE);

/** Run a script only once, by the first test that needs it. */
function once<T>(script: string) {
  let out: T | undefined;
  return () => {
    out ??= run(script) as T;
    return out;
  };
}

const timeout = 120_000;
const passed = { bad: false, failed: [] };

test("white clothes with the color of the background are part of the body, as before", {
  timeout,
}, () => {
  const { body, bodyMoved } = figure();
  expect(body).toMatchObject(passed);
  expect(body?.values["front / overlap"]).toBeGreaterThan(0.99);
  expect(body?.values["front / outline error (95% mm)"]).toBeLessThan(2.1);
  expect(bodyMoved?.failed).toContain(
    "turnaround / front / outline error (mean mm)",
  );
});

test("a gap that is closed in one view only is not filled, and a model with the same gap passes", {
  timeout,
}, () => {
  const { tail } = figure();
  expect(tail).toMatchObject(passed);
  expect(tail?.values["left / overlap"]).toBeGreaterThan(0.99);
});

test("a model that fills the gap, also with the color of the background, or whose outline is moved fails", {
  timeout,
}, () => {
  const { tailFilled, tailFilledWhite, tailMoved } = figure();
  const mean = "turnaround / left / outline error (mean mm)";
  expect(tailFilled?.failed).toContain(mean);
  expect(tailFilledWhite?.failed).toContain(mean);
  expect(tailMoved?.failed).toContain(
    "turnaround / left / outline error (95% mm)",
  );
});

test("a gap that is closed in both views is told by a point in the settings", {
  timeout,
}, () => {
  const { arm, armFilled, wrongPoint } = figure();
  expect(arm).toMatchObject(passed);
  for (const view of ["front", "back"]) {
    expect(arm?.values[`${view} / overlap`]).toBeGreaterThan(0.99);
    expect(armFilled?.failed).toContain(
      `turnaround / ${view} / outline error (mean mm)`,
    );
  }
  expect(wrongPoint).toContain("[300, 50]");
});

test("a see-through cloth is part of the colors and the outline", {
  timeout,
}, () => {
  const { sheer, sheerGone } = figure();
  expect(sheer).toMatchObject(passed);
  expect(sheer?.values["front / color difference (median ΔE)"]).toBeLessThan(1);
  expect(sheerGone?.failed).toEqual(
    expect.arrayContaining([
      "turnaround / front / outline error (mean mm)",
      "turnaround / front / color difference (median ΔE)",
    ]),
  );
});

/** See-through plates in front of each other, and behind a solid plate. Prints the color at the middle of each column. */
const LAYERS = `${HEAD}
RED, BLUE, half = (200, 0, 0), (0, 0, 200), {"alpha": "BLEND", "opacity": 0.5}
plate = lambda name, x, z, look: (name, (x, 0, z), (x + 1, 1, z + 0.01), look)
save("model.vrm", [
    plate("RedFront", 0, 2, {"color": RED} | half), plate("BlueBack", 0, 1, {"color": BLUE} | half),
    plate("Solid", 1, 2, {"color": (100, 100, 100)}), plate("Hidden", 1, 1, {"color": RED} | half),
    plate("Skin", 2, 1, {"color": (100, 100, 100)}), plate("Blush", 2, 2, {"color": RED, "alpha": "BLEND", "opacity": 0.0}),
    plate("Faint", 3, 1, {"color": RED, "alpha": "BLEND", "opacity": 0.0}),
    plate("Low", 4, 2, {"color": BLUE, "order": 1} | half), plate("High", 4, 3, {"color": RED} | half),
])
im, made = paint(Glb("model.vrm"), *np.eye(3), (0, 1, 5, 0), 10, back=(40, 40, 40))
print(json.dumps([[im[5, 10 * i + 5, ::-1].tolist(), bool(made[5, 10 * i + 5])] for i in range(5)]))
`;

test("see-through parts are laid over what is behind them, and those that hide nothing do not change the color", {
  timeout,
}, () => {
  const near = (want: number[]) => want.map((c) => expect.closeTo(c, -0.5));
  expect(run(LAYERS)).toEqual([
    [near([110, 10, 60]), true], // red over blue over the background
    [near([100, 100, 100]), true], // hidden by a solid plate
    [near([100, 100, 100]), true], // like the blush of a face at rest
    [[0, 0, 0], false],
    [near([60, 10, 110]), true], // a higher order is laid later, even if it is behind
  ]);
});

/** A face with irises, lashes and a mouth line. The face design sheet is drawn at 8 times the size and reduced, so thin lines are mixed with the skin, as in a real one. */
const MOUTH = `${HEAD}
K, CHIN = 0.0002, 1.4
SKIN, IRIS, DARK = (250, 226, 214), (91, 117, 194), (50, 20, 20)
ART = {"face": {"image": "face.png", "metres_per_pixel": K, "middle": 300, "chin": CHIN, "chin_row": 400, "box": [100, 50, 500, 400], "eyes": [320, 80, 480, 200], "iris": "#5b75c2", "eye_shift": [0, 0], "mouth": [300, 260, 420, 360]}, "skip": []}
EYES = [("Eye", 370, 130, 430, 180, IRIS), ("Lash", 350, 110, 450, 122, DARK)]


def mouth(thick, across=0, down=0):
    """A line that rises to the outside in steps of 10 pixels, between the rows of pixels."""
    return [(f"Mouth{i}", 305 + 10 * i + across, 310.4 - 0.7 * i + down, 315 + 10 * i + across, 310.4 - 0.7 * i + thick + down, DARK) for i in range(8)]


def check(model, design):
    big = np.full((450 * 8, 600 * 8, 3), SKIN[::-1], np.uint8)
    for _, x0, y0, x1, y1, color in EYES + design:
        big[round(y0 * 8) : round(y1 * 8), round(x0 * 8) : round(x1 * 8)] = color[::-1]
    im = cv2.resize(big, (600, 450), interpolation=cv2.INTER_AREA)
    im[340:342, 390:392] = 60  # a dot that is not the mouth
    cv2.imwrite("face.png", im)
    place = lambda x, y, z: ((x - 300) * K, CHIN + (400 - y) * K, z)
    save("model.vrm", [("Face", place(50, 450, 0), place(550, 0, 0.01), {"color": SKIN})] + [(n, place(x0, y1, 0.01), place(x1, y0, 0.011), {"color": color}) for n, x0, y0, x1, y1, color in EYES + model])
    values = {f"face / {n} / {k}": float(v) for n, m in face(Glb("model.vrm"), ART, Path("."), []).items() for k, v in m.items()}
    return caught(lambda: judge(values, limits("design", {}))) | {"values": {k: v if np.isfinite(v) else None for k, v in values.items()}}


out = {}
for thick in (1, 2, 5):
    line = mouth(thick)
    out[thick] = {"same": check(line, line), "gone": check([], line), "notDrawn": check(line, []), "across": check(mouth(thick, across=9), line), "down": check(mouth(thick, down=9), line)}
print(json.dumps(out))
`;
const mouths = once<Record<number, Record<string, Checked>>>(MOUTH);
const OFFSET = "face / mouth line / center offset (mm)";
const SIZE = "face / mouth line / size difference (mm)";

test.each([1, 2, 5])(
  "the position and the width of a mouth line %d pixels thick are measured",
  {
    timeout,
  },
  (thick) => {
    const { same, across, down } = mouths()[thick] ?? {};
    expect(same).toMatchObject(passed);
    expect(same?.values[OFFSET]).toBeLessThan(0.2);
    expect(same?.values[SIZE]).toBeLessThan(0.3);
    // 9 pixels are 1.8 mm, and the limit is 1.5 mm
    for (const moved of [across, down]) {
      expect(moved?.values[OFFSET]).toBeCloseTo(1.8, 0);
      expect(moved?.failed).toContain(OFFSET);
    }
  },
);

test.each([1, 2, 5])(
  "a mouth line %d pixels thick that is missing fails",
  {
    timeout,
  },
  (thick) => {
    const { gone, notDrawn } = mouths()[thick] ?? {};
    for (const one of [gone, notDrawn]) {
      expect(one?.values[OFFSET]).toBeNull();
      expect(one?.failed).toEqual(expect.arrayContaining([OFFSET, SIZE]));
    }
  },
);
