// Checks the poke-through that can be seen in the motions of the model's set, and the folds, holes and sinking in those motions and in extreme poses (vitest). visible.ts defines how to measure the poke-through and its limits, and strain.ts the rest.
// Usage: call checkStrain from the test of a character. pairs, skin and close name the parts to look at, and the limits are the same for every character. To see the current values, run `REPORT=1 ningyo test characters/<name>/`.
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
import type { Job, Result } from "./strain-worker.ts";
import {
  described,
  judged,
  type Kept,
  mistaken,
  type Watched,
} from "./visible.ts";

/** The ratios of the time to measure in a motion. */
const PARTS = Array.from({ length: 19 }, (_, i) => (i + 1) / 20);
/** The ratios of the time to measure in an extreme pose. The pose is held between 0.27 and 0.67. */
const HELD = [0.45, 0.6];

/** The limit for each rule. "fold/material" is the length of sharply folded edges (mm), "hole/material+material" is a hole where the background shows through (mm²), "sink/material/material" is the depth of sinking (mm), and "loose/..." is the length of a piece that looks separated (mm). They are written in the same way as the arguments of strain.ts. With Infinity, the value is only printed. */
export type Limits = Record<string, number>;

export interface Options extends Watched {
  limits?: Limits;
  /** For each motion id or name of an extreme pose, the values that differ from limits. */
  own?: Record<string, Limits>;
  /** The poke-through that stays on purpose, for each motion. */
  kept?: Kept[];
}
const OPTIONS = ["pairs", "skin", "close", "limits", "own", "kept"];
/** The settings that would not be measured, and how to write them. */
function unread(options: object) {
  const { limits, own } = options as Options;
  const wrong = [
    ...Object.keys(options).filter((key) => !OPTIONS.includes(key)),
    ...[limits ?? {}, ...Object.values(own ?? {})]
      .flatMap(Object.keys)
      .filter((rule) => !/^(fold|hole|sink|loose)\//.test(rule)),
    ...OPTIONS.slice(0, 3)
      .filter((key) => !(key in options))
      .map((key) => `${key} is missing`),
  ];
  if (!wrong.length) return [];
  return [
    ...wrong,
    'the number of crossing triangles has no limit any more. Write checkStrain(name, { pairs, skin, close, limits, own, kept }): "material/material" goes to pairs without a number, fold, hole, sink and loose stay in limits and own, and what may stay visible goes to kept with a reason. See docs/pipeline.md#visible-poke-through',
  ];
}

/** name: the name under characters/. */
export function checkStrain(name: string, options: Options) {
  const wrong = unread(options);
  if (wrong.length) {
    test(
      `the settings of checkStrain for ${name} can be read`,
      {
        timeout,
      },
      () => expect(wrong).toEqual([]),
    );
    return;
  }
  const { pairs, skin, close, limits = {}, own = {}, kept = [] } = options;
  const path = modelOf(name);
  const there = existsSync(path);
  const set = JSON.parse(readFileSync(resolve(PROJECT, setOf(name)), "utf8"));
  const used = [...new Set(motionsOf(set).map(([, { id }]) => id))];

  test(`every poke-through that ${name} keeps has a reason, a motion and a pair`, {
    timeout,
  }, () => {
    expect(mistaken(kept, pairs, used)).toEqual([]);
  });

  /** Measure the rules at each ratio of the time in parts, and look at the pairs. Returns the rules over their limits, and the visible poke-through over its limits. */
  const check = async (
    id: string,
    vrma: string | Uint8Array,
    parts: number[],
    watched: Watched,
  ) => {
    const allowed = { ...limits, ...own[id] };
    const { looked, measured, worst, sights, counts } =
      await new Promise<Result>((done, fail) => {
        new Worker(resolve(import.meta.dirname, "strain-worker.ts"), {
          workerData: {
            ...{ path, vrma, parts, watched },
            rules: Object.keys(allowed),
          } satisfies Job,
        })
          .once("message", done)
          .once("error", fail);
      });
    const poking = judged(
      sights,
      kept.filter(({ motion }) => motion === id),
    );
    if (process.env.REPORT)
      console.log(
        [
          `${name} ${id}`,
          ...Object.entries(worst)
            .filter(([, { value }]) => value)
            .map(
              ([rule, { value, time }]) =>
                `${rule}: ${+value.toFixed(1)} (${time.toFixed(2)} s, limit ${allowed[rule]})`,
            ),
          ...poking.map(
            (one) =>
              `${described(one)}, ${counts[one.pair]} pairs of triangles`,
          ),
        ].join("\n  "),
      );
    expect(measured).toBe(parts.length);
    expect(looked).toBeGreaterThan(0);
    const over = Object.entries(worst).filter(
      ([rule, { value }]) => value > allowed[rule],
    );
    return {
      rules: Object.fromEntries(over),
      visible: poking.filter((one) => one.over).map(described),
    };
  };

  // The motions do not affect each other, so measure them side by side. When other work runs at the same time, one motion takes more than a minute
  describe
    .skipIf(!there)
    .concurrent(
      `poke-through and folds when ${name} moves`,
      { timeout },
      () => {
        const fileOf = (id: string) => resolve(PROJECT, `motions/${id}.vrma`);
        test.skipIf(!existsSync(fileOf(used[0]))).each(used)(
          "%s",
          async (id) => {
            const watched = { pairs, skin, close };
            expect(await check(id, fileOf(id), PARTS, watched)).toEqual({
              rules: {},
              visible: [],
            });
          },
        );

        const poses = there ? extremes(restOf(modelOf(name))) : [];
        test("every motion and pose with changed values exists", () => {
          expect([...CLIPS.map(idOf), ...poses.map((p) => p.id)]).toEqual(
            expect.arrayContaining(Object.keys(own)),
          );
        });
        // Nobody sees these poses, and most of them push wide clothes into the body, so what can be seen of them is only printed
        test.each(poses)("extreme pose $id", async ({ id, vrma }) => {
          const watched = {
            pairs: process.env.REPORT ? pairs : [],
            skin,
            close,
          };
          const { rules } = await check(id, vrma, HELD, watched);
          expect(rules).toEqual({});
        });
      },
    );
}
