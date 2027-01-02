// Measures how much of a poke-through can be seen from outside. Where one surface comes through another, the line where they cross is on both of them, and that line can be seen. A line that another surface hides does not count, however many triangles cross there.
// Usage: ningyo run tools/model/visible.ts <model name> <motion.vrma,...> <skin material>,... <face or hand material>,... <material>/<material> ...
// It prints, for each pair and every 0.1 seconds, the length (mm) that can be seen in the direction where it is longest, that direction (degrees from the front, as in orbit= of tools/shoot.ts) and the middle of the line (m).
// A side of a pair is written in the same way as in strain.ts (material:side@bone). Join several materials with +.
// It finds only surfaces that cross. Skin that shows through a gap, such as an open seam, crosses nothing, so look for it in the images.
import { basename } from "node:path";
import { Triangle, Vector3 } from "three";
import { modelOf } from "../motion/rest.ts";
import {
  along,
  type Crossing,
  crossings,
  type Faces,
  facesOf,
  normal,
  type Point,
  sub,
} from "./crossings.ts";
import { duration } from "./rehearse.ts";
import { pick, type Surface, strained, triangles } from "./strain.ts";

/** What to look at. */
export interface Watched {
  /** The pairs of parts to look at, as "material/material". */
  pairs: string[];
  /** The surfaces of the skin and the body. */
  skin: string[];
  /** The surfaces of the face and the hands, where people look first. */
  close: string[];
}

/** strict: skin, or near the face and the hands. cloth: cloth and hair, away from them. */
export type Kind = "strict" | "cloth";
export interface Limit {
  /** A visible length (mm) that may stay as long as it likes. */
  mm: number;
  /** How long it may stay longer than that (seconds). */
  seconds: number;
  /** The length that it may never go over (mm). */
  most: number;
}
/** The limits for every character. docs/pipeline.md#visible-poke-through has the reasons, and how to decide them again. */
export const LIMITS: Record<Kind, Limit> = {
  strict: { mm: 10, seconds: 0.2, most: 30 },
  cloth: { mm: 40, seconds: 0.5, most: 150 },
};

/** A poke-through that stays on purpose. In that motion, its values are the limits for that pair: the longest length, and how long it may stay longer than mm of LIMITS. */
export interface Kept {
  motion: string;
  pair: string;
  mm: number;
  seconds: number;
  why: string;
}

/** What can be seen of one pair at one time in one direction. */
export interface Sight {
  pair: string;
  kind: Kind;
  time: number;
  view: number;
  mm: number;
  at: Point;
}

/** The interval for looking (seconds), and the first time. Before it, the swinging parts are still falling from the shape of the T-pose. That happens only when the model is loaded. */
const STEP = 0.1;
const FIRST = 0.3;
/** The directions to look from (degrees from the front, to the character's own left). */
const VIEWS = [0, 45, -45, 90, -90, 135, -135, 180];
/** A line this close to the face or a hand is under the strict limit (m). */
const NEAR = 0.03;
/** The size of a pixel (m), and the number of pixels along a tile. Only the tiles that a line is in are drawn. */
const PIXEL = 0.001;
const TILE = 16;
/** A point this far behind the frontmost surface still counts as visible (m), because a surface can slant within a pixel. */
const SLACK = 0.0015;
/** Lines longer than this are divided (m), so that each piece is either near the face and the hands or not. */
const PIECE = 0.01;

