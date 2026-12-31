// Captures a neutral model in the pose of the turnaround from 4 directions, as base images for drawing the design sheets. They show the arm angle, the size of the figure and the height of each body part.
// Usage: ningyo run tools/shoot-base.ts <output folder> <model name> (needs the VRM: run ningyo model:start and ningyo model:build first)
// The output is <output folder>/{front,left,back,right}.png (left and right are the character's own). The 4 images have the same scale and the same ground line, on a plain light gray background.
// It starts its own viewer and closes it at the end. To use a viewer that is already running, set VIEWER to its URL. SIZE (1900x2000 if not set. The images are smaller, because it is the size of the window) and BG (the background color) are the same as in tools/shoot.ts.
import { spawn } from "node:child_process";
import { once } from "node:events";
import { existsSync, renameSync } from "node:fs";
import { join } from "node:path";
import { PROJECT } from "./places.ts";
import { withViewer } from "./viewer.ts";

const [out, model] = process.argv.slice(2);
if (!out || !model)
  throw new Error(
    "Usage: ningyo run tools/shoot-base.ts <output folder> <model name>",
  );
const file = `characters/${model}/dist/${model}.vrm`;
if (!existsSync(join(PROJECT, file))) {
  console.error(
    `✗ ${file} does not exist. Make it with \`ningyo model:build ${model}\``,
  );
  process.exit(1);
}

// The order of the figures on the turnaround
const views = ["front", "left", "back", "right"];
const code = await withViewer(async (viewer) => {
  const child = spawn(
    process.execPath,
    [
      join(import.meta.dirname, "shoot.ts"),
      out,
      ...views.map((view) => `model=${model};motion=;view=art-${view}`),
    ],
    {
      stdio: "inherit",
      env: { SIZE: "1900x2000", BG: "#e6e6e6", ...process.env, VIEWER: viewer },
    },
  );
  return (await once(child, "close"))[0];
});
if (code !== 0) process.exit(1);
for (const [i, view] of views.entries()) {
  const to = join(out, `${view}.png`);
  renameSync(join(out, `${String(i).padStart(2, "0")}.png`), to);
  console.log(to);
}
