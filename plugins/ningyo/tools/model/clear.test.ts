import { expect, test } from "vitest";
import { clearance } from "./clear.ts";
import { NAMINGS, raised, ring, THIGHS, wearing } from "./fixture.ts";

/** Measure the spring at the front of the hem while the left leg is raised. */
const front = (json: ReturnType<typeof wearing>) =>
  clearance(json, "Hem0", THIGHS, raised("left", 30));

test("the depth is measured from the surface of the nearest collider, and the distance from the chest", async () => {
  const {
    frames,
    worst,
    front: ahead,
  } = await front(wearing(ring("Hem"), { thighs: true }));
  expect(frames).toBe(59);
  expect(worst.tip).toBe("hem0");
  expect(worst.depth).toBeLessThan(0);
  expect(worst.depth).toBeGreaterThan(-0.2);
  expect(ahead).toBeGreaterThan(0.1);
  expect(ahead).toBeLessThan(0.3);
});

test.each(NAMINGS)(
  "swinging parts and colliders on bones with %s in their names give the same values as plain names",
  async (_, naming) => {
    const plain = wearing(ring("Hem"), { thighs: true });
    const json = wearing(ring("Hem"), { thighs: true, naming });
    const expected = await front(plain);
    const tip = json.nodes[plain.nodes.findIndex((n) => n.name === "hem0")];
    expect(await front(json)).toEqual({
      ...expected,
      worst: { ...expected.worst, tip: tip.name },
    });
  },
);

test("a collider on a bone outside the scene stops the check", async () => {
  const json = wearing(ring("Hem"), { thighs: true });
  const node = json.nodes.push({ name: "lost" }) - 1;
  json.extensions.VRMC_springBone.colliders[0].node = node;
  await expect(front(json)).rejects.toThrow(
    `node ${node} "lost" is not in the scene`,
  );
});
