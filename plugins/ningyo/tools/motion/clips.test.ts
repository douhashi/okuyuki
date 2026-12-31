// Checks the written shared motions for broken poses. It uses only the shared bone lengths, so it runs without a model.
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { Vector3 } from "three";
import { afterAll, expect, test } from "vitest";
import { idOf, SHARED } from "./clips.ts";
import { STAND } from "./gentle.ts";
import { frames, inspect, readMotion, unsound } from "./inspect.ts";
import { modelOf, restOf } from "./rest.ts";
import { bake, type Clip } from "./timeline.ts";
import { writeVrma } from "./vrma.ts";

const out = mkdtempSync(join(tmpdir(), "clips-"));
afterAll(() => rmSync(out, { recursive: true }));

/** A motion that was written and read back, and the bone lengths. */
function written(clip: Clip) {
  const rest = restOf(modelOf(clip.model));
  const path = join(out, `${idOf(clip)}.vrma`);
  writeFileSync(path, writeVrma(clip.name, bake(rest, clip)));
  return [rest, readMotion(path)] as const;
}

test.each(SHARED)(
  "$name has no broken poses on the body it was made for",
  (clip) => {
    const got = inspect(...written(clip));
    expect(unsound(got)).toEqual([]);
    expect(got.alive).toBeGreaterThan(0.95);
    if (clip.base !== STAND) return;
    // The motions of a person who stands with the hands close look graceful: the knees are close together, and the lines of the hips and the shoulders are not both horizontal
    expect(got.knees).toBeLessThan(0.14);
    expect(got.counter).toBeGreaterThan(1);
  },
);

test("in happy-clasp, the fingertips that are put together close", () => {
  const clip = SHARED.find((clip) => idOf(clip) === "happy-clasp") as Clip;
  // The hands are together from 1.3 to 3.2 seconds. Look every 1/30 second
  const gaps = frames(...written(clip))
    .slice(39, 97)
    .map(({ at }) =>
      (at.get("leftMiddleDistal") as Vector3).distanceTo(
        at.get("rightMiddleDistal") as Vector3,
      ),
    );
  expect(Math.max(...gaps)).toBeLessThan(0.035);
});
