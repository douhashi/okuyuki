// Measures the pose at the peak of a custom motion (the height and the opening of the elbows, and the distance from a hand to a bone) and compares it with the ranges decided from the drawing. Used by review.ts.
// The ranges are written in `peak` of motions-review.json. How to decide them is in docs/motion.md#peak-pose.
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { MathUtils, type Quaternion, type Vector3 } from "three";
import { type Baked, frames } from "./inspect.ts";
import { type Rest, SIDES, type Side } from "./rig.ts";

const deg = MathUtils.radToDeg;
type Range = [number, number];

/** The direction of the upper arm, measured in the direction of the chest (degrees). */
interface Elbow<T> {
  /** The height of the elbow. 0 straight down, 90 level with the shoulder. */
  lift: T;
  /** How far the elbow opens to the outside. 0 straight ahead of or below the shoulder, negative toward the center of the body. */
  spread: T;
}
/** The pose at the peak, decided from the drawing. */
export interface Peak extends Record<Side, Elbow<Range>> {
  /** The drawing and the place in it, and what was read there. */
  from: string;
  /** The time during which the peak is held (seconds). */
  time: Range;
  /** The distance from the bone of a hand (the wrist) to another bone (mm). */
  reach: { hand: Side; to: VRMHumanBoneName; range: Range }[];
}

const ELBOWS = { lift: "elbow height", spread: "elbow opening" } as const;
const PARTS = Object.keys(ELBOWS) as (keyof typeof ELBOWS)[];

const isRange = (range?: unknown[]) =>
  range?.length === 2 &&
  range.every(Number.isFinite) &&
  (range as Range)[0] <= (range as Range)[1];

/** List what is missing or wrong in the written peak. hands are the surfaces of the hands in the touch of the same role. */
export function misshapen(peak: Peak | undefined, hands: string[]): string[] {
  if (!peak)
    return [
      "peak is missing. Decide the ranges of the pose from the drawing, before you make the motion (docs/motion.md#peak-pose of the tools)",
    ];
  const bad: string[] = [];
  if (!peak.from?.trim())
    bad.push("peak does not say which drawing it was decided from (from)");
  if (!isRange(peak.time) || peak.time[0] < 0 || peak.time[0] === peak.time[1])
    bad.push("time in peak is not written correctly");
  for (const side of SIDES)
    for (const part of PARTS)
      if (!isRange(peak[side]?.[part]))
        bad.push(`${side}.${part} in peak is not written correctly`);
  if (!Array.isArray(peak.reach))
    return [
      ...bad,
      "reach is missing in peak. Make it [] only when no hand touches or comes near anything",
    ];
  peak.reach.forEach(({ hand, to, range }, i) => {
    if (!SIDES.includes(hand) || !to || !isRange(range))
      bad.push(`reach[${i}] in peak is not written correctly`);
  });
  for (const surface of hands) {
    const side = surface.match(/:(left|right)/)?.[1];
    if (!peak.reach.some(({ hand }) => !side || hand === side))
      bad.push(
        `reach in peak does not have the ${side ? `${side} hand, which touches` : "hand that touches"} (${surface})`,
      );
  }
  return bad;
}

type Frame = ReturnType<typeof frames>[number];
const jointOf = ({ at }: Frame, bone: string) =>
  at.get(bone as VRMHumanBoneName) as Vector3;

/** The direction of the upper arm in one frame. */
export function elbowOf(frame: Frame, side: Side): Elbow<number> {
  const chest = frame.world.get("upperChest") as Quaternion;
  const d = jointOf(frame, `${side}LowerArm`)
    .clone()
    .sub(jointOf(frame, `${side}UpperArm`))
    .normalize()
    .applyQuaternion(chest.clone().invert());
  const out = side === "left" ? d.x : -d.x;
  return {
    lift: deg(Math.acos(MathUtils.clamp(-d.y, -1, 1))),
    spread: deg(Math.asin(MathUtils.clamp(out, -1, 1))),
  };
}

/** Measure every frame of the peak. values has, for each range, the value farthest outside it or closest to its ends. bad has what to fix. */
export function readPeak(rest: Rest, motion: Baked, peak: Peak) {
  const values: string[] = [];
  const bad: string[] = [];
  const [from, to] = peak.time;
  const all = frames(rest, motion);
  const dt = motion.duration / (all.length - 1);
  const [first, last] = [from, to].map((time) => Math.round(time / dt));
  if (last >= all.length)
    return {
      values,
      bad: [
        `the peak is ${from} to ${to} s, but the motion is only ${motion.duration.toFixed(2)} s long`,
      ],
    };
  const held = all.slice(first, last + 1);
  const compare = (
    what: string,
    unit: string,
    [low, high]: Range,
    measure: (frame: Frame) => number,
  ) => {
    const worst = held
      .map((frame, i) => {
        const value = measure(frame);
        const time = (first + i) * dt;
        return { value, time, over: Math.max(low - value, value - high) };
      })
      .reduce((a, b) => (b.over > a.over ? b : a));
    const got = `${what} at ${worst.time.toFixed(2)} s: ${worst.value.toFixed(1)} ${unit}`;
    values.push(`${got} (${low} to ${high})`);
    if (worst.over > 0) bad.push(`${got} (make it ${low} to ${high})`);
  };
  for (const side of SIDES)
    for (const part of PARTS)
      compare(
        `${side} ${ELBOWS[part]}`,
        "degrees",
        peak[side][part],
        (frame) => elbowOf(frame, side)[part],
      );
  for (const { hand, to, range } of peak.reach) {
    if (!rest.has(to)) {
      bad.push(`reach in peak: the model has no bone named ${to}`);
      continue;
    }
    compare(
      `${hand} hand to ${to}`,
      "mm",
      range,
      (frame) =>
        jointOf(frame, `${hand}Hand`).distanceTo(jointOf(frame, to)) * 1000,
    );
  }
  return { values, bad };
}