/** The frontmost surface in the tiles that are in marked. low and bottom are the corner of the first tile, in pixels, and wide the number of tiles in a row. marked has a number from 0 for each tile to draw, and -1 for the others. */
function depths(
  surfaces: Surface[],
  [sin, cos]: number[],
  [low, bottom]: number[],
  wide: number,
  marked: Int32Array,
  count: number,
) {
  const out = new Float32Array(count * TILE * TILE).fill(-Infinity);
  const [right, top] = [wide, marked.length / wide].map((n) => n * TILE - 1);
  // This runs for every triangle in every direction, so it makes no arrays inside the loops
  const flat = new Float64Array(
    Math.max(0, ...surfaces.map((s) => s.moved.length)),
  );
  for (const { moved, index, double } of surfaces) {
    // Right, up, toward the viewer
    for (let i = 0; i < moved.length; i += 3) {
      flat[i] = (moved[i] * cos - moved[i + 2] * sin) / PIXEL - low - 0.5;
      flat[i + 1] = moved[i + 1] / PIXEL - bottom - 0.5;
      flat[i + 2] = moved[i] * sin + moved[i + 2] * cos;
    }
    for (let t = 0; t < index.length; t += 3) {
      const i = index[t] * 3;
      const j = index[t + 1] * 3;
      const k = index[t + 2] * 3;
      const v = flat[i + 1];
      const y1 = flat[j + 1];
      const y2 = flat[k + 1];
      const from = Math.max(0, Math.ceil(Math.min(v, y1, y2)));
      const to = Math.min(top, Math.floor(Math.max(v, y1, y2)));
      if (from > to) continue;
      const u = flat[i];
      const x1 = flat[j];
      const x2 = flat[k];
      const left = Math.max(0, Math.ceil(Math.min(u, x1, x2)));
      const last = Math.min(right, Math.floor(Math.max(u, x1, x2)));
      if (left > last) continue;
      const area = (x1 - u) * (y2 - v) - (x2 - u) * (y1 - v);
      if (Math.abs(area) < 1e-9 || (area < 0 && !double)) continue;
      const d = flat[i + 2];
      const d1 = flat[j + 2] - d;
      const d2 = flat[k + 2] - d;
      for (let q = Math.floor(from / TILE); q * TILE <= to; q++)
        for (let p = Math.floor(left / TILE); p * TILE <= last; p++) {
          const tile = marked[q * wide + p];
          if (tile < 0) continue;
          const endX = Math.min(last, p * TILE + TILE - 1);
          const endY = Math.min(to, q * TILE + TILE - 1);
          for (let y = Math.max(from, q * TILE); y <= endY; y++)
            for (let x = Math.max(left, p * TILE); x <= endX; x++) {
              const a = ((x - u) * (y2 - v) - (x2 - u) * (y - v)) / area;
              const b = ((x1 - u) * (y - v) - (x - u) * (y1 - v)) / area;
              if (a < 0 || b < 0 || a + b > 1) continue;
              const at = (tile * TILE + (y % TILE)) * TILE + (x % TILE);
              const depth = d + a * d1 + b * d2;
              if (depth > out[at]) out[at] = depth;
            }
        }
    }
  }
  return out;
}

/** Returns a function that answers whether a point is within NEAR of the faces. */
function nearTo(at: Float32Array) {
  const cell = (v: number) => Math.floor(v / NEAR) + 512;
  const key = (x: number, y: number, z: number) => (x * 1024 + y) * 1024 + z;
  const grid = new Map<number, Triangle[]>();
  for (let i = 0; i < at.length; i += 9) {
    const [a, b, c] = [0, 3, 6].map((k) => new Vector3().fromArray(at, i + k));
    const face = new Triangle(a, b, c);
    const low = a.clone().min(b).min(c).toArray().map(cell);
    const high = a.clone().max(b).max(c).toArray().map(cell);
    for (let x = low[0]; x <= high[0]; x++)
      for (let y = low[1]; y <= high[1]; y++)
        for (let z = low[2]; z <= high[2]; z++) {
          const some = grid.get(key(x, y, z));
          if (some) some.push(face);
          else grid.set(key(x, y, z), [face]);
        }
  }
  const [p, on] = [new Vector3(), new Vector3()];
  return (point: Point) => {
    p.fromArray(point);
    const [x, y, z] = point.map(cell);
    for (let u = x - 1; u <= x + 1; u++)
      for (let v = y - 1; v <= y + 1; v++)
        for (let w = z - 1; w <= z + 1; w++)
          for (const face of grid.get(key(u, v, w)) ?? [])
            if (face.closestPointToPoint(p, on).distanceTo(p) <= NEAR)
              return true;
    return false;
  };
}

/** The two sides of a pair, each as its materials. */
function sidesOf(pair: string) {
  const sides = pair.split("/");
  if (sides.length !== 2 || sides.some((side) => !side))
    throw new Error(`"${pair}" is not a pair of parts ("material/material")`);
  return sides;
}

