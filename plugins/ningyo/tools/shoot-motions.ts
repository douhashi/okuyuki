// Captures every motion in motions/, 3 images each, for each model. Use it to compare with the state before a fix and see whether the shape breaks in the middle of a motion.
// Usage: ningyo run tools/shoot-motions.ts <output folder> <model name> ...
// The output starts at <output folder>/<model name>/<motion>/00.png. It captures 20%, 50% and 80% of the length of the motion, from the front and from 35 degrees left and right.
// To look at more times and directions, pass PARTS=0.1,0.3,0.5,0.7,0.9 (ratios of the length of the motion) and TURNS=0,45,90,180 (degrees). All combinations are captured, in the order of the directions for each time.
// ORBIT=1.45,0.45 (height of the center, height to show, m) enlarges one part. MOTIONS=.tmp/motions captures the motions in the draft folder (the output of tools/motion/extremes.ts, or motions before they are written to motions/). Motions in other places cannot be captured, because the viewer cannot open them.
// It starts its own viewer and closes it at the end. To use a viewer that is already running, set VIEWER to its URL. SIZE and SCALE are the same as in tools/shoot.ts. tools/contact_sheet.py arranges the images.
import { execFile } from "node:child_process";
import { globSync } from "node:fs";
import { basename, join, relative, resolve } from "node:path";
import { promisify } from "node:util";
import { duration } from "./model/rehearse.ts";
import { PROJECT } from "./places.ts";
import { withViewer } from "./viewer.ts";

const [out, ...models] = process.argv.slice(2);
if (!out || !models.length)
  throw new Error(
    "Usage: ningyo run tools/shoot-motions.ts <output folder> <model name> ...",
  );
const files = globSync(
  resolve(PROJECT, process.env.MOTIONS ?? "motions", "*.vrma"),
).sort();
if (!files.length)
  throw new Error(
    "there are no motions. Write them with `ningyo motions:build`, or get them from where they are kept",
  );
const jobs = models.flatMap((model) =>
  files.map((file) => ({ model, file, name: basename(file, ".vrma") })),
);

const numbers = (text?: string) => text?.split(",").map(Number);
const [parts, turns] = [process.env.PARTS, process.env.TURNS].map(numbers);
/** The [ratio of the time, direction] to capture. */
const shots =
  parts || turns
    ? (parts ?? [0.5]).flatMap((p) => (turns ?? [0]).map((t) => [p, t]))
    : [
        [0.2, 0],
        [0.5, -35],
        [0.8, 35],
      ];

const run = promisify(execFile);
await withViewer(async (viewer) => {
  // Ask the viewer for the names, so that the file in the given place is opened even if both the real folder and the draft folder have a motion with that name
  const { motions }: { motions: { name: string; path: string }[] } = await (
    await fetch(new URL("api/files", viewer))
  ).json();
  const labels = new Map(
    files.map((file) => {
      const path = relative(PROJECT, file);
      const found = motions.find((motion) => motion.path === path);
      if (!found)
        throw new Error(`${path} is in a place the viewer cannot open`);
      return [file, found.name];
    }),
  );
  const worker = async () => {
    for (let job = jobs.shift(); job; job = jobs.shift()) {
      const { model, name, file } = job;
      const length = duration(file);
      const frames = shots.map(
        ([part, turn]) =>
          `sim=${(length * part).toFixed(2)};turn=${turn};${process.env.ORBIT ? `orbit=0,0,${process.env.ORBIT}` : "view=full"}`,
      );
      frames[0] = `model=${model};motion=${labels.get(file)};${frames[0]}`;
      const { stdout } = await run(
        "node",
        [
          resolve(import.meta.dirname, "shoot.ts"),
          join(out, model, name),
          ...frames,
        ],
        { env: { ...process.env, VIEWER: viewer } },
      );
      process.stdout.write(stdout);
    }
  };
  // Drawing gets stuck if too many Chromes are open, so use at most 4
  await Promise.all(Array.from({ length: 4 }, worker));
});
