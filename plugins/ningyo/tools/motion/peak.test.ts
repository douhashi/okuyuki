import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { Euler, MathUtils, Quaternion } from "three";
import { describe, expect, test } from "vitest";
import { type Baked, frames } from "./inspect.ts";
import { elbowOf, misshapen, type Peak, readPeak } from "./peak.ts";
import { modelOf, restOf, SHARED_BODY } from "./rest.ts";

const rest = restOf(modelOf(SHARED_BODY));
type Turns = Partial<Record<VRMHumanBoneName, [number, number, number]>>;

/** A motion with one pose (the turn of each bone in degrees) for each second from 0. */
function moved(...poses: Turns[]): Baked {
  const bones = Object.keys(poses[0]) as VRMHumanBoneName[];
  const turn = (angles: [number, number, number] = [0, 0, 0]) =>
    new Quaternion()
      .setFromEuler(
        new Euler(...(angles.map(MathUtils.degToRad) as typeof angles)),
      )
      .toArray();
  return {
    duration: poses.length - 1,
    times: Float32Array.from(poses.keys()),
    rotations: new Map(
      bones.map((bone) => [
        bone,
        Float32Array.from(poses.flatMap((pose) => turn(pose[bone]))),
      ]),
    ),
    hips: Float32Array.from(poses.flatMap(() => [0, 1, 0])),
    height: 1,
  };
}

describe("the height and the opening of the elbows", () => {
  const poses: [string, Turns, { lift: number; spread: number }][] = [
    ["T-pose", {}, { lift: 90, spread: 90 }],
    [
      "straight down",
      { leftUpperArm: [0, 0, -90], rightUpperArm: [0, 0, 90] },
      { lift: 0, spread: 0 },
    ],
    [
      "straight to the front",
      { leftUpperArm: [0, -90, 0], rightUpperArm: [0, 90, 0] },
      { lift: 90, spread: 0 },
    ],
    [
      "across the body",
      { leftUpperArm: [0, 0, -120], rightUpperArm: [0, 0, 120] },
      { lift: 30, spread: -30 },
    ],
  ];
  const bodies: [string, Turns][] = [
    ["", {}],
    [", with the body turned", { hips: [20, 70, -15], spine: [10, 20, 5] }],
  ];
  test.each(
    bodies.flatMap(([body, turns]) =>
      poses.map(
        ([name, arms, want]) =>
          [name + body, { ...turns, ...arms }, want] as const,
      ),
    ),
  )("%s", (_, pose, want) => {
    const [frame] = frames(rest, moved(pose, pose));
    for (const side of ["left", "right"] as const) {
      const got = elbowOf(frame, side);
      expect(got.lift, side).toBeCloseTo(want.lift, 1);
      expect(got.spread, side).toBeCloseTo(want.spread, 1);
    }
  });
});

const wide = { lift: [0, 180], spread: [-90, 90] } as Peak["left"];
const peak: Peak = {
  from: "gestures.png, frame 4",
  time: [1, 2],
  left: wide,
  right: wide,
  reach: [],
};

describe("compares the peak with the ranges", () => {
  // The right arm is raised sideways by 10, 40, 70 and 90 degrees
  const motion = moved(
    ...[10, 40, 70, 90].map(
      (lift): Turns => ({ rightUpperArm: [0, 0, 90 - lift] }),
    ),
  );
  const low = { ...wide, lift: [45, 60] } as Peak["right"];

  test("reports only the value farthest outside, in the whole time of the peak", () => {
    expect(readPeak(rest, motion, { ...peak, right: low }).bad).toEqual([
      "right elbow height at 2.00 s: 70.0 degrees (make it 45 to 60)",
    ]);
    expect(
      readPeak(rest, motion, { ...peak, time: [0, 1], right: low }).bad,
    ).toEqual([
      "right elbow height at 0.00 s: 10.0 degrees (make it 45 to 60)",
    ]);
  });

  test("gives the values and the ranges when everything is inside", () => {
    const right = { ...wide, lift: [30, 80] } as Peak["right"];
    const { bad, values } = readPeak(rest, motion, { ...peak, right });
    expect(bad).toEqual([]);
    expect(values).toHaveLength(4);
    expect(values.join()).toMatch(
      /right elbow height at [12]\.00 s: [47]0\.0 degrees \(30 to 80\)/,
    );
  });

  test("measures the distance from a hand to a bone in mm", () => {
    const reach = (range: [number, number], to = "leftHand") =>
      readPeak(rest, moved({}, {}), {
        ...peak,
        time: [0, 1],
        reach: [{ hand: "right", to: to as VRMHumanBoneName, range }],
      }).bad;
    // In the T-pose, each wrist is 603.6 mm from the center
    expect(reach([1200, 1210])).toEqual([]);
    expect(reach([0, 100]).join()).toMatch(
      /^right hand to leftHand at \d\.00 s: 1207\.2 mm \(make it 0 to 100\)$/,
    );
    expect(reach([0, 100], "tail").join()).toContain("no bone named tail");
  });

  test("fails when the peak goes on after the end of the motion", () => {
    expect(
      readPeak(rest, motion, { ...peak, time: [1, 3.5] }).bad.join(),
    ).toContain("3.00 s long");
    expect(readPeak(rest, motion, { ...peak, time: [1, 3] }).bad).toEqual([]);
  });
});

describe("finds a peak that is not written correctly", () => {
  const hand = { hand: "right", to: "head", range: [60, 120] };

  test.each<[string, object | undefined, string[], string]>([
    ["there is none", undefined, [], "peak is missing"],
    ["no drawing", { from: " " }, [], "from"],
    ["the seconds are reversed", { time: [2, 1] }, [], "time"],
    ["the seconds are negative", { time: [-1, 1] }, [], "time"],
    ["a range is missing", { left: { spread: [0, 9] } }, [], "left.lift"],
    [
      "a range is reversed",
      { right: { ...wide, lift: [9, 1] } },
      [],
      "right.lift",
    ],
    [
      "a range is a text",
      { left: { ...wide, spread: ["1", "2"] } },
      [],
      "left.spread",
    ],
    ["no reach", { reach: undefined }, [], "reach is missing"],
    ["an unknown hand", { reach: [{ ...hand, hand: "both" }] }, [], "reach[0]"],
    ["no bone", { reach: [{ ...hand, to: "" }] }, [], "reach[0]"],
    ["no range", { reach: [{ ...hand, range: [1] }] }, [], "reach[0]"],
    ["a touch without reach", {}, ["Hand:right@Index"], "right hand"],
    [
      "a touch of the other hand",
      { reach: [hand] },
      ["Hand:left"],
      "left hand",
    ],
    ["a touch of any hand", {}, ["Hand"], "hand that touches"],
  ])("%s", (_, more, hands, reason) => {
    const got = misshapen(more && ({ ...peak, ...more } as Peak), hands);
    expect(got).toHaveLength(1);
    expect(got[0]).toContain(reason);
  });

  test("says nothing when it is written correctly", () => {
    expect(misshapen(peak, [])).toEqual([]);
    const reach = [hand] as Peak["reach"];
    expect(misshapen({ ...peak, reach }, ["Hand:right@Index", "Hand"])).toEqual(
      [],
    );
  });
});
