// Small formulas that shape motions. Used in the layers added to the key poses (breathing, sway, repetition).
import type { Arm, V3 } from "./rig.ts";

/** A wave that swings count times during length, and returns to 0 at the start and the end. */
export const wave = (t: number, length: number, count: number, phase = 0) =>
  Math.sin((2 * Math.PI * count * t) / length + phase) - Math.sin(phase);

/** Rises and fades smoothly: 0 → 1 → 0. */
export const during = (t: number, from: number, to: number, soft = 0.35) => {
  const k = (x: number) => {
    const s = Math.min(1, Math.max(0, x));
    return s * s * (3 - 2 * s);
  };
  return k((t - from) / soft) * k((to - t) / soft);
};

/** Mirror the shape of the left arm to the right arm. */
export const mirror = (left: Arm): Arm => {
  const flip = ([x, y, z]: V3): V3 => [-x, y, z];
  return {
    ...structuredClone(left),
    at: flip(left.at),
    fingers: flip(left.fingers),
    palm: flip(left.palm),
    elbow: flip(left.elbow),
  };
};
