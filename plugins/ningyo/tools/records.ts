// Automated tests that check that the production records agree with the kept VRM and motions. Called from the project's characters/records.test.ts.
// In a repository that does not put large files in Git, the records are compared with the pointer files (tools/mark.ts) instead of the actual files, so the tests also run where the actual files do not exist.
import { existsSync, globSync, readFileSync } from "node:fs";
import { basename, join } from "node:path";
import { describe, expect, test } from "vitest";
import { mark, md5 } from "./mark.ts";
import { idOf, SHARED } from "./motion/clips.ts";
import { CLIPS } from "./motion/list.ts";
import { modelOf, restOf } from "./motion/rest.ts";
import { differences } from "./motion/same.ts";
import { type CharacterEntry, motionsOf, setOf } from "./motion/set.ts";
import { bake } from "./motion/timeline.ts";
import { writeVrma } from "./motion/vrma.ts";
import { PROJECT, ROOT } from "./places.ts";
import { timeout } from "./timeout.ts";

const at = (path: string) => join(PROJECT, path);
const read = (path: string) => JSON.parse(readFileSync(at(path), "utf8"));

/** The ids of the steps, in the order they are passed. */
export const STEPS = [
  ...readFileSync(join(ROOT, "tools/sculpt/step.py"), "utf8")
    .split("STEPS = {")[1]
    .split("\n}\n")[0]
    .matchAll(/^ {4}"([^"]+)": \{/gm),
].map((m) => m[1]);

type Entry = {
  source_hash?: string;
  reference_hash?: string;
  vrm_hash?: string;
  tools_version?: string;
  design_values?: Record<string, number | null>;
  visual_review?: { verdict: string };
};
type Book = Record<string, Entry>;

/** The record of a model. Versions before 0.10.5 wrote Infinity and NaN, which are not JSON. They mean the same as null: the value could not be measured. */
export const parseBook = (text: string): Book =>
  JSON.parse(
    text.replace(
      /^( *"(?:[^"\\]|\\.)*": )(?:-?Infinity|NaN)(?=,?$)/gm,
      "$1null",
    ),
  );

/** The values that could not be measured, as "<step> / <name>". A step that has one did not pass. */
export const unmeasured = (book: Book) =>
  Object.entries(book).flatMap(([step, { design_values = {} }]) =>
    Object.entries(design_values)
      .filter(([, value]) => value === null)
      .map(([name]) => `${step} / ${name}`),
  );

/** The models listed in characters/characters.json. */
const listed: string[] = existsSync(at("characters/characters.json"))
  ? (read("characters/characters.json") as CharacterEntry[]).flatMap(
      ({ variants }) => variants.map(({ model }) => model),
    )
  : [];
/** The models that were made step by step and are to be delivered. An unfinished model may have an incomplete record. */
const delivered = globSync("characters/*/", { cwd: PROJECT })
  .map((path) => basename(path))
  .filter(
    (name) =>
      ["reference", "progress.json"].some((k) =>
        existsSync(at(`characters/${name}/${k}`)),
      ) &&
      (listed.includes(name) || existsSync(`${modelOf(name)}.dvc`)),
  )
  .sort();

/** Check that each delivered model is the very one that passed the last final check. */
export function checkProgress() {
  test("every model listed in characters.json is kept", { timeout }, () => {
    expect(listed.filter((name) => !mark(modelOf(name)))).toEqual([]);
  });

  describe.each(delivered)("production record of %s", { timeout }, (name) => {
    const book = `characters/${name}/progress.json`;
    const record = () => parseBook(readFileSync(at(book), "utf8"));
    const hint = `ningyo model:pass ${name} final`;

    test("the checks of every step passed", () => {
      expect(existsSync(at(book)), hint).toBe(true);
      expect(Object.keys(record())).toEqual(STEPS);
      expect(unmeasured(record()), "could not be measured").toEqual([]);
    });

    test("every step was checked with the same references", () => {
      const { reference, ...rest } = record();
      for (const [step, entry] of Object.entries(rest))
        expect(entry.source_hash, step).toBe(reference.reference_hash);
    });

    test("the VRM to deliver is the one that passed the final checks", () => {
      const kept = mark(modelOf(name));
      expect(kept, `${name}.vrm is missing`).toBeDefined();
      expect(record().final?.vrm_hash, hint).toBe(kept);
    });

    test("the tools version used for the final check is recorded", () => {
      expect(
        String(record().final?.tools_version),
        `ningyo model:recheck ${name}`,
      ).toMatch(/^\d+\.\d+\.\d+$/);
    });

    test("the verdict of the visual review from many directions is not revise", () => {
      expect(
        ["approve", "waive"],
        `ningyo model:judge ${name} <verdict> <note>`,
      ).toContain(record().final?.visual_review?.verdict);
    });
  });
}

/**
 * Check that the kept motions are the same as what the current code writes, except for rounding error (the tolerance in motion/same.ts).
 * used: the motions that some model should be using. The poke-through checks play only the motions in the set of each model, so nothing checks a motion that is in no set.
 * Shared motions may be unused, so by default only the custom motions are looked at.
 */
export function checkMotions(
  used = CLIPS.filter((clip) => !SHARED.includes(clip)),
) {
  test("every motion that should be used is in the set of some model, or is the source of a motion that is", {
    timeout,
  }, () => {
    const sets = globSync("characters/*/motions.json", { cwd: PROJECT });
    const ids = sets.flatMap((path) =>
      motionsOf(read(path)).map(([, { id }]) => id),
    );
    const sources = CLIPS.flatMap(({ from }) => from ?? []);
    expect([...ids, ...sources]).toEqual(
      expect.arrayContaining(used.map(idOf)),
    );
  });

  describe.each(CLIPS)("$name", { timeout }, (clip) => {
    const file = at(`motions/${idOf(clip)}.vrma`);
    const model = modelOf(clip.model);
    test.skipIf(!existsSync(model) || !existsSync(file))(
      "the kept motion is the same as what the current code writes",
      () => {
        const kept = readFileSync(file);
        expect(
          md5(kept),
          "the local motion differs from the one chosen to keep",
        ).toBe(mark(file));
        expect(
          differences(kept, writeVrma(clip.name, bake(restOf(model), clip))),
          "if you changed the motion, write it again with ningyo motions:build and keep it. If you did not, the way it is made or the model differs",
        ).toEqual([]);
      },
    );
  });

  test("every motion in the sets of the models to deliver is kept", {
    timeout,
  }, () => {
    const lost = delivered
      .filter((name) => existsSync(at(setOf(name))))
      .flatMap((name) => motionsOf(read(setOf(name))))
      .map(([, { id }]) => id)
      .filter((id) => !mark(at(`motions/${id}.vrma`)));
    expect(lost).toEqual([]);
  });
}
