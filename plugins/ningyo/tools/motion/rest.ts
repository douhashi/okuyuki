// Reads the positions of the bones in the T-pose of a VRM, and their parents among the common bones.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { Vector3 } from "three";
import { readGlb } from "../model/glb.ts";
import { PROJECT } from "../places.ts";
import type { Rest } from "./rig.ts";

/** The bone lengths for the shared motions. They are fixed separately from the models to deliver, so that rebuilding a model does not change the motions that other models use. */
export const SHARED_BODY = "shared";

/** The path of the file to read the bone lengths from. id is the name of a folder in characters/ (a finished model) or SHARED_BODY. */
export const modelOf = (id: string) =>
  id === SHARED_BODY
    ? resolve(import.meta.dirname, "shared-rest.json")
    : resolve(PROJECT, `characters/${id}/dist/${id}.vrm`);

export function restOf(path: string): Rest {
  if (path.endsWith(".json"))
    return new Map(
      Object.entries(
        JSON.parse(readFileSync(path, "utf8")) as Record<
          VRMHumanBoneName,
          { at: [number, number, number]; parent: VRMHumanBoneName | null }
        >,
      ).map(([bone, { at, parent }]) => [
        bone as VRMHumanBoneName,
        { position: new Vector3(...at), parent },
      ]),
    );
  const { json } = readGlb(path);
  const bones = json.extensions.VRMC_vrm.humanoid.humanBones as Record<
    string,
    { node: number }
  >;
  const human = new Map(
    Object.entries(bones).map(([b, { node }]) => [node, b]),
  );
  const rest: Rest = new Map();
  const visit = (
    node: number,
    parent: VRMHumanBoneName | null,
    origin: Vector3,
  ) => {
    const { translation = [0, 0, 0], children = [] } = json.nodes[node];
    const position = new Vector3().fromArray(translation).add(origin);
    const bone = (human.get(node) ?? null) as VRMHumanBoneName | null;
    // VRMA cannot hold the movement of the eyes, so leave them out
    if (bone && !bone.endsWith("Eye")) rest.set(bone, { position, parent });
    for (const c of children) visit(c, bone ?? parent, position);
  };
  visit(bones.hips.node, null, new Vector3());
  return rest;
}
