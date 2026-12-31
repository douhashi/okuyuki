import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import {
  type VRMAnimation,
  VRMAnimationLoaderPlugin,
} from "@pixiv/three-vrm-animation";
import { Euler, Quaternion, Vector3 } from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { afterEach, describe, expect, onTestFinished, test, vi } from "vitest";
import { type HumanoidMotion, writeVrma } from "./vrma.ts";

/** Read back with the same reader as the viewer and the consuming app (three-vrm-animation). */
async function readBack(motion: HumanoidMotion): Promise<VRMAnimation> {
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMAnimationLoaderPlugin(parser));
  const file = writeVrma("test", motion);
  const gltf = await loader.parseAsync(file.buffer as ArrayBuffer, "");
  return gltf.userData.vrmAnimations[0];
}

test("reading back a written motion gives the same rotations, hip movement, length and hip height", async () => {
  const times = Float32Array.from([0, 0.5, 1]);
  const turns = (...list: [number, number, number][]) =>
    Float32Array.from(
      list.flatMap((e) =>
        new Quaternion().setFromEuler(new Euler(...e)).toArray(),
      ),
    );
  const rotations = new Map<VRMHumanBoneName, Float32Array>([
    ["hips", turns([0, 0, 0], [0.4, 0.5, 0], [0, 0, 0])],
    ["spine", turns([0, 0.3, 0], [0.2, 0, 0.6], [0, 0.3, 0])],
    ["leftUpperArm", turns([0, 0, -1.5], [1, 0.2, 0], [0, 0, -1.5])],
  ]);
  const hips = Float32Array.from([0, 1, 0, 0.02, 0.9, -0.01, 0, 1, 0]);
  const animation = await readBack({
    duration: 1,
    rest: new Map([
      ["hips", { position: new Vector3(0, 1, 0), parent: null }],
      ["spine", { position: new Vector3(0, 1.1, 0), parent: "hips" }],
      [
        "leftUpperArm",
        { position: new Vector3(0.15, 1.4, 0), parent: "spine" },
      ],
    ]),
    rotations: new Map(
      [...rotations].map(([bone, values]) => [bone, { times, values }]),
    ),
    hips: { times, values: hips },
  });

  const near = (values: Float32Array) =>
    Array.from(values, (v) => expect.closeTo(v, 5));
  expect(animation.duration).toBe(1);
  expect(animation.restHipsPosition.toArray()).toEqual([0, 1, 0]);
  const { rotation, translation } = animation.humanoidTracks;
  expect([...rotation.keys()].sort()).toEqual([...rotations.keys()].sort());
  for (const [bone, values] of rotations) {
    expect([...(rotation.get(bone)?.times ?? [])], bone).toEqual([...times]);
    expect([...(rotation.get(bone)?.values ?? [])], bone).toEqual(near(values));
  }
  expect([...(translation.get("hips")?.values ?? [])]).toEqual(near(hips));
});

describe("the name in generator", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  /** The generator when writing in a project whose shared settings contain settings. If settings is not given, no settings file is made. */
  async function generator(settings?: object) {
    const project = mkdtempSync(join(tmpdir(), "vrma-"));
    onTestFinished(() => rmSync(project, { recursive: true }));
    if (settings) {
      mkdirSync(join(project, "characters"));
      writeFileSync(
        join(project, "characters/vrm-meta.json"),
        JSON.stringify(settings),
      );
    }
    vi.stubEnv("NINGYO_PROJECT", project);
    vi.resetModules();
    const { writeVrma } = await import("./vrma.ts");
    const hips = {
      times: Float32Array.of(0),
      values: Float32Array.of(0, 1, 0),
    };
    const file = Buffer.from(
      writeVrma("test", {
        duration: 0,
        rest: new Map([
          ["hips", { position: new Vector3(0, 1, 0), parent: null }],
        ]),
        rotations: new Map(),
        hips,
      }),
    );
    const json = file.subarray(20, 20 + file.readUInt32LE(12)).toString();
    return JSON.parse(json).asset.generator;
  }

  test("ningyo when there are no settings", async () => {
    expect(await generator()).toBe("ningyo");
    expect(await generator({ authors: ["Zoë"] })).toBe("ningyo");
  });

  test("the name in the shared settings, if it is there", async () => {
    expect(await generator({ generator: "Café Studio" })).toBe("Café Studio");
  });

  test.each(["", " ", 1, null, ["Zoë"]])("stops with %j", async (value) => {
    await expect(generator({ generator: value })).rejects.toThrow("generator");
  });
});
