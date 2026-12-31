import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";
import { diff } from "./diff-vrm.ts";
import { writeGlb } from "./glb.ts";

const SQUARE = [
  [0, 0, 0],
  [1, 0, 0],
  [1, 1, 0],
  [0, 1, 0],
];

/** One quad and one bone. */
function model({
  points = SQUARE,
  index = [0, 1, 2, 0, 2, 3],
  bone = "hips",
  at = [0, 1, 0],
} = {}) {
  const position = new Float32Array(points.flat());
  const order = new Uint32Array(index);
  const file = writeGlb(
    {
      nodes: [{ name: bone, translation: at }],
      meshes: [
        {
          name: "Body",
          primitives: [
            { attributes: { POSITION: 0 }, indices: 1, material: 0 },
          ],
        },
      ],
      materials: [{ name: "Skin" }],
      accessors: [
        {
          bufferView: 0,
          componentType: 5126,
          count: points.length,
          type: "VEC3",
        },
        {
          bufferView: 1,
          componentType: 5125,
          count: index.length,
          type: "SCALAR",
        },
      ],
      bufferViews: [
        { byteOffset: 0, byteLength: position.byteLength },
        { byteOffset: position.byteLength, byteLength: order.byteLength },
      ],
    },
    [position, order],
  );
  const path = join(mkdtempSync(join(tmpdir(), "diff-vrm-")), "model.glb");
  writeFileSync(path, file);
  return path;
}

test("a difference only in the order of vertices and triangles counts as the same shape", () => {
  // Reverse the vertices, and also change the order of the triangles and the first vertex of each triangle
  const shuffled = model({
    points: SQUARE.toReversed(),
    index: [1, 0, 3, 2, 1, 3],
  });
  const { broken, moved, shapes } = diff(model(), shuffled);
  expect(broken).toEqual([]);
  expect(moved).toEqual([]);
  expect(shapes).toEqual([
    { name: "Body/Skin", before: 2, after: 2, same: true },
  ]);
});

test("a triangle with a moved vertex and a flipped triangle count as different shapes", () => {
  const bent = SQUARE.with(3, [0, 1, 0.01]);
  expect(diff(model(), model({ points: bent })).shapes[0].same).toBe(false);
  const flipped = model({ index: [0, 2, 1, 0, 2, 3] });
  expect(diff(model(), flipped).shapes[0].same).toBe(false);
});

test("a changed bone name is a difference in the contract, and a changed position is a movement", () => {
  expect(diff(model(), model({ bone: "Hips" })).broken).toEqual([
    "node names and order",
  ]);
  const { broken, moved } = diff(model(), model({ at: [0, 1.01, 0] }));
  expect(broken).toEqual([]);
  expect(moved.map((m) => m.name)).toEqual(["hips"]);
  expect(moved[0].mm[1]).toBeCloseTo(10);
});
