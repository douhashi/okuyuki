// Makes a motion from a list of key poses. Between them it connects with smooth curves that do not stop, and delays each part of the body a little to make it look soft.
import { isDeepStrictEqual } from "node:util";
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { Matrix4, Quaternion, Vector3 } from "three";
import {
  type Arm,
  type Pose,
  type Rest,
  SIDES,
  solve,
  type V3,
} from "./rig.ts";
import { during } from "./shape.ts";
import type { HumanoidMotion } from "./vrma.ts";

/** Makes the hand bone by reach a point that is at (m) away from the body bone bone. The wrist position is solved from the bone lengths. */
export interface Touch {
  bone: VRMHumanBoneName;
  at: V3;
  /** The bone whose direction at is measured in. bone if not given. When touching an arm bone, measuring from the chest (upperChest) is easier to write. */
  turn?: VRMHumanBoneName;
  /** The hand bone that reaches the point. The default is the bone at the tip of the index finger. Do not add left or right. */
  by?: string;
}
/**
 * Changes only part of a pose. For an arm, touch can be written instead of the wrist position (at).
 * touch continues until the next key pose that writes a wrist position (at). During that time, the touching place does not come apart even if breathing or head movement is added.
 */
export type Change = {
  [K in keyof Pose]?: Pose[K] extends unknown[]
    ? Pose[K]
    : Pose[K] extends Arm
      ? Partial<Arm> & { touch?: Touch }
      : Partial<Pose[K]>;
};
export interface Clip {
  name: string;
  /** The model to take the bone lengths from (the name of a folder in characters/). For the shared motions, SHARED_BODY of rest.ts. */
  model: string;
  /** For a motion remade to fit a body: the id of the original motion. */
  from?: string;
  /** The multiplier for the delay of each part. The smaller it is, the more the whole body stops together. 1 if not given. */
  lag?: number;
  /** The length (seconds). The start and the end have the same pose, so it can be played in a loop. */
  length: number;
  /**
   * [time, change from the previous key pose, overshoot]. The pose at the start is base.
   * The overshoot is the ratio by which the body and the wrist positions go past the pose (0.08 is 8%). They return to the written pose in 0.2 seconds and stop.
   */
  keys: [number, Change, number?][];
  base: Pose;
  /** Movement added to the key poses, such as breathing and the sway of the weight. t is in seconds. */
  layer?: (t: number, pose: Pose) => void;
}

const FPS = 30;
/** The delay of each part (seconds). In the order in which force travels, from the center of the body outward. */
const LAG: [RegExp, number][] = [
  [/^(hips|pelvis|leftFoot|rightFoot)/, 0],
  [/^chest/, 0.05],
  [/^head/, 0.02],
  [/^(left|right)\.(shoulder)/, 0.03],
  [/^(left|right)\.(at|elbow)/, 0.06],
  [/^(left|right)\.(fingers|palm)/, 0.12],
  [/^(left|right)\.(curl|fan|thumb)/, 0.16],
];

type Tree = { [k: string]: Tree | number };
function flatten(tree: Tree, prefix = "", out = new Map<string, number>()) {
  for (const [k, v] of Object.entries(tree)) {
    if (typeof v === "number") out.set(prefix + k, v);
    else flatten(v, `${prefix}${k}.`, out);
  }
  return out;
}
function assemble(flat: Map<string, number>, like: Pose): Pose {
  const pose = structuredClone(like) as unknown as Tree;
  for (const [path, v] of flat) {
    const keys = path.split(".");
    const last = keys.pop() as string;
    let at = pose;
    for (const k of keys) at = at[k] as Tree;
    at[last] = v;
  }
  return pose as unknown as Pose;
}

