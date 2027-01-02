// Checks the record of which parts swing. It looks at whether every candidate is answered, whether every part has a reason, and whether the spring bones and collider groups of the VRM are the ones in the record. If something does not match, it exits with code 1.
// Usage: ningyo run tools/model/swing.ts <model name> (needs the VRM)
// The format of the record (characters/<model name>/swing-review.json) is in docs/sculpting.md#record-of-the-swinging-parts.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { modelOf } from "../motion/rest.ts";
import { PROJECT } from "../places.ts";
import { type Gltf, readGlb, unnumbered } from "./glb.ts";

const FORMAT = "docs/sculpting.md#record-of-the-swinging-parts of the tools";
/** The kinds of parts that often swing. The record must answer every one of them. */
const CANDIDATES = [
  "hair",
  "ears",
  "pendant",
  "tail",
  "ribbon",
  "necklace",
  "cape",
  "wings",
];

/** A spring of the VRM and the names of the collider groups it touches. */
interface Spring {
  name?: string;
  touches: string[];
}

const isText = (v: unknown): v is string =>
  typeof v === "string" && v.trim() !== "";
const isNames = (v: unknown): v is string[] =>
  Array.isArray(v) && v.every(isText);
const isObject = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const same = (a: string[], b: string[]) =>
  a.every((name) => b.includes(name)) && b.every((name) => a.includes(name));
const listed = (names: Iterable<string>) => [...names].join(", ") || "none";

function springsOf({ extensions }: Gltf): Spring[] {
  const { springs = [], colliderGroups = [] } =
    extensions.VRMC_springBone ?? {};
  return springs.map(
    (s: { name?: string; colliderGroups?: number[] }): Spring => ({
      name: s.name,
      touches: (s.colliderGroups ?? []).map(
        (k) => colliderGroups[k].name ?? `group ${k} without a name`,
      ),
    }),
  );
}

/** What is wrong in the writing of one part. */
function wrongPart(part: Record<string, unknown>) {
  const bad: string[] = [];
  if (!isText(part.kind) || ![...CANDIDATES, "other"].includes(part.kind))
    bad.push(`kind must be one of ${listed(CANDIDATES)}, or other`);
  if (!isText(part.from))
    bad.push("from must say where in the design sheets the part is");
  if (!isText(part.why)) bad.push("why must give the reason for the decision");
  if (typeof part.swing !== "boolean") bad.push("swing must be true or false");
  if (part.swing === true) {
    if (!isNames(part.springs) || !part.springs.length)
      bad.push(
        "springs must list the names of its springs, without the numbers at the end",
      );
    if (!isNames(part.colliders))
      bad.push(
        "colliders must list the names of the collider groups it touches ([] if it touches none)",
      );
  }
  if (part.swing === false && part.springs !== undefined)
    bad.push(
      "does not swing, but has springs. Remove them, or write swing: true",
    );
  return bad;
}

/** Which candidates are not answered, or answered twice. */
function wrongKinds(absent: unknown, parts: Record<string, unknown>[]) {
  if (!Array.isArray(absent))
    return [
      "absent must be a list of the candidates that are not in the design sheets",
    ];
  const made = new Set(parts.map(({ kind }) => kind));
  return [
    ...absent
      .filter((kind) => !CANDIDATES.includes(kind))
      .map(
        (kind) =>
          `absent: ${JSON.stringify(kind)} is not one of ${listed(CANDIDATES)}`,
      ),
    ...CANDIDATES.flatMap((kind) => {
      const gone = absent.includes(kind);
      if (gone && made.has(kind))
        return `${kind}: in absent, but a part has it as its kind. Keep only one of them`;
      if (!gone && !made.has(kind))
        return `${kind}: not answered. Look for it in the design sheets, then write it in parts with this kind, or in absent if it is not there`;
      return [];
    }),
  ];
}

/** Compare one swinging part with the springs of the VRM. */
function wrongSprings(
  { springs: names, colliders }: { springs: string[]; colliders: string[] },
  springs: Spring[],
) {
  const has = listed(new Set(springs.map(({ name = "" }) => unnumbered(name))));
  return names.flatMap((name) => {
    const own = springs.filter((s) => s.name && unnumbered(s.name) === name);
    if (!own.length)
      return `the VRM has no spring "${name}" (without the numbers, it has: ${has}). Make its bone chain in swing.py, or correct the record`;
    return own
      .filter(({ touches }) => !same(colliders, touches))
      .map(
        (s) =>
          `the spring "${s.name}" touches ${listed(s.touches)} in the VRM, but the record has ${listed(colliders)}`,
      );
  });
}

/** Compare the record with the springs of the VRM. Lists what to fix. */
function mismatches(record: unknown, springs: Spring[]) {
  if (!isObject(record)) return ["the record must be an object"];
  const { absent, parts } = record;
  if (!isObject(parts) || !Object.keys(parts).length)
    return [
      "parts is empty. Write every part that could swing, also the ones you keep still",
    ];
  const bad: string[] = [];
  const known = new Set<string>();
  for (const [name, part] of Object.entries(parts)) {
    const wrong = isObject(part)
      ? wrongPart(part)
      : ["must be an object with kind, from, swing and why"];
    if (isObject(part) && part.swing === true && isNames(part.springs)) {
      const { springs: names, colliders } = part;
      for (const spring of names) known.add(spring);
      if (isNames(colliders))
        wrong.push(...wrongSprings({ springs: names, colliders }, springs));
    }
    bad.push(...wrong.map((reason) => `${name}: ${reason}`));
  }
  bad.push(...wrongKinds(absent, Object.values(parts).filter(isObject)));
  for (const { name } of springs)
    if (!name) bad.push("a spring of the VRM has no name");
    else if (!known.has(unnumbered(name)))
      bad.push(
        `the spring "${name}" of the VRM is not in the record. Write "${unnumbered(name)}" in springs of its part`,
      );
  return bad;
}

function main(model: string) {
  const path = `characters/${model}/swing-review.json`;
  const bad = existsSync(resolve(PROJECT, path))
    ? mismatches(
        JSON.parse(readFileSync(resolve(PROJECT, path), "utf8")),
        springsOf(readGlb(modelOf(model)).json),
      )
    : [
        `${path} is missing. Look for the parts that could swing in the design sheets, and write for each whether it swings and why`,
      ];
  for (const reason of bad) console.log(`✗ ${reason}`);
  console.log(
    bad.length
      ? `✗ swing check of ${model}: failed. The format of ${path} is in ${FORMAT}`
      : `swing check of ${model}: passed`,
  );
  return bad.length ? 1 : 0;
}

const [model] = process.argv.slice(2);
if (!model)
  throw new Error("Usage: ningyo run tools/model/swing.ts <model name>");
process.exitCode = main(model);
