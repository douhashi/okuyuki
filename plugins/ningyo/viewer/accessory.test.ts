import { expect, test } from "vitest";
import { accessoryName } from "./accessory.ts";

test("shows the name of an accessory without the start of its node name", () => {
  expect(accessoryName("AccessoryRibbon")).toBe("Ribbon");
  expect(accessoryName("BodyMesh")).toBeUndefined();
});