/** Add the change b to the pose a. */
export function altered(a: Pose, b: Change): Pose {
  const out = structuredClone(a) as unknown as Record<string, unknown>;
  for (const [k, v] of Object.entries(b)) {
    if (Array.isArray(v)) {
      out[k] = [...v];
      continue;
    }
    const { touch: _, ...parts } = structuredClone(v) as { touch?: Touch };
    out[k] = { ...(out[k] as object), ...parts };
  }
  return out as unknown as Pose;
}

type Touches = Partial<Record<(typeof SIDES)[number], Touch>>;
/** What is touched after adding the change b. Writing a wrist position ends the contact. */
const touching = (now: Touches, b: Change): Touches =>
  Object.fromEntries(
    SIDES.flatMap((side) => {
      const touch = b[side]?.touch ?? (b[side]?.at ? undefined : now[side]);
      return touch ? [[side, touch]] : [];
    }),
  );

/** Solve the wrist position of a touching hand from the bone lengths. When a hand touches the other arm, solve twice so that the other arm is decided first. */
function settle(rest: Rest, pose: Pose, touches: Touches): Pose {
  const out = structuredClone(pose);
  for (let i = 0; i < 2; i++)
    for (const side of SIDES) {
      const touch = touches[side];
      if (!touch) continue;
      const { at, world } = solve(rest, out);
      const point = (bone: string) => at.get(bone as VRMHumanBoneName);
      const [origin, hand, tip, heart] = [
        touch.bone,
        `${side}Hand`,
        `${side}${touch.by ?? "IndexDistal"}`,
        "upperChest",
      ].map(point) as Vector3[];
      const goal = new Vector3(...touch.at)
        .applyQuaternion(world.get(touch.turn ?? touch.bone) as Quaternion)
        .add(origin);
      // The direction of the hand is measured from the chest, so the offset from the wrist to the fingertip does not change wherever the wrist is placed
      out[side].at = goal
        .sub(tip.clone().sub(hand))
        .sub(heart)
        .applyQuaternion(
          (world.get("upperChest") as Quaternion).clone().invert(),
        )
        .toArray() as V3;
    }
  return out;
}

/** The time it takes to move toward the touched place before the contact, and to move back after it (seconds). */
const CLING = 0.25;
/** Move the hand to the touched place during the contact, and gradually before and after it, so that added movement (such as breathing) does not separate it. plain is the pose before adding, and posed is the pose after adding. */
function cling(
  rest: Rest,
  plain: Pose,
  posed: Pose,
  touches: Touches,
  t: number,
  spans: Partial<Record<(typeof SIDES)[number], [number, number]>>,
): Pose {
  const [still, moved] = [plain, posed].map((p) => settle(rest, p, touches));
  const out = structuredClone(posed);
  for (const side of SIDES) {
    const span = spans[side];
    if (!span) continue;
    const near = during(t, span[0] - CLING, span[1] + CLING, CLING);
    const held = during(t, span[0], span[1], CLING);
    out[side].at = plain[side].at.map((v, i) => {
      const layer = posed[side].at[i] - v;
      const follow = moved[side].at[i] - still[side].at[i];
      return (
        v + layer + (follow - layer) * near + (still[side].at[i] - v) * held
      );
    }) as V3;
  }
  return out;
}

/** The time from the overshoot until it returns to the written pose (seconds). */
const REBOUND = 0.2;
/** The pose that goes past b by the ratio amount, coming from a. The direction of the hands, the fingers and the feet stay as in b, because going past looks unnatural for them. */
function overshot(a: Pose, b: Pose, amount: number): Pose {
  const from = flatten(a as unknown as Tree);
  const to = flatten(b as unknown as Tree);
  for (const [path, v] of to)
    if (/^(hips|pelvis|chest|head|\w+\.(at|shoulder))\./.test(path))
      to.set(path, v + (v - (from.get(path) as number)) * amount);
  // The ankle positions (leftFoot.at) do not move, because the feet are on the floor
  return { ...assemble(to, b), leftFoot: b.leftFoot, rightFoot: b.rightFoot };
}

