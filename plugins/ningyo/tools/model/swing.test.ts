import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, describe, expect, test } from "vitest";
import { ring, THIGHS, wearing } from "./fixture.ts";
import { type Gltf, writeGlb } from "./glb.ts";

const project = mkdtempSync(join(tmpdir(), "swing-"));
const own = join(project, "characters/someone");
mkdirSync(join(own, "dist"), { recursive: true });
afterAll(() => rmSync(project, { recursive: true }));

const skirt = {
  kind: "other",
  from: "turnaround.png, front",
  swing: true,
  why: "the cloth hangs free below the hips",
  springs: ["Hem"],
  colliders: [THIGHS],
};
const ears = {
  kind: "ears",
  from: "face.png",
  swing: false,
  why: "the drawing shows a hard headband",
};
const good = {
  absent: ["hair", "pendant", "tail", "ribbon", "necklace", "cape", "wings"],
  parts: { skirt, ears } as Record<string, unknown>,
};
const worn = () => wearing(ring("Hem", 3), { thighs: true });

/** Run the check on a VRM and a record. */
function check(record: unknown = good, json: Gltf = worn()) {
  const path = join(own, "swing-review.json");
  writeFileSync(join(own, "dist/someone.vrm"), writeGlb(json, []));
  if (record === null) rmSync(path, { force: true });
  else writeFileSync(path, JSON.stringify(record));
  const { status, stdout, stderr } = spawnSync(
    process.execPath,
    [join(import.meta.dirname, "swing.ts"), "someone"],
    { env: { ...process.env, NINGYO_PROJECT: project }, encoding: "utf8" },
  );
  return { status, out: stdout + stderr };
}
const fails = (why: string, ...args: Parameters<typeof check>) => {
  const { status, out } = check(...args);
  expect(status, out).toBe(1);
  expect(out).toContain(`✗ ${why}`);
  return out;
};
/** The record with one part changed. */
const part = (name: "skirt" | "ears", more: object) => ({
  ...good,
  parts: { ...good.parts, [name]: { ...{ skirt, ears }[name], ...more } },
});

test("passes when every candidate is answered and the record matches the VRM", () => {
  const { status, out } = check();
  expect(status, out).toBe(0);
  expect(out).not.toContain("✗");
});

test("a VRM without swinging parts passes when the record has none", () => {
  const still = { absent: good.absent, parts: { ears } };
  const json = worn();
  json.extensions.VRMC_springBone = undefined;
  const { status, out } = check(still, json);
  expect(status, out).toBe(0);
});

describe("the record", () => {
  test("is missing", () => {
    fails("characters/someone/swing-review.json is missing", null);
  });

  test.each<[string, unknown, string]>([
    ["is not an object", [], "the record must be an object"],
    ["has no parts", { ...good, parts: {} }, "parts is empty"],
    ["has no absent", { parts: good.parts }, "absent must be a list"],
    [
      "has a part that is not an object",
      { ...good, parts: { ...good.parts, bow: "swings" } },
      "bow: must be",
    ],
    ["has no reason", part("ears", { why: undefined }), "ears: why"],
    ["has an empty reason", part("ears", { why: " " }), "ears: why"],
    ["has no place", part("ears", { from: "" }), "ears: from"],
    ["does not decide", part("ears", { swing: "no" }), "ears: swing"],
    ["has no kind", part("ears", { kind: undefined }), "ears: kind"],
    ["has an unknown kind", part("ears", { kind: "ear" }), "ears: kind"],
    [
      "has springs on a part that does not swing",
      part("ears", { springs: ["Hem"] }),
      "ears: does not swing, but has springs",
    ],
    [
      "has no springs on a part that swings",
      part("skirt", { springs: [] }),
      "skirt: springs",
    ],
    [
      "has no colliders on a part that swings",
      part("skirt", { colliders: undefined }),
      "skirt: colliders",
    ],
    [
      "has the wrong type in colliders",
      part("skirt", { colliders: [1] }),
      "skirt: colliders",
    ],
  ])("%s", (_, record, why) => {
    fails(why, record);
  });

  test("lists everything that is wrong at once", () => {
    const out = fails("ears: why", part("ears", { why: "", from: "" }));
    expect(out).toContain("✗ ears: from");
  });
});

describe("the candidates", () => {
  test.each<[string, string[], string]>([
    [
      "one is neither in parts nor in absent",
      good.absent.filter((kind) => kind !== "tail"),
      "tail: not answered",
    ],
    ["one is in both", [...good.absent, "ears"], "ears: in absent, but"],
    ["an id is unknown", [...good.absent, "horns"], 'absent: "horns"'],
    ["other is not a candidate", [...good.absent, "other"], 'absent: "other"'],
  ])("%s", (_, absent, why) => {
    fails(why, { ...good, absent });
  });
});

describe("the VRM", () => {
  test("has no spring of a part that is recorded as swinging", () => {
    const record = part("ears", {
      swing: true,
      springs: ["Ear"],
      colliders: [],
    });
    const out = fails('ears: the VRM has no spring "Ear"', record);
    expect(out).toContain("Hem");
  });

  test("has a spring that is not in the record", () => {
    fails(
      'the spring "Tail" of the VRM is not in the record',
      good,
      wearing([...ring("Hem", 3), "Tail"], { thighs: true }),
    );
  });

  test("has a spring without a name", () => {
    fails(
      "a spring of the VRM has no name",
      good,
      wearing([...ring("Hem", 3), undefined], { thighs: true }),
    );
  });

  test.each<[string, string[], string]>([
    ["fewer", [], `skirt: the spring "Hem0" touches ${THIGHS}`],
    ["more", [THIGHS, "hips"], `skirt: the spring "Hem0" touches ${THIGHS}`],
  ])(
    "touches other colliders than the record, which has %s",
    (_, colliders, why) => {
      const out = fails(why, part("skirt", { colliders }));
      expect(out).toContain(`the record has ${colliders.join(", ") || "none"}`);
    },
  );

  test("has one spring of a ring that touches other colliders", () => {
    const json = worn();
    json.extensions.VRMC_springBone.springs[1].colliderGroups = [];
    const out = fails('skirt: the spring "Hem1" touches none', good, json);
    expect(out).not.toContain('"Hem0"');
  });
});