/** A piece of the line where the two sides of a pair cross. */
interface Piece {
  pair: string;
  from: Point;
  to: Point;
  /** The directions that the triangles without a back side face. From behind one of them, the line cannot be seen. */
  facing: Point[];
  /** Worked out only for the pieces that can be seen. */
  kind?: Kind;
}

/** Divide a line into pieces of at most this length (m). */
function divided({ from, to }: Crossing, size: number): [Point, Point][] {
  const count = Math.max(1, Math.ceil(Math.hypot(...sub(to, from)) / size));
  return Array.from({ length: count }, (_, k) => [
    along(from, to, k / count),
    along(from, to, (k + 1) / count),
  ]);
}

/** The pieces that can be seen from one direction: the visible length of each (mm), and the middle of what is visible. */
function seen(solid: Surface[], pieces: Piece[], view: number) {
  const turn = (view * Math.PI) / 180;
  const [sin, cos] = [Math.sin(turn), Math.cos(turn)];
  /** Points on the lines: the piece, the pixel, the depth and the length it stands for. */
  const points: {
    piece: Piece;
    at: Point;
    u: number;
    v: number;
    depth: number;
    mm: number;
  }[] = [];
  let [left, right, low, high] = [Infinity, -Infinity, Infinity, -Infinity];
  for (const piece of pieces) {
    if (piece.facing.some((n) => n[0] * sin + n[2] * cos <= 0)) continue;
    const way = sub(piece.to, piece.from);
    const long = Math.hypot(way[0] * cos - way[2] * sin, way[1]);
    const count = Math.ceil(long / PIXEL);
    for (let k = 0; k < count; k++) {
      const at = along(piece.from, piece.to, (k + 0.5) / count);
      const u = Math.floor((at[0] * cos - at[2] * sin) / PIXEL);
      const v = Math.floor(at[1] / PIXEL);
      const depth = at[0] * sin + at[2] * cos;
      points.push({ piece, at, u, v, depth, mm: (long / count) * 1000 });
      left = Math.min(left, u);
      right = Math.max(right, u);
      low = Math.min(low, v);
      high = Math.max(high, v);
    }
  }
  if (!points.length) return [];
  const wide = Math.floor((right - left) / TILE) + 1;
  const tall = Math.floor((high - low) / TILE) + 1;
  const marked = new Int32Array(wide * tall).fill(-1);
  const tileOf = (u: number, v: number) =>
    Math.floor((v - low) / TILE) * wide + Math.floor((u - left) / TILE);
  let count = 0;
  for (const { u, v } of points)
    if (marked[tileOf(u, v)] < 0) marked[tileOf(u, v)] = count++;
  const front = depths(solid, [sin, cos], [left, low], wide, marked, count);
  return points.filter(({ u, v, depth }) => {
    const pixel = ((v - low) % TILE) * TILE + ((u - left) % TILE);
    const at = marked[tileOf(u, v)] * TILE * TILE + pixel;
    return front[at] <= depth + SLACK;
  });
}