/** A smooth curve that goes through the points and never past them (it stops at the ends). */
function curve(times: number[], values: number[]) {
  const n = times.length;
  const slope = values.map((v, i) => {
    if (i === 0 || i === n - 1) return 0;
    const [h0, h1] = [times[i] - times[i - 1], times[i + 1] - times[i]];
    const [d0, d1] = [(v - values[i - 1]) / h0, (values[i + 1] - v) / h1];
    if (d0 * d1 <= 0) return 0;
    const [w0, w1] = [2 * h1 + h0, h1 + 2 * h0];
    return (w0 + w1) / (w0 / d0 + w1 / d1);
  });
  return (t: number) => {
    if (t <= times[0]) return values[0];
    if (t >= times[n - 1]) return values[n - 1];
    let i = 0;
    while (times[i + 1] < t) i++;
    const h = times[i + 1] - times[i];
    const s = (t - times[i]) / h;
    // A curve of degree 5: the acceleration is also 0 at the key poses, so starts and stops are soft
    const s3 = s * s * s;
    const a = 1 - 10 * s3 + 15 * s3 * s - 6 * s3 * s * s;
    const b = s - 6 * s3 + 8 * s3 * s - 3 * s3 * s * s;
    const c = -4 * s3 + 7 * s3 * s - 3 * s3 * s * s;
    return (
      values[i] * a +
      values[i + 1] * (1 - a) +
      h * (slope[i] * b + slope[i + 1] * c)
    );
  };
}

/** Turn the direction of the hand (fingertips and palm) into one rotation. */
function grip({ fingers, palm }: Arm) {
  const x = new Vector3(...fingers).normalize();
  const y = new Vector3(...palm).negate();
  y.addScaledVector(x, -y.dot(x)).normalize();
  return new Quaternion().setFromRotationMatrix(
    new Matrix4().makeBasis(x, y, x.clone().cross(y)),
  );
}

/**
 * The curve of the direction of the hand. Mixing the directions of the fingertips and the palm by component collapses the direction in the middle, and the wrist flips suddenly.
 * So turn them into rotations before mixing, and always take the shorter way around.
 */
function hand(times: number[], arms: Arm[]) {
  const turns = arms.map(grip);
  for (let i = 1; i < turns.length; i++) {
    const q = turns[i];
    if (q.dot(turns[i - 1]) < 0) q.set(-q.x, -q.y, -q.z, -q.w);
  }
  const parts = (["x", "y", "z", "w"] as const).map((k) =>
    curve(
      times,
      turns.map((q) => q[k]),
    ),
  );
  return (t: number) => {
    const [x, y, z, w] = parts.map((f) => f(t));
    const q = new Quaternion(x, y, z, w).normalize();
    return {
      fingers: new Vector3(1, 0, 0).applyQuaternion(q).toArray() as V3,
      palm: new Vector3(0, -1, 0).applyQuaternion(q).toArray() as V3,
    };
  };
}

