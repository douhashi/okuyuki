// Compares numerically whether a motion (VRMA) that was written again is the same as the kept one.
// The last digit of trigonometric functions differs between builds of node, so the file hash changes even for the same motion. So the order, the bones and the lengths must match exactly, and the numbers must be within the tolerance below.
// For VRM, tools/sculpt/same.py does the same.
import { readGlb } from "../model/glb.ts";

/**
 * The allowed difference (quaternion components for rotations, m for movements, seconds for times).
 * The measured difference was 0 between official builds (22.x, 24.x and 26.x), 2e-17 between those and the build of an OS package, and only 2e-16 even when every result of the trigonometric and similar functions was shifted in the last digit.
 * However, a value that falls on the border of rounding to a 32-bit float can be off by one step (1.2e-7 for values from 1 up to but not including 2), so up to twice that is allowed. In rotation, this is less than 0.0001 degrees.
 */
export const LIMIT = 2.5e-7;

/** The differences found. Empty if they are the same. */
export function differences(kept: Uint8Array, made: Uint8Array): string[] {
  const magic = (file: Uint8Array) =>
    new TextDecoder().decode(file.subarray(0, 4));
  if (magic(kept) !== "glTF" || magic(made) !== "glTF")
    return ["not in the VRMA format"];
  const [a, b] = [readGlb(kept), readGlb(made)];
  const out: string[] = [];
  // A value that is not a number is not accepted, even if both have it in the same place
  const near = (x: number, y: number) => Math.abs(x - y) <= LIMIT;
  const walk = (x: unknown, y: unknown, at: string) => {
    if (typeof x === "number" && typeof y === "number") {
      if (!near(x, y)) out.push(`${at}: ${x} and ${y}`);
    } else if (x && y && typeof x === "object" && typeof y === "object") {
      const [p, q] = [Object.entries(x), Object.entries(y)];
      if (p.map(([k]) => k).join() !== q.map(([k]) => k).join())
        out.push(`${at}: the fields or their number differ`);
      else
        for (const [i, [k, v]] of p.entries()) walk(v, q[i][1], `${at}.${k}`);
    } else if (x !== y) out.push(`${at}: ${x} and ${y}`);
  };
  walk(a.json, b.json, "JSON");
  if (out.length) return out; // if the order differs, the contents cannot be compared
  for (const i of a.json.accessors.keys()) {
    const [p, q] = [a.accessor(i), b.accessor(i)];
    let worst = 0;
    for (const [k, v] of p.entries())
      if (!near(v, q[k]))
        worst = Math.max(worst, Math.abs(v - q[k]) || Infinity);
    if (worst)
      out.push(
        `accessor ${i}: the difference ${worst} is over the tolerance ${LIMIT}`,
      );
  }
  return out;
}
