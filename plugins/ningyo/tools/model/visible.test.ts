import { expect, test } from "vitest";
import { dressed, type Patch, raised, wearing } from "./fixture.ts";
import {
  described,
  judged,
  type Kept,
  look,
  mistaken,
  type Watched,
} from "./visible.ts";

const body = wearing([]);
const bone = (name: string) => body.nodes.findIndex((n) => n.name === name);
const HIPS = bone("hips");

/** A flat square between two corners (m), divided into triangles of about 5 mm. The two corners must have the same value on one axis. */
function sheet(from: number[], to: number[]) {
  const [u, v] = [0, 1, 2].filter((k) => from[k] !== to[k]);
  const [m, n] = [u, v].map((k) =>
    Math.ceil(Math.abs(to[k] - from[k]) / 0.005),
  );
  const point = (i: number, j: number) => {
    const p = [...from];
    p[u] += ((to[u] - from[u]) * i) / m;
    p[v] += ((to[v] - from[v]) * j) / n;
    return p;
  };
  const out: number[] = [];
  for (let i = 0; i < m; i++)
    for (let j = 0; j < n; j++) {
      const [a, b] = [point(i, j), point(i + 1, j)];
      const [c, d] = [point(i + 1, j + 1), point(i, j + 1)];
      out.push(...a, ...b, ...c, ...a, ...c, ...d);
    }
  return out;
}

const patch = (
  material: string,
  corners: number[],
  more: Partial<Patch> = {},
): Patch => ({ material, bone: HIPS, doubleSided: true, corners, ...more });

/** A sheet of cloth on the hips that faces the front, and a sheet of this material that goes through it along a line of this length (m). */
const through = (material: string, length: number) => [
  patch("Cloth", sheet([-0.1, 0, 0], [0.1, 0.15, 0])),
  patch(material, sheet([0.0013, 0.02, -0.02], [0.0013, 0.02 + length, 0.02])),
];
/** Walls of this material around both sheets, without a top and a bottom. */
const around = (more: Partial<Patch> = {}) => {
  const [side, low, high] = [0.15, -0.1, 0.25];
  return [-side, side].flatMap((k) => [
    patch("Cover", sheet([-side, low, k], [side, high, k]), more),
    patch("Cover", sheet([k, low, -side], [k, high, side]), more),
  ]);
};
/** A sheet of cloth beside the left leg, and a sheet on the leg that goes through it along a line of 100 mm while the leg is up. */
const BESIDE = [
  patch("Cloth", sheet([0.15, -0.35, 0], [0.45, 0.1, 0])),
  patch("Ribbon", sheet([0.0013, -0.35, -0.02], [0.0013, -0.25, 0.02]), {
    bone: bone("leftUpperLeg"),
  }),
];

const STILL = raised("left", 0);
const watched = (pair: string, more: Partial<Watched> = {}): Watched => ({
  pairs: [pair],
  skin: [],
  close: [],
  ...more,
});
/** What is over the limits. */
async function over(
  patches: Patch[],
  what: Watched,
  vrma: string | Uint8Array = STILL,
  kept: Kept[] = [],
) {
  const { sights, looked } = await look(dressed(body, patches), vrma, what);
  expect(looked).toBeGreaterThan(0);
  return judged(sights, kept)
    .filter((w) => w.over)
    .map(described);
}

const SKIN = watched("Skin/Cloth", { skin: ["Skin"] });

test("skin that stays visible through the clothes fails, with the pair, the time, the direction and the place", async () => {
  const [line, ...more] = await over(through("Skin", 0.06), SKIN);
  expect(more).toEqual([]);
  const found = line.match(
    /^Skin\/Cloth \(strict\): ([\d.]+) mm at ([\d.]+) s, seen from (-?\d+)°, at \((.+?)\); longer than 10 mm for ([\d.]+) s from 0\.30 s/,
  );
  expect(found, line).not.toBeNull();
  const [, mm, time, view, at, seconds] = found as RegExpMatchArray;
  expect(Math.abs(+mm - 60)).toBeLessThan(1);
  expect(+time).toBeGreaterThanOrEqual(0.3);
  expect(Math.abs(+view) % 45).toBe(0);
  expect(+seconds).toBe(0.7);
  const hips = body.nodes[HIPS].translation as number[];
  const middle = [hips[0] + 0.0013, hips[1] + 0.05, hips[2]];
  for (const [k, v] of at.split(", ").map(Number).entries())
    expect(Math.abs(v - middle[k])).toBeLessThan(0.002);
});

