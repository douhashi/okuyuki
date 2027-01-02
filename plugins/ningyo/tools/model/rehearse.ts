// Moves a VRM without drawing it, and gets the positions of the bones and the swinging parts. Loading and calculation are left to three-vrm, the same library as in the consuming app and the viewer.
import { readFileSync } from "node:fs";
import { type VRM, VRMLoaderPlugin } from "@pixiv/three-vrm";
import {
  createVRMAnimationClip,
  type VRMAnimation,
  VRMAnimationLoaderPlugin,
} from "@pixiv/three-vrm-animation";
import { AnimationMixer, type Object3D } from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { type Gltf, writeGlb } from "./glb.ts";

/** The time step for calculating the swinging parts (seconds). */
const STEP = 1 / 60;

/** Read only the bones and the swinging parts. Textures and surfaces cannot be read without a DOM, so they are left out. node gives the bone for a node number of the file. Do not search for a bone by its name, because the loader changes names that have spaces or dots, or that are used twice. */
export async function loadBones(
  json: Gltf,
): Promise<{ vrm: VRM; node: (index: number) => Object3D }> {
  const { VRMC_vrm, VRMC_springBone } = json.extensions;
  const bones = writeGlb(
    {
      asset: { version: "2.0" },
      scene: 0,
      scenes: (json as unknown as { scenes: object[] }).scenes,
      nodes: json.nodes.map(({ mesh: _, skin: __, ...node }) => node),
      extensionsUsed: [
        "VRMC_vrm",
        "VRMC_springBone",
        "VRMC_node_constraint", // helper bones that share the twist of the forearm
      ],
      extensions: {
        VRMC_vrm: {
          specVersion: VRMC_vrm.specVersion,
          meta: VRMC_vrm.meta,
          humanoid: VRMC_vrm.humanoid,
        },
        VRMC_springBone,
      },
    },
    [],
  );
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMLoaderPlugin(parser));
  const { userData, parser } = await loader.parseAsync(
    bones.buffer as ArrayBuffer,
    "",
  );
  const vrm: VRM = userData.vrm;
  const nodes: Object3D[] = await parser.getDependencies("node");
  const moving = new Set<Object3D>();
  vrm.scene.traverse((o) => moving.add(o));
  return {
    vrm,
    node: (index) => {
      const found = nodes[index];
      if (!moving.has(found))
        throw new Error(
          `node ${index} "${json.nodes[index]?.name}" is not in the scene of the VRM, so its position during a motion is unknown`,
        );
      return found;
    },
  };
}

/** A motion file, or its contents before it is written. */
const bytes = (vrma: string | Uint8Array) =>
  (typeof vrma === "string" ? new Uint8Array(readFileSync(vrma)) : vrma)
    .buffer as ArrayBuffer;

/** The length of a motion (seconds). The accessor of the times always has max. */
export function duration(vrma: string | Uint8Array) {
  const file = new Uint8Array(bytes(vrma));
  const { accessors, animations } = JSON.parse(
    new TextDecoder().decode(
      file.subarray(20, 20 + new DataView(file.buffer).getUint32(12, true)),
    ),
  );
  return Math.max(
    ...animations[0].samplers.map(
      (s: { input: number }) => accessors[s.input].max[0],
    ),
  );
}

/** Play a motion once from the start and call each for every frame. The swinging parts start from the first pose of the motion. */
export async function rehearse(
  vrm: VRM,
  vrma: string | Uint8Array,
  each: (time: number) => void,
) {
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMAnimationLoaderPlugin(parser));
  const animation: VRMAnimation = (await loader.parseAsync(bytes(vrma), ""))
    .userData.vrmAnimations[0];
  const clip = createVRMAnimationClip(animation, vrm);
  const mixer = new AnimationMixer(vrm.scene);
  vrm.humanoid.resetNormalizedPose();
  mixer.clipAction(clip).play();
  mixer.update(0);
  vrm.humanoid.update();
  vrm.scene.updateMatrixWorld(true);
  vrm.springBoneManager?.reset();
  for (let i = 1; i * STEP < clip.duration; i++) {
    mixer.update(STEP);
    vrm.update(STEP);
    each(i * STEP);
  }
  mixer.stopAllAction();
}
