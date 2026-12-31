import { expect, test } from "vitest";
import { named } from "./named.ts";

test("marks a draft that has the same name as a real file", () => {
  expect(
    named([
      ".tmp/motions/nod.vrma",
      ".tmp/motions/squat.vrma",
      "motions/nod.vrma",
      "characters/a/dist/a.vrm",
    ]).map(({ name }) => name),
  ).toEqual(["nod@tmp", "squat", "nod", "a"]);
});
