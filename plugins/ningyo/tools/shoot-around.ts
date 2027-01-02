// Captures the body, the face and all expressions of a model from many directions, and arranges them in 3 images. Use it so that flaws at the sides and the back are not missed by looking only at the front.
// Usage: ningyo run tools/shoot-around.ts <output folder> <model name>
// The output is <output folder>/{body,face,expressions}.png. In body, row 1 is 8 horizontal directions, and row 2 is the same 8 directions, alternating between 30 degrees looking down and 20 degrees looking up.
// The single images are <output folder>/{body,face,expressions}/<row>/<column from 00>.png. Like tools/shoot.ts, it names the images that are changed, new or the same as the files that were there, also for the 3 images.
// In face, row 1 goes up to 90 degrees left and right, and row 2 looks down, looks up and is near the top. expressions has pairs of rows, with the front above and 40 degrees to the side below (accessories are taken off). The order is neutral, happy, relaxed, sad, angry, surprised, blink,
// and in the next pair blinkLeft, blinkRight, aa, ih, ou, ee, oh.
// It starts its own viewer and closes it at the end. To use a viewer that is already running, set VIEWER to its URL. SIZE, SCALE and BG (the background color) are the same as in tools/shoot.ts.
import { execFile } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";
import { save } from "./captured.ts";
import { readGlb } from "./model/glb.ts";
import { PROJECT } from "./places.ts";
import { withViewer } from "./viewer.ts";

const [out, model] = process.argv.slice(2);
if (!out || !model)
  throw new Error(
    "Usage: ningyo run tools/shoot-around.ts <output folder> <model name>",
  );
const file = [
  `characters/${model}/dist/${model}.vrm`,
  `.tmp/models/${model}.vrm`,
]
  .map((f) => join(PROJECT, f))
  .find((f) => existsSync(f));
if (!file) throw new Error(`there is no VRM for ${model}`);

// Decide the range to show from the height. The body is measured up to the hair, and the face up to the top of the head (if hair tied up high were included, the chin would go out of the frame)
const { json } = readGlb(file);
const top = (meshes: typeof json.meshes) =>
  Math.max(
    ...meshes.flatMap((m) =>
      m.primitives.map(
        (p) => json.accessors[p.attributes.POSITION].max?.[1] ?? 0,
      ),
    ),
  );
const tall = top(json.meshes);
const skull = json.nodes.find((n) => n.name === "Face")?.mesh;
const crown =
  skull === undefined
    ? tall
    : Math.min(tall, top([json.meshes[skull]]) * 1.012);
const at =
  (middle: number, span: number, high = crown) =>
  (yaw: number, pitch: number) =>
    `orbit=${yaw},${pitch},${(high * middle).toFixed(3)},${(high * span).toFixed(3)}`;
const body = at(0.51, 1.09, tall);
const face = at(0.91, 0.2);
const near = at(0.905, 0.14);
const turns = [0, 45, 90, 135, 180, -135, -90, -45];
const expressions =
  "neutral happy relaxed sad angry surprised blink blinkLeft blinkRight aa ih ou ee oh".split(
    " ",
  );
const sheets = {
  body: [
    turns.map((a) => body(a, 0)),
    turns.map((a, i) => body(a, i % 2 ? -20 : 30)),
  ],
  face: [
    [0, 30, 60, 90, -30, -60, -90].map((a) => face(a, 0)),
    [
      [0, 40],
      [45, 40],
      [-45, 40],
      [0, -25],
      [45, -25],
      [-45, -25],
      [0, 80],
    ].map(([a, e]) => face(a, e)),
  ],
  expressions: [expressions.slice(0, 7), expressions.slice(7)].flatMap((some) =>
    [0, 40].map((a) => some.map((e) => `${near(a, 0)};hide=all;${e}=1`)),
  ),
};

const run = promisify(execFile);
await withViewer(async (viewer) => {
  const jobs = Object.entries(sheets).flatMap(([name, rows]) =>
    rows.map((shots, i) => ({ folder: join(out, name, `${i + 1}`), shots })),
  );
  const worker = async () => {
    for (let job = jobs.shift(); job; job = jobs.shift()) {
      const [first, ...rest] = job.shots;
      const { stdout } = await run(
        "node",
        [
          join(import.meta.dirname, "shoot.ts"),
          job.folder,
          `model=${model};motion=;${first}`,
          ...rest,
        ],
        { env: { ...process.env, VIEWER: viewer } },
      );
      process.stdout.write(stdout);
    }
  };
  // Drawing gets stuck if too many Chromes are open, so use at most 4
  await Promise.all(Array.from({ length: 4 }, worker));
});
// Arrange them outside the output folder, so that they can be compared with the images that were there
const draft = mkdtempSync(join(tmpdir(), "ningyo-around-"));
try {
  const images = new Map<string, Buffer>();
  for (const [name, rows] of Object.entries(sheets)) {
    const sheet = join(draft, `${name}.png`);
    await run("uv", [
      "run",
      join(import.meta.dirname, "contact_sheet.py"),
      sheet,
      ...rows.map((_, i) => join(out, name, `${i + 1}`)),
    ]);
    images.set(`${name}.png`, readFileSync(sheet));
  }
  console.log(save(out, images));
} finally {
  rmSync(draft, { recursive: true });
}
