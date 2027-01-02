// For motions that touch something, measures whether the surfaces of the hand and the other part come apart or go into each other. Used by review.ts. The places that touch are written in `touch` of motions-review.json.
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { type Quaternion, Triangle, Vector3 } from "three";
import { crossings, facesOf } from "../model/crossings.ts";
import { duration } from "../model/rehearse.ts";
import { type Surface, sink, strained, triangles } from "../model/strain.ts";
import { frames, readMotion } from "./inspect.ts";
import type { Rest } from "./rig.ts";

/** A place that touches. Surfaces are written in the same way as in strain.ts (material:side@bone). */
export interface Contact {
  /** The surface of the hand that touches, and the surface that is touched. */
  hand: string;
  on: string;
  /** The time during which it keeps touching (seconds). */
  time: [number, number];
  /** The upper limit of the shortest distance between the surfaces during that time (mm). */
  gap: number;
  /** The upper limit of the depth that the surface of the hand goes behind the other surface during that time (mm). */
  sink: number;
  /** When the hand reaches around: the lower limit of how far it goes past the center line of bone (mm). Negative if it does not reach the line. */
  past?: { bone: VRMHumanBoneName; least: number };
}

/** The interval for measuring (seconds). */
const STEP = 0.2;

/** The shortest distance between two surfaces (m). 0 if they intersect. */
export function distance(a: Float32Array, b: Float32Array) {
  if (crossings(facesOf(a), facesOf(b)).length) return 0;
  let best = Number.POSITIVE_INFINITY;
  const p = new Vector3();
  const on = new Vector3();
  const face = new Triangle();
  // Look from both sides, so that it can measure even when the density of the vertices differs
  for (const [points, faces] of [
    [a, b],
    [b, a],
  ]) {
    const low = new Vector3(Infinity, Infinity, Infinity);
    const high = low.clone().negate();
    for (let i = 0; i < points.length; i += 3) {
      p.fromArray(points, i);
      low.min(p);
      high.max(p);
    }
    const seen = new Set<string>();
    const unique: Vector3[] = [];
    for (let i = 0; i < points.length; i += 3) {
      const key = `${points[i]},${points[i + 1]},${points[i + 2]}`;
      if (seen.has(key)) continue;
      seen.add(key);
      unique.push(new Vector3().fromArray(points, i));
    }
    for (let i = 0; i < faces.length; i += 9) {
      face.a.fromArray(faces, i);
      face.b.fromArray(faces, i + 3);
      face.c.fromArray(faces, i + 6);
      // Skip a triangle that is farther than the box around the points
      const away = on
        .copy(low)
        .sub(p.copy(face.a).max(face.b).max(face.c))
        .max(p.copy(face.a).min(face.b).min(face.c).sub(high))
        .max(new Vector3());
      if (away.length() >= best) continue;
      const reach = Math.max(
        face.a.distanceTo(face.b),
        face.a.distanceTo(face.c),
      );
      for (const q of unique) {
        if (q.distanceTo(face.a) - reach >= best) continue;
        best = Math.min(best, face.closestPointToPoint(q, on).distanceTo(q));
      }
    }
  }
  return best;
}

export interface Touched {
  /** The largest distance and the deepest sinking (mm), and their times. */
  gap: number;
  sink: number;
  /** The smallest value of how far it went past the center line (mm). */
  past: number;
  at: { gap: number; sink: number; past: number };
}

/** Measure every 0.2 seconds during the contact, and return the worst values. */
export async function touched(
  model: string,
  rest: Rest,
  vrma: string,
  { hand, on, time: [from, to], past }: Contact,
): Promise<Touched> {
  const length = duration(vrma);
  const count = Math.max(2, Math.ceil((to - from) / STEP) + 1);
  const parts = Array.from(
    { length: count },
    (_, i) => (from + ((to - from) * i) / (count - 1)) / length,
  );
  const motion = readMotion(vrma);
  const bones = past ? frames(rest, motion) : [];
  const out: Touched = {
    gap: 0,
    sink: 0,
    past: Number.POSITIVE_INFINITY,
    at: { gap: 0, sink: 0, past: 0 },
  };
  const right = /:right/.test(hand);
  await strained(model, vrma, parts, (surfaces: Surface[], time) => {
    const [a, b] = [hand, on].map((what) => triangles(surfaces, what));
    const gap = distance(a, b) * 1000;
    if (gap >= out.gap) [out.gap, out.at.gap] = [gap, time];
    const { depth } = sink(a, b);
    if (depth >= out.sink) [out.sink, out.at.sink] = [depth, time];
    if (!past) return;
    const { at, world } =
      bones[Math.round(time * ((bones.length - 1) / length))];
    const origin = at.get(past.bone) as Vector3;
    // For the right hand, how far it went past to the character's own left
    const across = new Vector3(right ? 1 : -1, 0, 0).applyQuaternion(
      world.get(past.bone) as Quaternion,
    );
    let most = Number.NEGATIVE_INFINITY;
    for (let i = 0; i < a.length; i += 3)
      most = Math.max(
        most,
        new Vector3().fromArray(a, i).sub(origin).dot(across) * 1000,
      );
    if (most <= out.past) [out.past, out.at.past] = [most, time];
  });
  return out;
}
