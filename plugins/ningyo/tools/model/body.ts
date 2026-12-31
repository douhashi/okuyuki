// Compares the bones and the shoulder lines of a model with a body reference (reference/). How the numbers were decided is written in the README.md of reference/human/ and reference/anime/.
import { Quaternion, Vector3 } from "three";
import anime from "../../reference/anime/anime.json" with { type: "json" };
import human from "../../reference/human/human.json" with { type: "json" };

/** The thickness of the hair on top of the head (m). It is subtracted from the highest vertex to get the body height. */
const HAIR = 0.02;
/** The skeleton measurements to compare. Only lengths that do not depend on direction or pose, and the positions of the shoulders, hips and neck are used. */
const PARTS = {
  shoulderX: (at) => (at("leftUpperArm").x - at("rightUpperArm").x) / 2,
  shoulderHeight: (at) => at("leftUpperArm").y,
  upperArmLength: (at) => at("leftUpperArm").distanceTo(at("leftLowerArm")),
  forearmLength: (at) => at("leftLowerArm").distanceTo(at("leftHand")),
  neckHeight: (at) => at("neck").y,
  hipX: (at) => (at("leftUpperLeg").x - at("rightUpperLeg").x) / 2,
  hipHeight: (at) => at("leftUpperLeg").y,
  thighLength: (at) => at("leftUpperLeg").distanceTo(at("leftLowerLeg")),
  shinLength: (at) => at("leftLowerLeg").distanceTo(at("leftFoot")),
} satisfies Record<string, (at: (bone: string) => Vector3) => number>;
export type Part = keyof typeof PARTS;

/** The body references to compare with. human is a human body, anime is anime proportions. */
const REFERENCES = { human, anime };
export type Reference = keyof typeof REFERENCES;

export const reference = (bone: string, body: Reference = "human") => {
  const { joints } = REFERENCES[body];
  return new Vector3().fromArray(joints[bone as keyof typeof joints]);
};

/** For each skeleton measurement, the difference from the reference (m, scaled to the height of the reference. Positive means larger than the reference). top: the highest vertex of the model. */
export function boneGaps(
  at: (bone: string) => Vector3,
  top: number,
  body: Reference = "human",
) {
  const scale = REFERENCES[body].height / (top - HAIR);
  return Object.fromEntries(
    Object.entries(PARTS).map(([name, measure]) => [
      name,
      measure(at) * scale - measure((bone) => reference(bone, body)),
    ]),
  ) as Record<Part, number>;
}

/** The bone rotations that lower the arms to the same angle as in the reference. lift: the angles by which they are raised from the T-pose (pose.json). */
export function lowered(
  lift: Record<string, number>,
  body: Reference = "human",
) {
  const { arm } = REFERENCES[body];
  const turns = new Map<string, Quaternion>();
  const z = new Vector3(0, 0, 1);
  for (const [side, sign] of [
    ["left", 1],
    ["right", -1],
  ] as const) {
    let parent = 0;
    for (const [bone, down] of [
      ["Shoulder", 0],
      ["UpperArm", arm.upper],
      ["LowerArm", arm.fore],
    ] as const) {
      const angle = -(down + (lift[side + bone] ?? 0));
      turns.set(
        side + bone,
        new Quaternion().setFromAxisAngle(
          z,
          (sign * (angle - parent) * Math.PI) / 180,
        ),
      );
      parent = angle;
    }
  }
  return turns;
}

/** Where the edges of the surfaces cross the line at value on axis, the outermost value (in the direction sign) on the axis other. The neck and everything above it are left out. */
function reach(
  meshes: { position: Float32Array; index: ArrayLike<number> }[],
  [axis, value]: [number, number],
  other: number,
  sign: number,
  limit: number,
) {
  let far = Number.NEGATIVE_INFINITY;
  for (const { position: p, index } of meshes)
    for (let t = 0; t < index.length; t += 3)
      for (let k = 0; k < 3; k++) {
        const [i, j] = [index[t + k] * 3, index[t + ((k + 1) % 3)] * 3];
        const [a, b] = [p[i + axis] - value, p[j + axis] - value];
        if (a * b >= 0 || p[i + 1] > limit || p[j + 1] > limit) continue;
        const [u, v] = [p[i + other], p[j + other]];
        far = Math.max(far, sign * (u + ((v - u) * a) / (a - b)));
      }
  return far;
}

/** For a body with its arms lowered to the angle of the reference, how far the left and right shoulder lines are from the bare body outline (m, positive is outside). From near the neck to above the elbow. */
export function shoulderGaps(
  meshes: { position: Float32Array; index: ArrayLike<number> }[],
  top: number,
  body: Reference = "human",
) {
  const base = REFERENCES[body];
  const scale = base.height / (top - HAIR);
  const limit = 1.44 / scale;
  return [1, -1].map((side) => [
    ...base.top.map(
      ([x, y]) =>
        reach(meshes, [0, (side * x) / scale], 1, 1, limit) * scale - y,
    ),
    ...base.side.map(
      ([y, x]) => reach(meshes, [1, y / scale], 0, side, limit) * scale - x,
    ),
  ]);
}