/** Make a function that returns the pose at each time from the keys. */
export function play(rest: Rest, { base, keys, length, layer, lag = 1 }: Clip) {
  const poses: [number, Pose][] = [[0, base]];
  /** The touching hand, and the time from when it touches until it starts to move away. */
  const held: {
    side: (typeof SIDES)[number];
    touch: Touch;
    span: [number, number];
  }[] = [];
  let touches: Touches = {};
  for (const [t, change, bounce] of keys) {
    const [, before] = poses.at(-1) as [number, Pose];
    const last = touches;
    touches = touching(touches, change);
    const pose = settle(rest, altered(before, change), touches);
    for (const side of SIDES) {
      const touch = touches[side];
      if (!touch) continue;
      const now = held.findLast((h) => h.side === side);
      // Key poses that keep touching the same place are combined into one contact
      if (now && last[side] && isDeepStrictEqual(last[side], touch))
        now.span[1] = t;
      else held.push({ side, touch, span: [bounce ? t + REBOUND : t, t] });
    }
    if (bounce)
      poses.push([t, overshot(before, pose, bounce)], [t + REBOUND, pose]);
    else poses.push([t, pose]);
  }
  poses.push([length, base]);
  const flat = poses.map(([, p]) => flatten(p as unknown as Tree));
  // Even with the delay, return to the same pose at the start and the end
  const late = (path: string) => {
    const delay = lag * (LAG.find(([r]) => r.test(path))?.[1] ?? 0);
    return poses.map(([t], i) =>
      i === 0 || i === poses.length - 1
        ? t
        : Math.min(length - 0.02 * (poses.length - i), t + delay),
    );
  };
  const tracks = new Map(
    [...flat[0].keys()].map((path) => {
      return [
        path,
        curve(
          late(path),
          flat.map((f) => f.get(path) as number),
        ),
      ];
    }),
  );
  const hands = SIDES.map(
    (side) =>
      [
        side,
        hand(
          late(`${side}.fingers`),
          poses.map(([, p]) => p[side]),
        ),
      ] as const,
  );
  return (t: number) => {
    const pose = assemble(
      new Map([...tracks].map(([path, f]) => [path, f(t)])),
      base,
    );
    for (const [side, at] of hands) Object.assign(pose[side], at(t));
    const plain = structuredClone(pose);
    layer?.(t, pose);
    const now = held.filter(
      ({ span }) => t > span[0] - CLING && t < span[1] + CLING,
    );
    if (!now.length) return pose;
    return cling(
      rest,
      plain,
      pose,
      Object.fromEntries(now.map(({ side, touch }) => [side, touch])),
      t,
      Object.fromEntries(now.map(({ side, span }) => [side, span])),
    );
  };
}

export const frames = (length: number) => Math.round(length * FPS) + 1;

/** Turn a motion into a form that can be written as VRMA. */
export function bake(rest: Rest, clip: Clip): HumanoidMotion {
  const at = play(rest, clip);
  const n = frames(clip.length);
  const times = Float32Array.from({ length: n }, (_, i) => i / FPS);
  const rotations = new Map<VRMHumanBoneName, Float32Array>();
  const hips = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const solved = solve(rest, at(times[i]));
    for (const [bone, q] of solved.local) {
      let values = rotations.get(bone);
      if (!values) {
        values = new Float32Array(n * 4);
        rotations.set(bone, values);
      }
      // Of the 2 values that mean the same direction, choose the one closer to the previous value
      if (i) {
        const k = (i - 1) * 4;
        const dot =
          q.x * values[k] +
          q.y * values[k + 1] +
          q.z * values[k + 2] +
          q.w * values[k + 3];
        if (dot < 0) q.set(-q.x, -q.y, -q.z, -q.w);
      }
      q.toArray(values, i * 4);
    }
    (solved.at.get("hips") as Vector3).toArray(hips, i * 3);
  }
  return {
    duration: clip.length,
    rest: new Map(
      [...rest].map(([b, r]) => [
        b,
        { position: new Vector3().copy(r.position), parent: r.parent },
      ]),
    ),
    rotations: new Map(
      [...rotations].map(([b, values]) => [b, { times, values }]),
    ),
    hips: { times, values: hips },
  };
}

/** The length that counts as not reached (m). It leaves out the shortage from the slight bend kept in a straight arm and from the sway of breathing. */
const MISS = 0.002;

/** The hands whose wrist does not reach the written position (at or touch), with the time when it is farthest (seconds) and the distance (m). */
export function missed(rest: Rest, clip: Clip) {
  const at = play(rest, clip);
  const worst = SIDES.map((side) => ({ side, time: 0, short: 0 }));
  for (let i = 0; i < frames(clip.length); i++) {
    const { short } = solve(rest, at(i / FPS));
    for (const hand of worst)
      if (short[hand.side] > hand.short)
        Object.assign(hand, { time: i / FPS, short: short[hand.side] });
  }
  return worst.filter(({ short }) => short > MISS);
}