test("the same length between cloth passes when it is there for a moment, and fails when the pose stops there", async () => {
  const pair = watched("Ribbon/Cloth");
  const [moment, hold] = [
    [1, 1.1],
    [1, 2],
  ].map((held) =>
    raised("left", 60, { length: 3, held: held as [number, number] }),
  );
  expect(await over(BESIDE, pair, moment)).toEqual([]);
  const [line, ...more] = await over(BESIDE, pair, hold);
  expect(more).toEqual([]);
  expect(line).toMatch(/^Ribbon\/Cloth \(cloth\): (99|100)\.\d mm/);
  // The moment is not under the limits because nothing was seen
  const { sights } = await look(dressed(body, BESIDE), moment, pair);
  expect(Math.max(...sights.map((s) => s.mm))).toBeGreaterThan(95);
});

test("a length over the largest one fails even for a moment", async () => {
  const wide = [
    patch("Cloth", sheet([0.15, -0.5, 0], [0.6, 0.1, 0])),
    {
      ...BESIDE[1],
      corners: sheet([0.0013, -0.45, -0.02], [0.0013, -0.25, 0.02]),
    },
  ];
  const moment = raised("left", 60, { length: 3, held: [1, 1.1] });
  const [line] = await over(wide, watched("Ribbon/Cloth"), moment);
  expect(line).toMatch(/^Ribbon\/Cloth \(cloth\): (199|200)\.\d mm/);
});

test("a crossing that other surfaces hide passes, and fails without them", async () => {
  const skin = through("Skin", 0.06);
  expect(await over([...skin, ...around()], SKIN)).toEqual([]);
  expect(await over(skin, SKIN)).toHaveLength(1);
});

test("a see-through surface, or the back of a surface without a back side, hides nothing", async () => {
  const skin = through("Skin", 0.06);
  const clear = around({ alphaMode: "BLEND" });
  expect(await over([...skin, ...clear], SKIN)).toHaveLength(1);
  // Every wall faces the front or the character's left, so the others can be looked through
  const thin = around({ doubleSided: false });
  expect(await over([...skin, ...thin], SKIN)).toHaveLength(1);
});

test("between cloth, a length that passes elsewhere fails near the face and the hands", async () => {
  const cloth = through("Ribbon", 0.02);
  const hand = (away: number) =>
    patch("Hand", sheet([away, 0, -0.02], [away, 0.06, 0.02]));
  const close = watched("Ribbon/Cloth", { close: ["Hand"] });
  expect(await over([...cloth, hand(0.04)], close)).toEqual([]);
  const [line] = await over([...cloth, hand(0.025)], close);
  expect(line).toContain("Ribbon/Cloth (strict): 20.0 mm");
});

test("the sides of a pair can join several materials, and choose by the side and the bone", async () => {
  const both = [...through("Skin", 0.06), ...BESIDE.slice(1)];
  const pair = "Ribbon:left@UpperLeg+Skin/Cloth";
  const [line] = await over(both, watched(pair, { skin: ["Skin@hips"] }));
  expect(line).toContain(`${pair} (strict): 60.0 mm`);
});

test.each<[string, Watched]>([
  ["pairs", watched("Skin/Nothing")],
  ["skin", watched("Skin/Cloth", { skin: ["Nothing"] })],
  ["close", watched("Skin/Cloth", { close: ["Nothing"] })],
])("the name of a part that does not exist fails in %s", async (_, what) => {
  await expect(over(through("Skin", 0.06), what)).rejects.toThrow(
    "there is no surface for Nothing",
  );
});

test.each(["Skin", "Skin/", "Skin/Cloth/Skin"])(
  "%s is not a pair",
  async (pair) => {
    await expect(over(through("Skin", 0.06), watched(pair))).rejects.toThrow(
      `"${pair}" is not a pair of parts`,
    );
  },
);

const KEPT: Kept = {
  motion: "nod",
  pair: "Skin/Cloth",
  mm: 61,
  seconds: 0.7,
  why: "the strap is drawn like this",
};

test("an exception lets its pair stay up to its own values", async () => {
  const skin = through("Skin", 0.06);
  const left = (kept: Partial<Kept>) =>
    over(skin, SKIN, STILL, [{ ...KEPT, ...kept }]);
  expect(await left({})).toEqual([]);
  expect(await left({ mm: 59 })).toHaveLength(1);
  expect(await left({ seconds: 0.6 })).toHaveLength(1);
  expect(await left({ pair: "Hair/Cloth" })).toHaveLength(1);
});

test("an exception without a reason, or for a motion or a pair that is not measured, is a mistake", () => {
  const wrong = (kept: Partial<Kept>) =>
    mistaken([{ ...KEPT, ...kept }], ["Skin/Cloth"], ["nod"]);
  expect(wrong({})).toEqual([]);
  for (const why of ["", "  ", undefined as unknown as string])
    expect(wrong({ why })).toEqual([
      "kept nod Skin/Cloth: it has no reason (why)",
    ]);
  expect(wrong({ motion: "squat" })).toHaveLength(1);
  expect(wrong({ pair: "Hair/Cloth" })).toHaveLength(1);
  expect(wrong({ mm: Infinity })).toHaveLength(1);
});
