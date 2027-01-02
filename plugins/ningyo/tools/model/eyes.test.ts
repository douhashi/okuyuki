import { expect, test } from "vitest";
import { openness } from "./eyes.ts";
import type { Gltf } from "./glb.ts";

const SIDES = { left: 1, right: -1 } as const;
type Side = keyof typeof SIDES;
const BOTH: Side[] = ["left", "right"];
/** The sides that each expression closes, in the order of the morph targets. */
const BLINKS: Record<string, Side[]> = {
  blink: BOTH,
  blinkLeft: ["left"],
  blinkRight: ["right"],
};

/** The radii of the eyeball and of the rings of the iris (m). */
const BALL = 0.012;
const RINGS = [0.002, 0.004, 0.006];
const AROUND = 16;

/** An iris: a disc of triangles that face the front, with every vertex on the eyeball. */
function iris(side: Side, height: number) {
  const points = [0, 0, BALL];
  const index: number[] = [];
  RINGS.forEach((r, ring) => {
    for (let k = 0; k < AROUND; k++) {
      const turn = (2 * Math.PI * k) / AROUND;
      points.push(
        r * Math.cos(turn),
        r * Math.sin(turn),
        Math.sqrt(BALL ** 2 - r ** 2),
      );
      const at = (ring: number, k: number) =>
        ring < 0 ? 0 : 1 + ring * AROUND + (k % AROUND);
      index.push(at(ring - 1, k), at(ring, k), at(ring, k + 1));
      if (ring)
        index.push(at(ring - 1, k), at(ring, k + 1), at(ring - 1, k + 1));
    }
  });
  const center = [0.03 * SIDES[side], height, 0];
  return { points: points.map((v, i) => v + center[i % 3]), index };
}

/** A face with an iris for each side, and a lid in front of each eye. The lower edge of the lid is this far above the center of the eye (m). The blinks move the lid down over the whole iris. */
function face({ height = 1.4, edge = 0.01, irises = BOTH } = {}) {
  const arrays: (Float32Array<ArrayBuffer> | Uint16Array<ArrayBuffer>)[] = [];
  const floats = (values: number[]) =>
    arrays.push(Float32Array.from(values)) - 1;
  const indices = (values: number[]) =>
    arrays.push(Uint16Array.from(values)) - 1;
  const eyes = irises.map((side) => iris(side, height));
  const lids = BOTH.flatMap((side) =>
    [
      [-0.01, 0],
      [0.01, 0],
      [0.01, 0.03],
      [-0.01, 0.03],
    ].flatMap(([x, y]) => [0.03 * SIDES[side] + x, height + edge + y, 0.02]),
  );
  const primitives = [
    ...eyes.map(({ points, index }) => ({
      attributes: { POSITION: floats(points) },
      indices: indices(index),
      material: 0,
    })),
    {
      attributes: { POSITION: floats(lids) },
      indices: indices([0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]),
      material: 1,
      targets: Object.values(BLINKS).map((closed) => ({
        POSITION: floats(
          BOTH.flatMap((side) =>
            Array(4)
              .fill([0, closed.includes(side) ? -0.01 - edge : 0, 0])
              .flat(),
          ),
        ),
      })),
    },
  ];
  const preset = Object.fromEntries(
    Object.keys(BLINKS).map((name, index) => [
      name,
      { morphTargetBinds: [{ node: 0, index, weight: 1 }] },
    ]),
  );
  const json = {
    nodes: [{ name: "Face", mesh: 0 }],
    meshes: [{ name: "Face", primitives }],
    materials: [{ name: "Eye" }, { name: "Face" }],
    extensions: { VRMC_vrm: { expressions: { preset } } },
  } as unknown as Gltf;
  return { json, accessor: (index: number) => arrays[index] };
}

test.each([0, 0.7, 1.2, 1.31, 1.4, 1.55])(
  "eyes that no lid covers are fully open at the height %d, although the vertices of the iris are exactly on its own surface",
  (height) => {
    expect(openness(face({ height }))).toEqual({ left: 1, right: 1 });
  },
);

/** A lid whose lower edge is between the vertices of the iris. */
const HALF = { height: 1.4, edge: 0.0025 };
/** The ratio of the iris vertices below the edge of that lid. */
function below() {
  const { points } = iris("left", HALF.height);
  const heights = points.filter((_, i) => i % 3 === 1);
  const seen = heights.filter((y) => y < HALF.height + HALF.edge);
  return seen.length / heights.length;
}

test("a lid over a part of the iris hides only the vertices behind it", () => {
  expect(below()).toBeGreaterThan(0);
  expect(below()).toBeLessThan(1);
  expect(openness(face(HALF))).toEqual({ left: below(), right: below() });
});

test.each(Object.entries(BLINKS))(
  "%s closes only these eyes, and the others stay as in the neutral face: %s",
  (name, closed) => {
    expect(openness(face(HALF), name)).toEqual({
      left: closed.includes("left") ? 0 : below(),
      right: closed.includes("right") ? 0 : below(),
    });
  },
);

test.each([
  ["left", "right"],
  ["right", "left"],
] as [Side, Side][])(
  "without an iris on the %s side, it stops and says so",
  (missing, other) => {
    expect(() => openness(face({ irises: [other] }))).toThrow(
      `the ${missing} eye has no iris`,
    );
  },
);
