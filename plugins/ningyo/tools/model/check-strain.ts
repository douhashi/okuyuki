// Checks the poke-through of parts that must not touch, and the folds of cloth, in the motions of the model's set and in extreme poses (vitest). strain.ts defines how to measure.
// Usage: call checkStrain from the test of a character. To decide the limits, see the current values with `REPORT=1 ningyo test characters/<name>/`.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { Worker } from "node:worker_threads";
import { describe, expect, test } from "vitest";
import { idOf } from "../motion/clips.ts";
import { extremes } from "../motion/extremes.ts";
import { CLIPS } from "../motion/list.ts";
import { modelOf, restOf } from "../motion/rest.ts";
import { motionsOf, setOf } from "../motion/set.ts";
import { PROJECT } from "../places.ts";
import { timeout } from "../timeout.ts";

/** The ratios of the time to measure in a motion. */
const PARTS = Array.from({ length: 19 }, (_, i) => (i + 1) / 20);
/** The ratios of the time to measure in an extreme pose. The pose is held between 0.27 and 0.67. */
const HELD = [0.45, 0.6];

/** The limit for each rule. "material/material" is the number of intersecting triangle pairs, "fold/material" is the length of sharply folded edges (mm), "hole/material+material" is a hole where the background shows through (mm²), and "sink/material/material" is the depth of sinking (mm). They are written in the same way as the arguments of strain.ts. With Infinity, the value is only printed. */
export type Limits = Record<string, number>;

/** name: the name under characters/. own: for each motion id or name of an extreme pose, the values that differ from limits. */
export function checkStrain(
  name: string,
  limits: Limits,
  own: Record<string, Limits> = {},
) {
  const path = modelOf(name);
  const there = existsSync(path);
  /** Measure at each time, and compare the worst value of each rule with its limit. */
  const check = async (
    id: string,
    vrma: string | Uint8Array,
    parts: number[],
    allowed: Limits,
  ) => {
    const { seen, worst } = await new Promise<{
      seen: number;
      worst: Record<string, { value: number; time: number }>;
    }>((done, fail) => {
      new Worker(resolve(import.meta.dirname, "strain-worker.ts"), {
        workerData: { path, vrma, parts, rules: Object.keys(allowed) },
      })
        .once("message", done)
        .once("error", fail);
    });
    if (process.env.REPORT)
      console.log(
        name,
        id,
        Object.entries(worst)
          .filter(([, { value }]) => value)
          .map(
            ([rule, { value, time }]) =>
              `\n  ${rule}: ${+value.toFixed(1)} (${time.toFixed(2)} s, limit ${allowed[rule]})`,
          )
          .join(""),
      );
    expect(seen).toBe(parts.length);
    const over = Object.entries(worst).filter(
      ([rule, { value }]) => value > allowed[rule],
    );
    expect(Object.fromEntries(over)).toEqual({});
  };

  // The motions do not affect each other, so measure them side by side. When other work runs at the same time, one motion takes more than a minute
  describe
    .skipIf(!there)
    .concurrent(
      `poke-through and folds when ${name} moves`,
      { timeout },
      () => {
        const set = JSON.parse(
          readFileSync(resolve(PROJECT, setOf(name)), "utf8"),
        );
        const used = [...new Set(motionsOf(set).map(([, { id }]) => id))];
        const fileOf = (id: string) => resolve(PROJECT, `motions/${id}.vrma`);
        test.skipIf(!existsSync(fileOf(used[0]))).each(used)("%s", (id) =>
          check(id, fileOf(id), PARTS, { ...limits, ...own[id] }),
        );

        const poses = there ? extremes(restOf(modelOf(name))) : [];
        test("every motion and pose with changed values exists", () => {
          expect([...CLIPS.map(idOf), ...poses.map((p) => p.id)]).toEqual(
            expect.arrayContaining(Object.keys(own)),
          );
        });
        test.each(poses)("extreme pose $id", ({ id, vrma }) =>
          check(id, vrma, HELD, { ...limits, ...own[id] }),
        );
      },
    );
}
