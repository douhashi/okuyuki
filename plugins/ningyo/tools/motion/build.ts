// Writes the motions (list.ts) as VRMA and prints the measured values (`ningyo motions:build`). The bone lengths come from the T-pose of the model chosen for each motion.
// Usage: ningyo run tools/motion/build.ts <output folder> [motion id ...] (with ids, only those motions are written. With .tmp/motions as the output folder, you can see them in the viewer before delivering them)
// If the existing motion is the same except for rounding error, it is not rewritten. This way, a different build of node alone does not make the kept motions and the production records need a re-check.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { idOf } from "./clips.ts";
import { report } from "./inspect.ts";
import { CLIPS } from "./list.ts";
import { modelOf, restOf } from "./rest.ts";
import { differences } from "./same.ts";
import { bake, missed } from "./timeline.ts";
import { writeVrma } from "./vrma.ts";

const [out, ...only] = process.argv.slice(2);
if (!out)
  throw new Error(
    "Usage: ningyo run tools/motion/build.ts <output folder> [motion id ...]",
  );
const unknown = only.filter((id) => !CLIPS.some((clip) => idOf(clip) === id));
if (unknown.length)
  throw new Error(`there is no such motion: ${unknown.join(", ")}`);
const chosen = CLIPS.filter(
  (clip) => !only.length || only.includes(idOf(clip)),
);
mkdirSync(out, { recursive: true });
for (const [model, clips] of Map.groupBy(chosen, (clip) => clip.model)) {
  const rest = restOf(modelOf(model));
  const files = clips.map((clip) => {
    const file = resolve(out, `${idOf(clip)}.vrma`);
    const made = writeVrma(clip.name, bake(rest, clip));
    if (!existsSync(file) || differences(readFileSync(file), made).length)
      writeFileSync(file, made);
    return file;
  });
  console.log(`bone lengths of ${model}`);
  report(modelOf(model), files);
  for (const clip of clips)
    for (const { side, time, short } of missed(rest, clip))
      console.log(
        `⚠ ${idOf(clip)}: at ${time.toFixed(1)} s, the ${side === "left" ? "left" : "right"} wrist is ${(short * 100).toFixed(1)}cm short of the written position. Bring the position closer to the chest, or reach it with the shoulder (shoulder) and the direction of the body`,
      );
}
