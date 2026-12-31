// Writes the motion of the common VRM bones as VRMA (VRM Animation 1.0, glTF binary).
// Specification: https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_vrm_animation-1.0/README.md
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { writeGlb } from "../model/glb.ts";
import { PROJECT } from "../places.ts";
import type { Rest } from "./rig.ts";

const FLOAT = 5126;

/** Times (seconds) and the values at each of those times. */
interface Track {
  times: Float32Array;
  values: Float32Array;
}
/** The motion of the common VRM bones. Rotations are differences from the T-pose, and lengths are in m. */
export interface HumanoidMotion {
  duration: number;
  /** The positions (the origin is at the feet) and the parents of the bones in the T-pose. */
  rest: Rest;
  rotations: Map<VRMHumanBoneName, Track>;
  hips: Track;
}

/** The name of the project, to put in generator of the written file. tools/sculpt/terms.py reads the same field. */
function generator(): string {
  const path = join(PROJECT, "characters/vrm-meta.json");
  if (!existsSync(path)) return "ningyo";
  const { generator: name = "ningyo" } = JSON.parse(readFileSync(path, "utf8"));
  if (typeof name !== "string" || !name.trim())
    throw new Error(
      `${path}: generator ${JSON.stringify(name)} cannot be used. Make it a non-empty string, or remove the field`,
    );
  return name;
}

export function writeVrma(name: string, motion: HumanoidMotion): Uint8Array {
  const chunks: Float32Array[] = [];
  const bufferViews: object[] = [];
  const accessors: object[] = [];
  let offset = 0;
  const accessor = (data: Float32Array, type: "SCALAR" | "VEC3" | "VEC4") => {
    const size = { SCALAR: 1, VEC3: 3, VEC4: 4 }[type];
    bufferViews.push({
      buffer: 0,
      byteOffset: offset,
      byteLength: data.byteLength,
    });
    accessors.push({
      bufferView: bufferViews.length - 1,
      componentType: FLOAT,
      count: data.length / size,
      type,
      // The specification requires min and max for the accessor of the times
      ...(type === "SCALAR" && {
        min: [data[0]],
        max: [data[data.length - 1]],
      }),
    });
    chunks.push(data);
    offset += data.byteLength;
    return accessors.length - 1;
  };

  const bones = [...motion.rest.keys()];
  const indexOf = (bone: VRMHumanBoneName) => bones.indexOf(bone);
  const nodes = [...motion.rest].map(([bone, { position, parent }]) => {
    const origin = parent ? motion.rest.get(parent)?.position : undefined;
    const local = origin ? position.clone().sub(origin) : position;
    const children = bones.flatMap((b, i) =>
      motion.rest.get(b)?.parent === bone ? [i] : [],
    );
    return {
      name: bone,
      translation: local.toArray(),
      ...(children.length && { children }),
    };
  });

  const samplers: object[] = [];
  const channels: object[] = [];
  const animate = (
    bone: VRMHumanBoneName,
    path: "rotation" | "translation",
    track: Track,
  ) => {
    samplers.push({
      input: accessor(track.times, "SCALAR"),
      output: accessor(track.values, path === "rotation" ? "VEC4" : "VEC3"),
      interpolation: "LINEAR",
    });
    channels.push({
      sampler: samplers.length - 1,
      target: { node: indexOf(bone), path },
    });
  };
  for (const [bone, track] of motion.rotations)
    if (indexOf(bone) >= 0) animate(bone, "rotation", track);
  animate("hips", "translation", motion.hips);

  const gltf = {
    asset: { version: "2.0", generator: generator() },
    scene: 0,
    scenes: [{ nodes: [indexOf("hips")] }],
    nodes,
    animations: [{ name, samplers, channels }],
    accessors,
    bufferViews,
    buffers: [{ byteLength: offset }],
    extensionsUsed: ["VRMC_vrm_animation"],
    extensions: {
      VRMC_vrm_animation: {
        specVersion: "1.0",
        humanoid: {
          humanBones: Object.fromEntries(
            bones.map((bone, node) => [bone, { node }]),
          ),
        },
      },
    },
  };
  return writeGlb(gltf, chunks);
}
