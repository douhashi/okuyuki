import { expect, test } from "vitest";
import anime from "../../reference/anime/anime.json" with { type: "json" };
import human from "../../reference/human/human.json" with { type: "json" };
import { boneGaps, lowered, reference, shoulderGaps } from "./body.ts";

const TOP = human.height + 0.02;

test("comparing the reference with itself gives no bone differences", () => {
  for (const gap of Object.values(boneGaps(reference, TOP)))
    expect(gap).toBeCloseTo(0, 6);
});

test("with a different height but the same body proportions, there is no difference", () => {
  const at = (bone: string) => reference(bone).multiplyScalar(1.1);
  for (const gap of Object.values(boneGaps(at, human.height * 1.1 + 0.02)))
    expect(gap).toBeCloseTo(0, 6);
});

test("placing the shoulder joints 5 cm further in shows in the side position and in the upper arm length", () => {
  const at = (bone: string) => {
    const p = reference(bone);
    if (bone.endsWith("UpperArm")) p.x -= Math.sign(p.x) * 0.05;
    return p;
  };
  const gaps = boneGaps(at, TOP);
  expect(gaps.shoulderX).toBeCloseTo(-0.05, 6);
  expect(Math.abs(gaps.upperArmLength)).toBeGreaterThan(0.01);
  expect(gaps.forearmLength).toBeCloseTo(0, 6);
});

test("a raised collarbone and arm are lowered by that much more", () => {
  const turns = lowered({ leftShoulder: 10, leftUpperArm: 5 });
  const degrees = (bone: string) => {
    const q = turns.get(bone);
    return q && (2 * Math.atan2(q.z, q.w) * 180) / Math.PI;
  };
  expect(degrees("leftShoulder")).toBeCloseTo(-10);
  expect(degrees("leftUpperArm")).toBeCloseTo(10 - 5 - human.arm.upper);
  expect(degrees("rightUpperArm")).toBeCloseTo(human.arm.upper);
});

test("a shape that follows the bare body outline has no offset, and cutting the top and widening the sides gives an offset of that size", () => {
  /** A surface whose edges are the line on top of the shoulder and the line on the outside of the arm. lift: how far to move up, wide: how far to move outward. */
  const shape = (lift: number, wide: number) => {
    const position: number[] = [];
    const index: number[] = [];
    const strip = (line: number[][], inner: (p: number[]) => number[]) => {
      for (let i = 0; i + 1 < line.length; i++) {
        const n = position.length / 3;
        position.push(...line[i], 0, ...line[i + 1], 0, ...inner(line[i]), 0);
        index.push(n, n + 1, n + 2);
      }
    };
    for (const s of [1, -1]) {
      const [x0, x1] = [human.top[0][0] - 0.01, 0.16];
      const top = [x0, ...human.top.map(([x]) => x), x1].map((x, i) => [
        s * x,
        human.top[Math.min(Math.max(i - 1, 0), human.top.length - 1)][1] + lift,
      ]);
      const ys = human.side.map(([y]) => y);
      const side = [ys[0] + 0.005, ...ys, ys[ys.length - 1] - 0.01].map(
        (y, i) => [
          s *
            (human.side[Math.min(Math.max(i - 1, 0), ys.length - 1)][1] + wide),
          y,
        ],
      );
      strip(top, ([x]) => [x, 1]);
      strip(side, ([, y]) => [0, y]);
    }
    return [{ position: new Float32Array(position), index }];
  };
  for (const side of shoulderGaps(shape(0, 0), TOP))
    for (const gap of side) expect(Math.abs(gap)).toBeLessThan(0.001);
  for (const side of shoulderGaps(shape(-0.03, 0.02), TOP)) {
    const n = human.top.length;
    for (const gap of side.slice(0, n)) expect(gap).toBeCloseTo(-0.03, 2);
    for (const gap of side.slice(n)) expect(gap).toBeCloseTo(0.02, 2);
  }
});

test("the anime reference is 6.5 heads tall including the hair, with narrower shoulders and shorter arms than the human body, and the same legs", () => {
  expect(TOP / (TOP - anime.chin)).toBeCloseTo(6.5, 2);
  expect(anime.height).toBe(human.height);
  const shoulder = anime.joints.leftUpperArm[0] / human.joints.leftUpperArm[0];
  expect(shoulder).toBeGreaterThan(0.85);
  expect(shoulder).toBeLessThan(0.9);
  const arm = ({ joints: j }: { joints: typeof human.joints }) => {
    const [a, b, c] = [j.leftUpperArm, j.leftLowerArm, j.leftHand];
    return (
      Math.hypot(...a.map((v, i) => v - b[i])) +
      Math.hypot(...b.map((v, i) => v - c[i]))
    );
  };
  expect(arm(anime) / arm(human)).toBeCloseTo(0.93, 1);
  for (const bone of ["leftUpperLeg", "leftLowerLeg", "leftFoot"] as const)
    expect(anime.joints[bone]).toEqual(human.joints[bone]);
});
