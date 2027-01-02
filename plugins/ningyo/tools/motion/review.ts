// Checks all motions that a model uses. It looks at whether they match the table in the character profile, the decision record for each role, broken poses, gaps and sinking where a hand touches, the values that show the character's manner, the pose at the peak of custom motions, and the difference from the motions of other characters. If something is outside its limit, it exits with code 1.
// Usage: ningyo run tools/motion/review.ts <model name> (needs the VRM and the motions)
// The format of the decision record (characters/<model name>/motions-review.json) is in docs/motion.md#decision-record.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { PROJECT } from "../places.ts";
import { idOf, SHARED } from "./clips.ts";
import {
  type Baked,
  BORROWED,
  inspect,
  readMotion,
  unsound,
} from "./inspect.ts";
import { apartOf, MANNERS, type Manner, mannerOf } from "./manner.ts";
import { misshapen, type Peak, readPeak } from "./peak.ts";
import { modelOf, restOf } from "./rest.ts";
import type { Rest } from "./rig.ts";
import {
  type CharacterEntry,
  type Motion,
  type MotionSet,
  motionsOf,
  setOf,
} from "./set.ts";
import { type Contact, type Touched, touched } from "./touch.ts";

const read = (path: string) => readFileSync(resolve(PROJECT, path), "utf8");
export const fileOf = (id: string) => resolve(PROJECT, `motions/${id}.vrma`);

/** The lower and upper limits of a value. */
type Ranges = Partial<Record<keyof Manner, [number, number]>>;
/** characters/<model name>/motions-review.json. */
export interface Review {
  /** The ranges that every custom motion must be in. */
  manner: Ranges;
  /** The decision for each role. manner has the ranges that differ only for that role. touch has the places where a hand stops while touching. peak has the pose decided from the drawing, and every custom motion needs it. */
  roles: Record<
    string,
    {
      use: "shared" | "custom";
      why: string;
      manner?: Ranges;
      touch?: Contact[];
      peak?: Peak;
    }
  >;
}
/** The lower limit of the pose difference (degrees) between a custom motion and the motions of other characters for the same role. Among the images that looked like different people side by side, the closest pair was 25 degrees apart. */
export const APART = 20;