/** Prepare to look at these surfaces. The function it returns measures them as they are at that moment: the number of crossing triangles of each pair, and what can be seen. */
function watch(surfaces: Surface[], { pairs, skin, close }: Watched) {
  const pickAll = (names: string[]) => names.flatMap((n) => pick(surfaces, n));
  const flesh = new Map<Surface, Set<number>>();
  for (const [s, starts] of pickAll(skin))
    flesh.set(s, new Set([...(flesh.get(s) ?? []), ...starts]));
  pickAll(close); // stops here if there is no such part
  /** What does not change while the surfaces move, for each triangle of a side. */
  const about = new Map(
    pairs.flatMap(sidesOf).map((side) => [
      side,
      pickAll(side.split("+")).flatMap(([s, starts]) =>
        Array.from(starts, (t) => ({
          double: s.double,
          skin: !!flesh.get(s)?.has(t),
        })),
      ),
    ]),
  );
  const solid = surfaces.filter((s) => !s.clear);
  const shape = (names: string[]) => {
    const parts = names.map((name) => triangles(surfaces, name));
    const out = new Float32Array(parts.reduce((n, p) => n + p.length, 0));
    let k = 0;
    for (const part of parts) {
      out.set(part, k);
      k += part.length;
    }
    return out;
  };

  return (time: number) => {
    const counts: Record<string, number> = {};
    const pieces: Piece[] = [];
    const sides = new Map(
      [...about].map(([side, each]) => [
        side,
        { each, faces: facesOf(shape(side.split("+"))) },
      ]),
    );
    for (const pair of pairs) {
      const [a, b] = sidesOf(pair).map((side) => sides.get(side) as Side);
      const found = crossings(a.faces, b.faces);
      counts[pair] = found.length;
      for (const line of found) {
        const both = [
          { ...a.each[line.a], normal: normal(a.faces.at, line.a) },
          { ...b.each[line.b], normal: normal(b.faces.at, line.b) },
        ];
        const facing = both.filter((f) => !f.double).map((f) => f.normal);
        const kind = both.some((f) => f.skin) ? "strict" : undefined;
        for (const [from, to] of divided(line, PIECE))
          pieces.push({ pair, from, to, facing, kind });
      }
    }
    let near: ReturnType<typeof nearTo> | undefined;
    const kindOf = (piece: Piece) => {
      if (piece.kind) return piece.kind;
      near ??= nearTo(shape(close));
      const middle = along(piece.from, piece.to, 0.5);
      piece.kind = near(middle) ? "strict" : "cloth";
      return piece.kind;
    };
    const sights = VIEWS.flatMap((view) => {
      const sums = new Map<string, Sight>();
      for (const { piece, at, mm } of seen(solid, pieces, view)) {
        const [pair, kind] = [piece.pair, kindOf(piece)];
        const sum: Sight = sums.get(`${kind} ${pair}`) ?? {
          ...{ pair, kind, time, view },
          mm: 0,
          at: [0, 0, 0],
        };
        sums.set(`${kind} ${pair}`, sum);
        sum.mm += mm;
        // The middle, weighted by the length
        sum.at = along(sum.at, at, mm / sum.mm);
      }
      return [...sums.values()];
    });
    return { counts, sights };
  };
}
interface Side {
  faces: Faces;
  each: { double: boolean; skin: boolean }[];
}

/** path: a VRM file, or its contents. Play a motion once and look at the pairs every 0.1 seconds. also is called at every ratio of the time in parts, in the same play. */
export async function look(
  path: string | Uint8Array,
  vrma: string | Uint8Array,
  watched: Watched,
  parts: number[] = [],
  also: (surfaces: Surface[], time: number) => void = () => {},
) {
  const length = duration(vrma);
  const times = Array.from(
    { length: Math.max(0, Math.floor((length - FIRST) / STEP + 1e-6)) },
    (_, i) => FIRST + i * STEP,
  );
  const frame = (time: number) => Math.round(time * 60);
  const [looks, others] = [times, parts.map((p) => length * p)].map(
    (some) => new Set(some.map(frame)),
  );
  const sights: Sight[] = [];
  /** The largest number of crossing triangles of each pair. */
  const counts: Record<string, number> = {};
  let now: ReturnType<typeof watch> | undefined;
  let [looked, measured] = [0, 0];
  const all = [...parts, ...times.map((time) => time / length)];
  await strained(path, vrma, all, (surfaces, time) => {
    now ??= watch(surfaces, watched);
    if (others.has(frame(time))) {
      measured += 1;
      also(surfaces, time);
    }
    if (!looks.has(frame(time))) return;
    looked += 1;
    const seen = now(time);
    sights.push(...seen.sights);
    for (const [pair, count] of Object.entries(seen.counts))
      counts[pair] = Math.max(count, counts[pair] ?? 0);
  });
  return { sights, counts, looked, measured };
}

/** The poke-through of one pair that is farthest over its limits, or closest to them. */
export interface Worst {
  pair: string;
  kind: Kind;
  limit: Limit;
  /** The time and direction where it is longest. */
  sight: Sight;
  /** The longest time it stays longer than mm of the limit, and when that starts (seconds). */
  seconds: number;
  from: number;
  over: boolean;
}

