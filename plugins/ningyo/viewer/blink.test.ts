import { expect, test } from "vitest";
import { nextBlink } from "./blink.ts";

test("closes and opens after the interval, and ends when fully open", () => {
  expect(nextBlink(1.9, 2)).toEqual({ weight: 0, done: false });
  expect(nextBlink(2.1, 2).weight).toBeCloseTo(1, 5);
  expect(nextBlink(2.3, 2)).toEqual({ weight: 0, done: true });
});
