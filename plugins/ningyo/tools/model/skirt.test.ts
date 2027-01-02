import { Vector3 } from "three";
import { expect, test } from "vitest";
import { NAMINGS, positions, raised, ring, wearing } from "./fixture.ts";
import { loadBones } from "./rehearse.ts";
import { hem, legsOutside } from "./skirt.ts";

test("legs that stay inside the ring of the hem are not counted", async () => {
  const json = wearing(ring("Hem"));
  expect(await legsOutside(json, "Hem", raised("left", 0))).toBe(0);
  expect(await legsOutside(json, "Hem", raised("left", 15))).toBe(0);
});

test.each(["left", "right"] as const)(
  "a %s leg that goes outside the ring of the hem is counted",
  async (side) => {
    const json = wearing(ring("Hem"));
    expect(await legsOutside(json, "Hem", raised(side, 60))).toBeGreaterThan(0);
  },
);

test("the ring has only the springs with the given name and a number, in their order", () => {
  const json = wearing(["Tail", ...ring("Hem", 3), "HemFront", undefined]);
  const names = hem(json, "Hem").map((node) => json.nodes[node].name);
  expect(names).toEqual(["hem1", "hem2", "hem3"]);
});

test.each([
  ["other names", ["HemFront", "HemBack", undefined], '"HemFront", "HemBack"'],
  ["too few springs", ["Hem0", "Hem1", "Tail"], '"Hem0", "Hem1", "Tail"'],
  ["no springs", [], "none"],
])(
  "with %s, it fails and shows the name it looked for and the names in the VRM",
  async (_, springs, found) => {
    const json = wearing(springs);
    const why = `"Hem" and a number ("Hem0", "Hem1", …)`;
    expect(() => hem(json, "Hem")).toThrow(why);
    expect(() => hem(json, "Hem")).toThrow(`in the VRM: ${found}`);
    await expect(legsOutside(json, "Hem", raised("left", 0))).rejects.toThrow(
      why,
    );
  },
);

test("a VRM without swinging parts fails in the same way", () => {
  const json = wearing([]);
  json.extensions.VRMC_springBone = undefined;
  expect(() => hem(json, "Hem")).toThrow("in the VRM: none");
});

test.each(NAMINGS)(
  "bones with %s in their names give the same count as plain names",
  async (_, naming) => {
    const json = wearing(ring("Hem"), { naming });
    expect(await legsOutside(json, "Hem", raised("left", 0))).toBe(0);
    const out = await legsOutside(json, "Hem", raised("left", 60));
    expect(out).toBeGreaterThan(0);
    expect(out).toBe(
      await legsOutside(wearing(ring("Hem")), "Hem", raised("left", 60)),
    );
  },
);

/** Put a node in another place than the first scene: in the second scene, or in no scene. */
function apart(
  json: ReturnType<typeof wearing>,
  node: number,
  second: boolean,
) {
  for (const n of json.nodes)
    n.children = n.children?.filter((child) => child !== node);
  if (second)
    (json as unknown as { scenes: object[] }).scenes.push({ nodes: [node] });
}

test.each([...NAMINGS, ["only one name", () => "bone"] as (typeof NAMINGS)[0]])(
  "with %s and two scenes, each number gives the bone of that number in the first scene",
  async (_, naming) => {
    const json = wearing(ring("Hem"), { naming });
    const all = positions(json);
    json.nodes.push({ name: naming("other", json.nodes.length) });
    apart(json, json.nodes.length - 1, true);
    const { vrm, node } = await loadBones(json);
    vrm.scene.updateMatrixWorld(true);
    for (const [i, at] of all.entries()) {
      const moved = new Vector3().setFromMatrixPosition(node(i).matrixWorld);
      expect(moved.distanceTo(at)).toBeLessThan(1e-6);
    }
  },
);

test.each([
  ["no scene", false],
  ["another scene", true],
])("a hem bone in %s stops the check and is named", async (_, second) => {
  const json = wearing(ring("Hem"));
  const [node] = hem(json, "Hem");
  apart(json, node, second);
  await expect(legsOutside(json, "Hem", raised("left", 0))).rejects.toThrow(
    `node ${node} "hem0" is not in the scene`,
  );
});
