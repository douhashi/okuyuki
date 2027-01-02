import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { describe, expect, onTestFinished, test } from "vitest";
import { wearing } from "../model/fixture.ts";
import { writeGlb } from "../model/glb.ts";
import { standing } from "./gentle.ts";
import type { Peak } from "./peak.ts";
import { modelOf, restOf, SHARED_BODY } from "./rest.ts";
import { mismatches, outOfManner, outOfTouch, type Review } from "./review.ts";
import { bake } from "./timeline.ts";
import { type Contact, distance } from "./touch.ts";
import { writeVrma } from "./vrma.ts";

/** A peak that any pose can pass. */
const arm: Peak["left"] = { lift: [0, 180], spread: [-90, 90] };
const peak: Peak = {
  from: "gestures.png, frame 1",
  time: [1.4, 2.6],
  left: arm,
  right: arm,
  reach: [{ hand: "right", to: "head", range: [0, 1000] }],
};

describe("finds what does not match", () => {
  const face = { expression: "happy", exprWeight: 50 };
  const motion = { id: "own-wave", ...face, blink: "auto" as const };
  const good: Review = {
    manner: { tilt: [0, 1] },
    roles: {
      Greeting: {
        use: "custom",
        why: "this person does not keep the hands close",
        peak,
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

  test("asks for the peak only when the motion is custom", () => {
    const shared = { ...motion, id: "greeting-wave" };
    const note = { use: "shared", peak: undefined };
    expect(check(role(note), { Greeting: shared })).toBe("");
    const idle = { use: "custom" as const, why: "stands differently" };
    const roles = { ...good.roles, idle };
    expect(
      mismatches(
        { Greeting: face },
        { idle: motion, motions: { Greeting: motion } },
        { ...good, roles },
      ).join(),
    ).toMatch(/^idle: peak is missing/);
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
    [
      "a custom motion has no peak",
      check(role({ peak: undefined })),
      "Greeting: peak is missing",
    ],
    [
      "the hand that touches is not in the peak",
      check(role({ touch: [touch], peak: { ...peak, reach: [] } })),
      "Greeting: reach in peak does not have the right hand",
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

describe("checks the pose at the peak of a custom motion", () => {
  const rest = restOf(modelOf(SHARED_BODY));
  /** The right hand comes up beside the chin, and stays there from 1 to 3 seconds. */
  const thinking = standing(SHARED_BODY)("Own Think", 4.5, [
    [
      1,
      {
        right: {
          at: [-0.06, 0.12, 0.16],
          fingers: [0.3, 0.9, 0.1],
          palm: [0.5, 0, -0.8],
          elbow: [-0.6, -1, 0],
        },
      },
    ],
    [3, {}],
    [
      3.7,
      {
        right: {
          at: [-0.1, -0.12, 0.25],
          fingers: [0.7, 0.2, 0.6],
          palm: [0.3, -0.4, -0.8],
        },
      },
    ],
  ]);

  /** The result of review.ts in a project where the only motion is the one above, with this peak in the record. */
  function reviewed(peak?: Peak) {
    const project = mkdtempSync(join(tmpdir(), "review-"));
    onTestFinished(() => rmSync(project, { recursive: true }));
    const write = (path: string, data: string | Uint8Array) => {
      const file = join(project, path);
      mkdirSync(dirname(file), { recursive: true });
      writeFileSync(file, data);
    };
    const own = "characters/someone";
    write(`${own}/dist/someone.vrm`, writeGlb(wearing([]), []));
    write(
      "motions/own-think.vrma",
      writeVrma("Own Think", bake(rest, thinking)),
    );
    write("characters/characters.json", "[]");
    write(
      "docs/business/someone.md",
      "## Motions\n\n| `Thinking` | a hand beside the chin | none |\n",
    );
    const motion = { id: "own-think", expression: "", exprWeight: 0 };
    write(
      `${own}/motions.json`,
      JSON.stringify({ motions: { Thinking: { ...motion, blink: "auto" } } }),
    );
    const note = { use: "custom", why: "thinks with one hand", peak };
    write(
      `${own}/motions-review.json`,
      JSON.stringify({ manner: { tilt: [0, 90] }, roles: { Thinking: note } }),
    );
    const { status, stdout, stderr } = spawnSync(
      process.execPath,
      [join(import.meta.dirname, "review.ts"), "someone"],
      { env: { ...process.env, NINGYO_PROJECT: project }, encoding: "utf8" },
    );
    const bad = stdout
      .split("\n")
      .filter((line) => line.startsWith("✗ Thinking"));
    return { status, out: stdout + stderr, bad };
  }

  /** Decided around the pose above: the right elbow is low and a little open, and the hand is close to the face. */
  const drawn: Peak = {
    ...peak,
    left: { lift: [5, 30], spread: [0, 25] },
    right: { lift: [25, 45], spread: [5, 25] },
    reach: [{ hand: "right", to: "head", range: [180, 240] }],
  };

  test("passes inside the ranges, and prints the values and the ranges", () => {
    const { status, out, bad } = reviewed(drawn);
    expect(status, out).toBe(0);
    expect(bad).toEqual([]);
    expect(out).toMatch(
      /^Thinking, peak: right hand to head at \d\.\d\d s: 2\d\d\.\d mm \(180 to 240\)$/m,
    );
  });

  test.each<[string, Partial<Peak>, RegExp]>([
    [
      "height of an elbow",
      { right: { ...drawn.right, lift: [60, 80] } },
      /^✗ Thinking: right elbow height at (\S+) s: 3\d\.\d degrees \(make it 60 to 80\)$/,
    ],
    [
      "opening of an elbow",
      { right: { ...drawn.right, spread: [-20, 0] } },
      /^✗ Thinking: right elbow opening at (\S+) s: 1\d\.\d degrees \(make it -20 to 0\)$/,
    ],
    [
      "distance of a hand",
      { reach: [{ hand: "right", to: "head", range: [60, 120] }] },
      /^✗ Thinking: right hand to head at (\S+) s: 2\d\d\.\d mm \(make it 60 to 120\)$/,
    ],
  ])("fails when only the %s is outside", (_, more, reason) => {
    const { status, out, bad } = reviewed({ ...drawn, ...more });
    expect(status, out).toBe(1);
    expect(bad).toHaveLength(1);
    const time = Number(bad[0].match(reason)?.[1]);
    expect(time, bad[0]).toBeGreaterThanOrEqual(drawn.time[0]);
    expect(time).toBeLessThanOrEqual(drawn.time[1]);
  });

  test("fails without a peak", () => {
    const { status, out, bad } = reviewed();
    expect(status, out).toBe(1);
    expect(bad).toHaveLength(1);
    expect(bad[0]).toContain("Thinking: peak is missing");
  });
});
