// Checks, with a shared motion, that the comparison of motions (same.ts) treats differences of only rounding error as the same, and reports a difference when the motion is changed.
import { describe, expect, test } from "vitest";
import { SHARED } from "./clips.ts";
import { modelOf, restOf } from "./rest.ts";
import { differences, LIMIT } from "./same.ts";
import { bake } from "./timeline.ts";
import { writeVrma } from "./vrma.ts";

const clip = SHARED[0];
type Motion = ReturnType<typeof bake>;
/** Change a baked motion with change, and write it. */
function written(change: (motion: Motion) => void = () => {}, name = "a") {
  const motion = bake(restOf(modelOf(clip.model)), clip);
  change(motion);
  return writeVrma(name, motion);
}
const kept = written();
const turn = (motion: Motion) => {
  const track = motion.rotations.get("rightUpperArm");
  if (!track) throw new Error("there is no motion for the right upper arm");
  return track.values;
};

test("the same motion is the same", () => {
  expect(differences(kept, written())).toEqual([]);
});

test("it is the same even if every value is off by the smallest step of a 32-bit float", () => {
  const made = written((motion) => {
    for (const { values } of [...motion.rotations.values(), motion.hips]) {
      const bits = new Int32Array(
        values.buffer,
        values.byteOffset,
        values.length,
      );
      // Moving 0 down makes it not a number
      for (const [i, bit] of bits.entries()) if (bit) bits[i] += i % 2 ? 1 : -1;
    }
    for (const { position } of motion.rest.values()) position.y += 1e-16;
  });
  expect(Buffer.compare(kept, made)).not.toBe(0);
  expect(differences(kept, made)).toEqual([]);
});

describe("reports a difference when the motion is changed", () => {
  test.each<[string, (motion: Motion) => void]>([
    [
      "arm rotation by 0.001 degrees",
      (m) => {
        turn(m)[4] += (0.001 * Math.PI) / 360;
      },
    ],
    [
      "hip height by 0.001 mm",
      (m) => {
        m.hips.values[1] += 1e-6;
      },
    ],
    [
      "time by 0.01 ms",
      (m) => {
        m.hips.times[1] += 1e-5;
      },
    ],
    [
      "bone length by 0.001 mm",
      (m) => {
        m.rest.get("spine")?.position.add({ x: 0, y: 1e-6, z: 0 });
      },
    ],
    [
      "a value that is not a number",
      (m) => {
        turn(m)[0] = Number.NaN;
      },
    ],
    [
      "removing the motion of one bone",
      (m) => {
        m.rotations.delete("rightUpperArm");
      },
    ],
  ])("%s", (_, change) => {
    expect(differences(kept, written(change))).not.toEqual([]);
  });

  test("values that are not numbers in both", () => {
    const broken = written((m) => {
      turn(m)[0] = Number.NaN;
    });
    expect(differences(broken, broken)).not.toEqual([]);
  });

  test("the name", () => {
    expect(differences(kept, written(undefined, "b"))).not.toEqual([]);
  });

  test("the way it was written itself (making the motion only 0.1% larger)", () => {
    const made = written((m) => {
      const values = turn(m);
      for (const i of values.keys()) if (i % 4 < 3) values[i] *= 1.001;
    });
    expect(differences(kept, made)).not.toEqual([]);
  });
});

test("reports a file that is not VRMA as different", () => {
  expect(differences(new TextEncoder().encode("another motion"), kept)).toEqual(
    ["not in the VRMA format"],
  );
});

test("the tolerance is less than 0.0001 degrees in rotation", () => {
  expect((2 * LIMIT * 180) / Math.PI).toBeLessThan(1e-4);
});
