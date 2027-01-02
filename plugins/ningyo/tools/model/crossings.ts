// Finds the lines where two sets of triangles cross. strain.ts counts them and starts the search for sinking from them, touch.ts asks whether there are any, and visible.ts measures how much of them can be seen.

/** A position (m). */
export type Point = [number, number, number];

/** Triangles (9 numbers each), and what is kept to find crossings fast. Use the same object for every pair it is in, so that the grid is made only once. */
export interface Faces {
  at: Float32Array;
  /** For each triangle, the low corner and the high corner of its box. */
  boxes: Float32Array;
  grid?: Map<number, number[]>;
}

/** The line where triangle number a of the first set and triangle number b of the second one cross. */
export interface Crossing {
  a: number;
  b: number;
  from: Point;
  to: Point;
}

export const sub = (a: Point, b: Point): Point => [
  a[0] - b[0],
  a[1] - b[1],
  a[2] - b[2],
];
export const dot = (a: Point, b: Point) =>
  a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
/** The point at the ratio k of the way from a to b. */
export const along = (a: Point, b: Point, k: number): Point => [
  a[0] + k * (b[0] - a[0]),
  a[1] + k * (b[1] - a[1]),
  a[2] + k * (b[2] - a[2]),
];
const corner = (t: Float32Array, i: number): Point => [
  t[i],
  t[i + 1],
  t[i + 2],
];
/** The direction that triangle number n faces. Its length is not 1. */
export function normal(t: Float32Array, n: number): Point {
  const a = corner(t, n * 9);
  const [p, q] = [3, 6].map((k) => sub(corner(t, n * 9 + k), a));
  return [
    p[1] * q[2] - p[2] * q[1],
    p[2] * q[0] - p[0] * q[2],
    p[0] * q[1] - p[1] * q[0],
  ];
}

export function facesOf(at: Float32Array): Faces {
  const boxes = new Float32Array((at.length / 9) * 6);
  for (let i = 0, o = 0; i < at.length; i += 9, o += 6)
    for (let k = 0; k < 3; k++) {
      const [p, q, r] = [at[i + k], at[i + 3 + k], at[i + 6 + k]];
      boxes[o + k] = Math.min(p, q, r);
      boxes[o + 3 + k] = Math.max(p, q, r);
    }
  return { at, boxes };
}

const CELL = 0.012;
/** Call each for every cell that the box at o touches. */
function cells(boxes: Float32Array, o: number, each: (key: number) => void) {
  const cell = (k: number) => Math.floor(boxes[o + k] / CELL) + 512;
  const [x, y, z] = [cell(3), cell(4), cell(5)];
  for (let p = cell(0); p <= x; p++)
    for (let q = cell(1); q <= y; q++)
      for (let r = cell(2); r <= z; r++) each((p * 1024 + q) * 1024 + r);
}
function gridOf(faces: Faces) {
  if (faces.grid) return faces.grid;
  const grid = new Map<number, number[]>();
  for (let n = 0; n < faces.at.length / 9; n++)
    cells(faces.boxes, n * 6, (key) => {
      const some = grid.get(key);
      if (some) some.push(n);
      else grid.set(key, [n]);
    });
  faces.grid = grid;
  return grid;
}

/** The line where triangle i of a crosses the plane of triangle j of b. Most pairs of near triangles end here, so it makes no arrays before it knows that they cross. */
function cut(
  a: Float32Array,
  i: number,
  b: Float32Array,
  j: number,
): [Point, Point] | undefined {
  const [x, y, z] = [b[j], b[j + 1], b[j + 2]];
  const [px, py, pz] = [b[j + 3] - x, b[j + 4] - y, b[j + 5] - z];
  const [qx, qy, qz] = [b[j + 6] - x, b[j + 7] - y, b[j + 8] - z];
  const nx = py * qz - pz * qy;
  const ny = pz * qx - px * qz;
  const nz = px * qy - py * qx;
  const f0 = (a[i] - x) * nx + (a[i + 1] - y) * ny + (a[i + 2] - z) * nz;
  const f1 = (a[i + 3] - x) * nx + (a[i + 4] - y) * ny + (a[i + 5] - z) * nz;
  const f2 = (a[i + 6] - x) * nx + (a[i + 7] - y) * ny + (a[i + 8] - z) * nz;
  if (f0 > 0 === f1 > 0 && f1 > 0 === f2 > 0) return;
  const [p, q, r] = [corner(a, i), corner(a, i + 3), corner(a, i + 6)];
  const out: Point[] = [];
  if (f0 > 0 !== f1 > 0) out.push(along(p, q, f0 / (f0 - f1)));
  if (f1 > 0 !== f2 > 0) out.push(along(q, r, f1 / (f1 - f2)));
  if (f2 > 0 !== f0 > 0) out.push(along(r, p, f2 / (f2 - f0)));
  return [out[0], out[1]];
}

/** The part of the line that is on both triangles. */
function shared(
  a: Float32Array,
  i: number,
  b: Float32Array,
  j: number,
): [Point, Point] | undefined {
  const p = cut(a, i, b, j);
  const q = p && cut(b, j, a, i);
  if (!q) return;
  const way = sub(p[1], p[0]);
  const size = dot(way, way);
  if (size < 1e-14) return;
  const [s, t] = q.map((x) => dot(sub(x, p[0]), way) / size);
  const [from, to] = [Math.max(0, Math.min(s, t)), Math.min(1, Math.max(s, t))];
  if (from >= to) return;
  return [along(p[0], p[1], from), along(p[0], p[1], to)];
}

/** Every crossing of a and b. One for each pair of triangles. */
export function crossings(a: Faces, b: Faces): Crossing[] {
  // Look up the triangles of one set in the grid of the other. Use a grid that is there, or make the one of the smaller set
  const small = a.at.length < b.at.length;
  const swap = a.grid && b.grid ? !small : a.grid ? true : !b.grid && small;
  const [few, many] = swap ? [b, a] : [a, b];
  const grid = gridOf(many);
  const all = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
  for (let e = 0; e < many.boxes.length; e += 6)
    for (let k = 0; k < 3; k++) {
      all[k] = Math.min(all[k], many.boxes[e + k]);
      all[k + 3] = Math.max(all[k + 3], many.boxes[e + k + 3]);
    }
  const apart = (o: number, to: ArrayLike<number>, e: number) =>
    few.boxes[o + 3] < to[e] ||
    few.boxes[o] > to[e + 3] ||
    few.boxes[o + 4] < to[e + 1] ||
    few.boxes[o + 1] > to[e + 4] ||
    few.boxes[o + 5] < to[e + 2] ||
    few.boxes[o + 2] > to[e + 5];
  const out: Crossing[] = [];
  const near = new Set<number>();
  for (let n = 0; n < few.at.length / 9; n++) {
    if (apart(n * 6, all, 0)) continue;
    near.clear();
    cells(few.boxes, n * 6, (key) => {
      for (const m of grid.get(key) ?? []) near.add(m);
    });
    for (const m of near) {
      if (apart(n * 6, many.boxes, m * 6)) continue;
      const line = shared(few.at, n * 9, many.at, m * 9);
      if (!line) continue;
      const [from, to] = line;
      out.push({ a: swap ? m : n, b: swap ? n : m, from, to });
    }
  }
  return out;
}
