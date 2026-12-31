// Turns the manner of a motion (how fast it arrives, how long it stops, the tilt of the head, how close the hands are, and so on) into numbers. Used by review.ts, which checks that a motion looks like the character and differs from those of other characters.
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { MathUtils, type Quaternion, Vector3 } from "three";
import { type Baked, frames } from "./inspect.ts";
import type { Rest } from "./rig.ts";

const deg = MathUtils.radToDeg;

/** The values of the manner and how to read them. The names are the keys of `manner` in motions-review.json. */
export const MANNERS = {
  /** From the start of the movement until the hands and the head stop. 0 for a motion where neither the hands nor the head move. */
  rise: "time to reach the peak (seconds)",
  /** The longest time that the hands and the head stay still after the movement started. */
  hold: "length of the stop (seconds)",
  /** How many times the hands or the head started to move. 2 for raising and lowering. */
  moves: "number of movement starts",
  tilt: "largest head tilt (degrees)",
  shoulders: "average tilt of the shoulder line (degrees)",
  hands: "closest distance between the hands (cm)",
  apart: "distance between the hands in the starting pose (cm)",
  knees: "average distance between the knees (cm)",
} as const;
export type Manner = Record<keyof typeof MANNERS, number>;

/** Anything slower than this counts as still (m/second). Breathing and the sway of the weight are slower than this. */
const STILL = 0.08;

export function mannerOf(rest: Rest, motion: Baked): Manner {
  const all = frames(rest, motion);
  const dt = motion.duration / (all.length - 1);
  const at = (i: number, bone: string) =>
    all[i].at.get(bone as VRMHumanBoneName) as Vector3;
  const mean = (f: (i: number) => number) =>
    all.reduce((sum, _, i) => sum + f(i), 0) / all.length;
  const gap = (i: number) =>
    at(i, "leftMiddleProximal").distanceTo(at(i, "rightMiddleProximal")) * 100;

  /** A list of [moving or not, number of frames]. */
  const runs: [boolean, number][] = [];
  for (let i = 1; i < all.length; i++) {
    const moving = ["leftHand", "rightHand", "head"].some(
      (b) => at(i, b).distanceTo(at(i - 1, b)) / dt > STILL,
    );
    const last = runs.at(-1);
    if (last?.[0] === moving) last[1]++;
    else runs.push([moving, 1]);
  }
  const moves = runs.filter(([moving]) => moving);
  // Look only at the stops in the middle of the motion. The waiting at the start and the end is not counted
  const pauses = runs.slice(1, -1).filter(([moving]) => !moving);
  return {
    rise: (moves[0]?.[1] ?? 0) * dt,
    hold: Math.max(0, ...pauses.map(([, n]) => n)) * dt,
    moves: moves.length,
    tilt: Math.max(
      ...all.map(({ world }) => {
        const side = new Vector3(1, 0, 0).applyQuaternion(
          world.get("head") as Quaternion,
        );
        return Math.abs(deg(Math.asin(MathUtils.clamp(side.y, -1, 1))));
      }),
    ),
    shoulders: mean((i) => {
      const d = at(i, "leftUpperArm").clone().sub(at(i, "rightUpperArm"));
      return Math.abs(deg(Math.atan2(d.y, Math.hypot(d.x, d.z))));
    }),
    hands: Math.min(...all.map((_, i) => gap(i))),
    apart: gap(0),
    knees: mean(
      (i) => Math.abs(at(i, "leftLowerLeg").x - at(i, "rightLowerLeg").x) * 100,
    ),
  };
}

const COMPARED: VRMHumanBoneName[] = [
  "head",
  "upperChest",
  "leftUpperArm",
  "leftLowerArm",
  "leftHand",
  "rightUpperArm",
  "rightLowerArm",
  "rightHand",
];
/** The pose difference between two motions (degrees). At 21 times, with the lengths matched, it averages the differences between the directions of the head, the chest and both arms. 0 for the same motion. */
export function apartOf(rest: Rest, a: Baked, b: Baked) {
  const [one, two] = [a, b].map((motion) => frames(rest, motion));
  const n = 21;
  let sum = 0;
  for (let k = 0; k < n; k++) {
    const [p, q] = [one, two].map(
      (all) => all[Math.round((k / (n - 1)) * (all.length - 1))].world,
    );
    for (const bone of COMPARED)
      sum += deg(
        (p.get(bone) as Quaternion).angleTo(q.get(bone) as Quaternion),
      );
  }
  return sum / n / COMPARED.length;
}
