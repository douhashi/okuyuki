import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { MathUtils, Quaternion, Vector3 } from "three";
import { expect, test } from "vitest";
import { modelOf, restOf, SHARED_BODY } from "../motion/rest.ts";
import { writeVrma } from "../motion/vrma.ts";
import type { Gltf } from "./glb.ts";
import { hem, legsOutside } from "./skirt.ts";

const rest = restOf(modelOf(SHARED_BODY));
/** The names of the springs of a ring, in the order around the hem. */
const ring = (name: string, count = 16) =>
  Array.from({ length: count }, (_, k) => `${name}${k}`);

/** A VRM with only the bones of the shared body, and one spring from the hips to the hem for each name. Its hem is a circle of radius 0.2 m at the middle of the thighs. */
function wearing(springs: (string | undefined)[]): Gltf {
  const bones = [...rest.keys()];
  const nodes = [...rest].map(([name, { position, parent }]) => ({
    name: name as string,
    translation: position
      .clone()
      .sub((parent && rest.get(parent)?.position) || new Vector3())
      .toArray() as number[],
    children: bones.flatMap((b, i) =>
      rest.get(b)?.parent === name ? [i] : [],
    ),
  }));
  const chains = springs.map((name, k) => {
    const turn = (2 * Math.PI * k) / springs.length;
    const [x, z] = [0.2 * Math.sin(turn), 0.2 * Math.cos(turn)];
    const node = nodes.length;
    nodes[bones.indexOf("hips")].children.push(node);
    nodes.push(
      { name: `top${k}`, translation: [x, 0, z], children: [node + 1] },
      { name: `hem${k}`, translation: [0, -0.2, 0], children: [] },
    );
    const joints = [node, node + 1].map((node) => ({
      node,
      stiffness: 4,
      dragForce: 0.5,
    }));
    return { name, joints };
  });
  return {
    scenes: [{ nodes: [bones.indexOf("hips")] }],
    nodes,
    extensions: {
      VRMC_vrm: {
        specVersion: "1.0",
        meta: { licenseUrl: "https://vrm.dev/licenses/1.0/" },
        humanoid: {
          humanBones: Object.fromEntries(bones.map((b, node) => [b, { node }])),
        },
      },
      VRMC_springBone: { specVersion: "1.0", springs: chains },
    },
  } as unknown as Gltf;
}

/** A motion that keeps one leg raised sideways by this angle (degrees) for 1 second. */
function raised(side: "left" | "right", angle: number) {
  const turn = new Quaternion().setFromAxisAngle(
    new Vector3(0, 0, side === "left" ? 1 : -1),
    MathUtils.degToRad(angle),
  );
  const times = Float32Array.from([0, 1]);
  const twice = (values: number[]) => Float32Array.from([...values, ...values]);
  return writeVrma("raised", {
    duration: 1,
    rest,
    rotations: new Map([
      [
        `${side}UpperLeg` as VRMHumanBoneName,
        { times, values: twice(turn.toArray()) },
      ],
    ]),
    hips: {
      times,
      values: twice(rest.get("hips")?.position.toArray() as number[]),
    },
  });
}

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