/** Read the expression and its strength for each role from the table in the Motions section of the character profile. */
export function facesOf(book: string) {
  const table = book.split(/^## Motions$/m)[1]?.split(/^## /m)[0] ?? "";
  return Object.fromEntries(
    [
      ...table.matchAll(
        /^\| `(\w+)`[^|]*\|[^|]*\| (?:`(\w+)` \((\d+)%\)|none) \|$/gm,
      ),
    ].map(([, role, expression = "", weight = "0"]) => [
      role,
      { expression, exprWeight: Number(weight) },
    ]),
  );
}

/** The character of a model. A model that differs only in appearance points to the profile that defines the character (read in the same way as OWNER in tools/sculpt/step.py). */
export const ownerOf = (model: string) =>
  read(`docs/business/${model}.md`).match(
    /^Character\b.* defined in \[`([a-z0-9-]+)\.md`\]\(\1\.md\)\./m,
  )?.[1] ?? model;

/** What is wrong in the written peak of a role. */
const wrongPeak = ({ peak, touch = [] }: Review["roles"][string]) =>
  misshapen(
    peak,
    touch.flatMap(({ hand }) => hand || []),
  );

/** Compare the set and the record with the table in the character profile. Lists what to fix. */
export function mismatches(
  faces: Record<string, Pick<Motion, "expression" | "exprWeight">>,
  set: MotionSet,
  review: Review,
) {
  const bad: string[] = [];
  const used = Object.fromEntries(motionsOf(set));
  if (!Object.keys(faces).length)
    bad.push(
      "cannot read the table in the Motions section of the character profile",
    );
  for (const [role, want] of Object.entries(faces)) {
    const got = used[role];
    if (!got)
      bad.push(
        `${role}: in the table of the character profile, but not in motions.json`,
      );
    else if (
      got.expression !== want.expression ||
      got.exprWeight !== want.exprWeight
    )
      bad.push(
        `${role}: the expression is ${got.expression || "none"} ${got.exprWeight}%. The table in the character profile has ${want.expression || "none"} ${want.exprWeight}%`,
      );
  }
  const shared = new Set(SHARED.map(idOf));
  for (const [role, { id }] of Object.entries(used)) {
    const note = review.roles[role];
    if (!note) {
      bad.push(
        `${role}: the record does not say whether the motion is shared or custom`,
      );
      continue;
    }
    if (!note.why?.trim())
      bad.push(`${role}: the decision has no reason (why)`);
    const use = shared.has(id) ? "shared" : "custom";
    if (note.use !== use)
      bad.push(
        `${role}: the record says "${note.use}", but ${id} is a ${use} motion`,
      );
    if (use === "shared") continue;
    if (!Object.keys(review.manner).length)
      bad.push(
        `${role}: this is a custom motion, but the ranges of the character (manner) are empty`,
      );
    bad.push(...wrongPeak(note).map((reason) => `${role}: ${reason}`));
  }
  for (const role of Object.keys(review.roles))
    if (!used[role])
      bad.push(`${role}: in the record, but not in motions.json`);
  for (const ranges of [
    review.manner,
    ...Object.values(review.roles).map(({ manner }) => manner ?? {}),
  ])
    for (const [key, range] of Object.entries(ranges))
      if (!(key in MANNERS) || !(range[0] <= range[1]))
        bad.push(
          `${key} in manner: the name is wrong, or the range is not written correctly`,
        );
  for (const [role, { touch }] of Object.entries(review.roles))
    for (const { hand, on, time, gap, sink, past } of touch ?? [])
      if (
        !hand ||
        !on ||
        !(time?.[0] < time?.[1]) ||
        !(gap >= 0) ||
        !(sink >= 0) ||
        (past && !(past.bone && Number.isFinite(past.least)))
      )
        bad.push(`${role}: touch is not written correctly (${hand}→${on})`);
  return bad;
}

/** List the values where a hand is apart from the place it touches, sinks into it, or does not reach. */
export function outOfTouch(
  { hand, on, gap, sink, past }: Contact,
  got: Touched,
) {
  const place = `${hand}→${on}`;
  const bad: string[] = [];
  const tell = (key: "gap" | "sink" | "past", what: string, limit: string) =>
    bad.push(
      `${place} at ${got.at[key].toFixed(2)} s: ${got[key].toFixed(1)}mm ${what} (${limit})`,
    );
  if (!(got.gap <= gap)) tell("gap", "apart", `make it ${gap}mm or less`);
  if (!(got.sink <= sink))
    tell("sink", "inside the surface", `make it ${sink}mm or less`);
  if (past && !(got.past >= past.least))
    tell(
      "past",
      `past the center of ${past.bone}`,
      `make it ${past.least}mm or more`,
    );
  return bad;
}

/** List the values of the manner that are outside their ranges. */
export const outOfManner = (got: Manner, ranges: Ranges) =>
  (Object.entries(ranges) as [keyof Manner, [number, number]][])
    .filter(([key, [low, high]]) => !(got[key] >= low && got[key] <= high))
    .map(
      ([key, [low, high]]) =>
        `${MANNERS[key]}: ${got[key].toFixed(2)} (make it ${low} to ${high})`,
    );

/** The ids of the motions that models of other characters use for the same role. */
function othersOf(model: string, role: string) {
  const entries: CharacterEntry[] = JSON.parse(
    read("characters/characters.json"),
  );
  const ids = entries
    .filter(({ id }) => id !== ownerOf(model))
    .flatMap(({ variants }) => variants)
    .flatMap(({ model }) => motionsOf(JSON.parse(read(setOf(model)))))
    .filter(([name]) => name === role)
    .map(([, { id }]) => id);
  return [...new Set(ids)];
}

/** Read the character profile, the set and the record of a model. */
export function papersOf(model: string) {
  const path = `characters/${model}/motions-review.json`;
  if (!existsSync(resolve(PROJECT, path)))
    throw new Error(
      `${path} is missing. For each role, decide whether to use the shared motion as it is or to make a custom one, and write the decision (docs/motion.md#decision-record of the tools)`,
    );
  return {
    faces: facesOf(read(`docs/business/${ownerOf(model)}.md`)),
    set: JSON.parse(read(setOf(model))) as MotionSet,
    review: JSON.parse(read(path)) as Review,
  };
}

/** Play the motion of one role on the bones of this model, and return the values and what to fix. */
export async function measure(
  model: string,
  rest: Rest,
  role: string,
  id: string,
  { manner, roles }: Review,
) {
  const motion: Baked = readMotion(fileOf(id));
  const got = mannerOf(rest, motion);
  const bad = unsound(inspect(rest, motion), BORROWED);
  const others = othersOf(model, role).map((other) => ({
    other,
    apart: apartOf(rest, motion, readMotion(fileOf(other))),
  }));
  let peaks: string[] = [];
  if (roles[role]?.use === "custom") {
    bad.push(...outOfManner(got, { ...manner, ...roles[role].manner }));
    for (const { other, apart } of others)
      if (apart < APART)
        bad.push(
          `the difference from ${other} of another character is ${apart.toFixed(1)} degrees (make it ${APART} degrees or more)`,
        );
    // What is wrong in the writing is reported by mismatches
    const { peak } = roles[role];
    if (peak && !wrongPeak(roles[role]).length) {
      const pose = readPeak(rest, motion, peak);
      peaks = pose.values;
      bad.push(...pose.bad);
    }
  }
  const contacts = [];
  for (const contact of roles[role]?.touch ?? []) {
    const reach = await touched(modelOf(model), rest, fileOf(id), contact);
    contacts.push({ contact, reach });
    bad.push(...outOfTouch(contact, reach));
  }
  const nearest = Math.min(...others.map(({ apart }) => apart));
  return { values: { ...got, nearest }, contacts, peaks, bad };
}

async function main(model: string) {
  const { faces, set, review } = papersOf(model);
  const bad = mismatches(faces, set, review);
  const used = motionsOf(set);
  const files = [modelOf(model), ...used.map(([, { id }]) => fileOf(id))];
  const lost = files.filter((path) => !existsSync(path));
  if (lost.length) bad.push(`missing files: ${lost.join(", ")}`);
  else {
    const rest = restOf(modelOf(model));
    const table: Record<string, Record<string, string | number>> = {};
    const lines: string[] = [];
    for (const [role, { id }] of used) {
      const {
        values,
        contacts,
        peaks,
        bad: wrong,
      } = await measure(model, rest, role, id, review);
      for (const { contact, reach } of contacts)
        lines.push(
          `${role}, contact ${contact.hand}→${contact.on} (${contact.time.join(" to ")} s): gap ${reach.gap.toFixed(1)}mm, sink ${reach.sink.toFixed(1)}mm${contact.past ? `, ${contact.past.bone}: ${reach.past.toFixed(1)}mm past the center` : ""}`,
        );
      for (const peak of peaks) lines.push(`${role}, peak: ${peak}`);
      table[role] = { id, use: review.roles[role]?.use ?? "" };
      for (const [key, value] of Object.entries(values))
        table[role][key] = Math.round(value * 100) / 100;
      bad.push(...wrong.map((reason) => `${role}: ${reason}`));
    }
    console.table(table);
    console.log(
      `${Object.entries(MANNERS)
        .map(([key, label]) => `${key}: ${label}`)
        .join(
          ", ",
        )}, nearest: difference from the closest motion of another character for the same role (degrees)`,
    );
    for (const line of lines) console.log(line);
  }
  for (const reason of bad) console.log(`✗ ${reason}`);
  console.log(
    `${bad.length ? "✗ " : ""}motion check of ${model}: ${bad.length ? "failed" : "passed. Look at the images and check that the motions look like that character"}`,
  );
  return bad.length ? 1 : 0;
}

if (import.meta.main) {
  const [model] = process.argv.slice(2);
  if (!model)
    throw new Error("Usage: ningyo run tools/motion/review.ts <model name>");
  process.exitCode = await main(model);
}
