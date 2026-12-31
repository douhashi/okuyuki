import { describe, expect, test } from "vitest";
import { mismatches, outOfManner, outOfTouch, type Review } from "./review.ts";
import { type Contact, distance } from "./touch.ts";

describe("finds what does not match", () => {
  const face = { expression: "happy", exprWeight: 50 };
  const motion = { id: "own-wave", ...face, blink: "auto" as const };
  const good: Review = {
    manner: { tilt: [0, 1] },
    roles: {
      Greeting: {
        use: "custom",
        why: "this person does not keep the hands close",
      },
    },
  };
  const touch: Contact = {
    hand: "Hand:right@Index",
    on: "Skin",
    time: [1, 2],
    gap: 2,
    sink: 1,
    past: { bone: "neck", least: 10 },
  };
  const check = (
    review: Review = good,
    motions: Record<string, typeof motion> = { Greeting: motion },
  ) => mismatches({ Greeting: face }, { motions }, review).join();
  const role = (more: object): Review => ({
    ...good,
    roles: { Greeting: { ...good.roles.Greeting, ...more } },
  });

  test("prints nothing when everything matches", () => {
    expect(check()).toBe("");
  });

  test.each<[string, string, string]>([
    ["a role is missing", check(good, {}), "not in motions.json"],
    [
      "the strength differs",
      check(good, { Greeting: { ...motion, exprWeight: 60 } }),
      "the character profile has happy 50%",
    ],
    [
      "there is no decision",
      check({ ...good, roles: {} }),
      "the record does not say",
    ],
    ["the reason is empty", check(role({ why: " " })), "has no reason"],
    [
      "the decision differs from the motion",
      check(role({ use: "shared" })),
      "is a custom motion",
    ],
    [
      "the ranges of the character are empty",
      check({ ...good, manner: {} }),
      "are empty",
    ],
    [
      "the ends of a range are reversed",
      check(role({ manner: { tilt: [2, 1] } })),
      "tilt",
    ],
    [
      "the seconds of the contact are reversed",
      check(role({ touch: [{ ...touch, time: [2, 1] }] })),
      "touch",
    ],
    [
      "the limit of a contact is missing",
      check(role({ touch: [{ ...touch, gap: undefined }] })),
      "touch",
    ],
  ])("%s", (_, got, reason) => {
    expect(got).toContain(reason);
  });

  test("reports the values outside the ranges of the character", () => {
    const got = {
      rise: 0.5,
      hold: 1,
      moves: 2,
      tilt: 4,
      shoulders: 0,
      hands: 45,
      apart: 45,
      knees: 20,
    };
    expect(outOfManner(got, { rise: [0.3, 0.7] })).toEqual([]);
    expect(outOfManner(got, good.manner).join()).toContain("4.00");
  });

  test("reports the values where a hand is apart, sinks in or does not reach", () => {
    const got = { gap: 1, sink: 0, past: 12, at: { gap: 1, sink: 1, past: 1 } };
    expect(outOfTouch(touch, got)).toEqual([]);
    expect(outOfTouch(touch, { ...got, gap: 6.6 }).join()).toContain(
      "6.6mm apart",
    );
    expect(outOfTouch(touch, { ...got, sink: 3 }).join()).toContain(
      "3.0mm inside the surface",
    );
    expect(outOfTouch(touch, { ...got, past: -24 }).join()).toContain(
      "-24.0mm",
    );
  });

  test("measures the shortest distance between surfaces from the side with coarse vertices too", () => {
    const face = (z: number, size: number) =>
      new Float32Array([-size, -size, z, size, -size, z, 0, size, z]);
    expect(distance(face(0, 1), face(0.003, 0.01))).toBeCloseTo(0.003);
    expect(distance(face(0.003, 0.01), face(0, 1))).toBeCloseTo(0.003);
  });
});
