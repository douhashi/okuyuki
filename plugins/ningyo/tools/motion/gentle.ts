// A calm standing pose with the hands close together. Used by the shared motions (clips.ts) and by custom motions made with the same standing pose.
import type { Arm, Pose } from "./rig.ts";
import { wave } from "./shape.ts";
import type { Clip } from "./timeline.ts";

/** The hands lightly on top of each other in front of the lower belly. The right hand is on the left hand. */
export const FOLDED: { left: Arm; right: Arm } = {
  left: {
    at: [0.05, -0.222, 0.166],
    fingers: [-0.84, -0.5, 0.14],
    palm: [0.05, -0.22, -1],
    elbow: [0.85, -0.45, -0.5],
    shoulder: [-1, 2],
    curl: [0.16, 0.2, 0.24, 0.28],
    fan: 2,
    thumb: 0.25,
  },
  right: {
    at: [-0.055, -0.206, 0.186],
    fingers: [0.86, -0.46, 0.1],
    palm: [-0.05, -0.24, -1],
    elbow: [-0.85, -0.45, -0.5],
    shoulder: [-1, 2],
    curl: [0.12, 0.18, 0.24, 0.3],
    fan: 3,
    thumb: 0.2,
  },
};

/** The pose at the start and the end of the motions with this way of standing. The weight is on the left foot, and the right foot is a little forward. */
export const STAND: Pose = {
  hips: [0.016, -0.004, 0],
  pelvis: [2, -4, 3.5],
  chest: [-3, 3, -5],
  head: [2, 1, 3],
  ...FOLDED,
  leftFoot: { at: [-0.04, 0, -0.012], turn: 8, heel: 0, knee: -6 },
  rightFoot: { at: [0.04, 0, 0.036], turn: 13, heel: 0, knee: -16 },
};

/** Breathing and a slight sway of the weight. Each is added a number of times that returns to the start after one loop. */
const alive =
  (length: number, amount = 1) =>
  (t: number, pose: Pose) => {
    const breath = wave(t, length, Math.max(1, Math.round(length / 3.9)));
    const sway = wave(t, length, Math.max(1, Math.round(length / 5.8)));
    pose.chest[0] -= 0.7 * breath * amount;
    pose.head[0] += 0.5 * breath * amount;
    pose.left.shoulder[0] += 0.8 * breath * amount;
    pose.right.shoulder[0] += 0.8 * breath * amount;
    pose.left.at[1] += 0.0016 * breath * amount;
    pose.right.at[1] += 0.0016 * breath * amount;
    pose.hips[0] += 0.004 * sway * amount;
    pose.pelvis[2] += 0.5 * sway * amount;
    pose.chest[2] -= 0.8 * sway * amount;
    pose.head[2] += 0.5 * sway * amount;
  };

/** Make a motion that starts from this standing pose and returns to it, with the bone lengths of model. */
export const standing =
  (model: string) =>
  (
    name: string,
    length: number,
    keys: Clip["keys"],
    extra?: Clip["layer"],
  ): Clip => ({
    name,
    model,
    length,
    base: STAND,
    keys,
    layer: (t, pose) => {
      alive(length)(t, pose);
      extra?.(t, pose);
    },
  });
