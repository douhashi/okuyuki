import { expect, test } from "vitest";
import { measure, type Surface, sink, triangles } from "./strain.ts";

/** The triangles (9 numbers each) of a strip that follows the line of [x, z] points (m) and is wide in y. A strip that goes toward +x faces +z. */
function strip(line: number[][], wide = 0.04) {
  const step = 0.005;
  const points = line.slice(1).flatMap(([x, z], i) => {
    const [fromX, fromZ] = line[i];
    const count = Math.ceil(Math.hypot(x - fromX, z - fromZ) / step);
    return Array.from({ length: count }, (_, k) => [
      fromX + ((x - fromX) * k) / count,
      fromZ + ((z - fromZ) * k) / count,
    ]);
  });
  points.push(line[line.length - 1]);
  const out: number[] = [];
  for (let i = 0; i + 1 < points.length; i++)
    for (let k = 0; k < Math.round(wide / step); k++) {
      const [y, up] = [k, k + 1].map((n) => n * step - wide / 2);
      const [[x, z], [nextX, nextZ]] = [points[i], points[i + 1]];
      out.push(x, y, z, nextX, y, nextZ, nextX, up, nextZ);
      out.push(x, y, z, nextX, up, nextZ, x, up, z);
    }
  return out;
}

function surface(material: string, position: number[]): Surface {
  const index = Array.from({ length: position.length / 3 }, (_, i) => i);
  return {
    material,
    node: material,
    position,
    index,
    bone: index.map(() => "hips"),
    moved: Float32Array.from(position),
  };
}

/** The surfaces of the pieces of a part, and of a flat cover at z = 0 that faces +z. */
const covered = (...pieces: number[][]) => [
  surface("Part", pieces.flat()),
  surface(
    "Cover",
    strip(
      [
        [-0.2, 0],
        [0.2, 0],
      ],
      0.2,
    ),
  ),
];

/** A piece that goes through the cover around x = 0, down to this depth (m). */
const dip = (depth: number) =>
  strip([
    [-0.04, 0.002],
    [-0.02, -depth],
    [0.02, -depth],
    [0.04, 0.002],
  ]);
/** A piece 43 mm behind the cover that does not touch it. */
const FLOATING = strip([
  [0.12, -0.043],
  [0.16, -0.043],
]);
/** One triangle that goes 1 mm through one triangle of the cover, far from FLOATING. */
const CROSSING = [
  [-0.197, 0.001, 0.001],
  [-0.196, 0.001, 0.001],
  [-0.1965, 0.0012, -0.001],
].flat();

const RULE = "sink/Part/Cover";

test("a floating piece is not counted when another piece crosses the surface far away", () => {
  const surfaces = covered(FLOATING, CROSSING);
  expect(measure(surfaces, "Part/Cover").value).toBe(1);
  expect(measure(surfaces, RULE).value).toBeLessThanOrEqual(1.001);
});

test.each([5, 20, 40])("a piece sunk by %i mm has that depth", (depth) => {
  const { value } = measure(covered(dip(depth / 1000)), RULE);
  expect(Math.abs(value - depth)).toBeLessThan(1);
});

test("the depth and the place are those of the sunk piece, even when a floating piece is farther behind", () => {
  const { value, note } = measure(covered(FLOATING, dip(0.02)), RULE);
  expect(Math.abs(value - 20)).toBeLessThan(1);
  const [x, y, z] = (note.match(/-?\d+\.\d+/g) ?? []).map(Number);
  expect(Math.abs(x)).toBeLessThanOrEqual(0.02);
  expect(Math.abs(y)).toBeLessThanOrEqual(0.02);
  expect(z).toBeCloseTo(-0.02, 3);
});

test("a part of the same piece that is behind the surface only after passing its front is not counted", () => {
  const around = strip([
    [-0.06, 0.012],
    [-0.04, -0.01],
    [-0.02, -0.01],
    [0, 0.02],
    [0.24, 0.02],
    [0.24, -0.043],
    [0.12, -0.043],
  ]);
  const { value } = measure(covered(around), RULE);
  expect(Math.abs(value - 10)).toBeLessThan(1);
});

test("without a crossing the depth is 0", () => {
  expect(measure(covered(FLOATING), RULE).value).toBe(0);
});

test("without starting triangles, sink looks at every vertex", () => {
  const surfaces = covered(FLOATING, dip(0.02));
  const [part, cover] = ["Part", "Cover"].map((m) => triangles(surfaces, m));
  expect(sink(part, cover).depth).toBeCloseTo(43, 3);
});
