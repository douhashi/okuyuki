// How deep the joints of a swinging part go into colliders during a motion, and how far its tip stays in front of the chest.
import { Line3, type Object3D, Vector3 } from "three";
import type { Gltf } from "./glb.ts";
import { loadBones, rehearse } from "./rehearse.ts";

/** Play a motion once and measure the swinging part spring against the collider group. vrma: a motion file, or its contents. Returns the number of frames, the deepest place (m, negative: outside the colliders) with its time and joint, and the smallest distance of the tip in front of the chest (m). */
export async function clearance(
  json: Gltf,
  spring: string,
  group: string,
  vrma: string | Uint8Array,
) {
  const { vrm, node } = await loadBones(json);
  const { springs, colliders, colliderGroups } =
    json.extensions.VRMC_springBone;
  const chain = springs.find((s: { name: string }) => s.name === spring);
  const touched = chain.colliderGroups
    .map((i: number) => colliderGroups[i])
    .find((g: { name: string }) => g.name === group);
  const shapes = touched.colliders.map((i: number) => {
    const { sphere, capsule } = colliders[i].shape;
    const shape = capsule ?? sphere;
    return {
      bone: node(colliders[i].node),
      from: new Vector3().fromArray(shape.offset),
      to: new Vector3().fromArray(shape.tail ?? shape.offset),
      radius: shape.radius,
    };
  });
  const tips: { bone: Object3D; name: string }[] = chain.joints
    .slice(1)
    .map((j: { node: number }) => ({
      bone: node(j.node),
      name: json.nodes[j.node].name,
    }));
  const last = tips[tips.length - 1].bone;
  const tip = new Vector3();
  const near = new Vector3();
  const line = new Line3();
  const chest = vrm.humanoid.getRawBoneNode("upperChest") as Object3D;
  let frames = 0;
  let front = Number.POSITIVE_INFINITY;
  let worst = { depth: Number.NEGATIVE_INFINITY, time: 0, tip: "" };
  await rehearse(vrm, vrma, (time) => {
    frames += 1;
    vrm.scene.updateMatrixWorld(true);
    tip.setFromMatrixPosition(last.matrixWorld);
    front = Math.min(front, chest.worldToLocal(tip).z);
    for (const { bone, from, to, radius } of shapes) {
      line.start.copy(from).applyMatrix4(bone.matrixWorld);
      line.end.copy(to).applyMatrix4(bone.matrixWorld);
      for (const t of tips) {
        tip.setFromMatrixPosition(t.bone.matrixWorld);
        if (line.distanceSq()) line.closestPointToPoint(tip, true, near);
        else near.copy(line.start);
        const depth = radius - near.distanceTo(tip);
        if (depth > worst.depth) worst = { depth, time, tip: t.name };
      }
    }
  });
  return { frames, worst, front };
}