/** The longest time that the length in one direction stays over mm. sights are in the order of the time. */
function longest(sights: Sight[], mm: number) {
  let best = { count: 0, from: 0, sights: [] as Sight[] };
  let run: Sight[] = [];
  for (const sight of sights) {
    if (sight.mm <= mm) continue;
    const last = run.at(-1);
    run =
      last && sight.time - last.time < STEP * 1.5 ? [...run, sight] : [sight];
    if (run.length > best.count)
      best = { count: run.length, from: run[0].time, sights: run };
  }
  return { ...best, seconds: Math.round(best.count * STEP * 10) / 10 };
}

const highest = (sights: Sight[]) =>
  sights.reduce((a, b) => (b.mm > a.mm ? b : a));

/** Compare what was seen in one motion with the limits. kept are the exceptions of that motion. Returns one entry for each pair and kind that can be seen. */
export function judged(sights: Sight[], kept: Kept[] = []): Worst[] {
  const groups = Map.groupBy(sights, ({ pair, kind }) => `${kind} ${pair}`);
  return [...groups.values()].map((group) => {
    const [{ pair, kind }] = group;
    const but = kept.find((k) => k.pair === pair);
    const limit = {
      ...LIMITS[kind],
      ...(but && { most: but.mm, seconds: but.seconds }),
    };
    const views = [...Map.groupBy(group, (s) => s.view).values()].map(
      (some) => {
        const { seconds, from, sights: stay } = longest(some, limit.mm);
        const tooLong = seconds > limit.seconds;
        const top = highest(some);
        const sight = tooLong && top.mm <= limit.most ? highest(stay) : top;
        const over = tooLong || top.mm > limit.most;
        const size = Math.max(
          top.mm / (limit.most || 1),
          seconds / (limit.seconds || STEP),
        );
        return { pair, kind, limit, sight, seconds, from, over, size };
      },
    );
    const [{ size: _, ...worst }] = views.sort(
      (a, b) => +b.over - +a.over || b.size - a.size,
    );
    return worst;
  });
}

const place = ({ mm, time, view, at }: Sight) =>
  `${mm.toFixed(1)} mm at ${time.toFixed(2)} s, seen from ${view}°, at (${at.map((v) => v.toFixed(3)).join(", ")})`;
/** One line for a person to read: the pair, the length, the second, the direction and the place. */
export const described = ({ pair, kind, limit, sight, seconds, from }: Worst) =>
  `${pair} (${kind}): ${place(sight)}${seconds ? `; longer than ${limit.mm} mm for ${seconds} s from ${from.toFixed(2)} s` : ""} (limits: ${limit.most} mm, or ${limit.mm} mm for ${limit.seconds} s)`;

/** What is wrong with the exceptions. motions: the ids of the motions that are measured. */
export const mistaken = (kept: Kept[], pairs: string[], motions: string[]) =>
  kept.flatMap(({ motion, pair, mm, seconds, why }) => {
    const wrong = [
      ...(why?.trim() ? [] : ["it has no reason (why)"]),
      ...(motions.includes(motion)
        ? []
        : ["the motion is not in the motion set"]),
      ...(pairs.includes(pair) ? [] : ["the pair is not in pairs"]),
      ...([mm, seconds].every(Number.isFinite)
        ? []
        : ["mm and seconds must be numbers"]),
    ];
    return wrong.map((what) => `kept ${motion} ${pair}: ${what}`);
  });

if (import.meta.main) {
  const [model, files, skin, close, ...pairs] = process.argv.slice(2);
  if (!pairs.length)
    throw new Error(
      "Usage: ningyo run tools/model/visible.ts <model name> <motion.vrma,...> <skin material>,... <face or hand material>,... <material>/<material> ...",
    );
  for (const file of files.split(",")) {
    const { sights } = await look(modelOf(model), file, {
      pairs,
      skin: skin.split(","),
      close: close.split(","),
    });
    const same = (s: Sight) => `${s.time} ${s.pair} ${s.kind}`;
    for (const some of Map.groupBy(sights, same).values()) {
      const { pair, kind, ...sight } = highest(some);
      if (sight.mm >= 1)
        console.log(
          `${basename(file, ".vrma")} ${pair} (${kind}) ${place({ pair, kind, ...sight })}`,
        );
    }
  }
}
