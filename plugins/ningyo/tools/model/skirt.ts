// The ring of swinging parts around the hem of a cloth that hangs from the hips, and whether the legs stay inside it.
import { Vector3 } from "three";
import type { Gltf } from "./glb.ts";
import { loadBones, rehearse } from "./rehearse.ts";

/** Whether a point is inside a polygon (looking from above, at x and z). */
function within(p: Vector3, ring: Vector3[]) {
  let inside = false;
  ring.forEach((a, i) => {
    const b = ring[(i + 1) % ring.length];
    if (
      a.z > p.z !== b.z > p.z &&
      p.x < ((b.x - a.x) * (p.z - a.z)) / (b.z - a.z) + a.x
    )
      inside = !inside;
  });
  return inside;
}

/** The hem bones of the swinging cloth, in the order of its springs. Without enough springs for a ring, every leg would count as outside, so it stops and shows the names. */
export function hem(json: Gltf, skirt: string): number[] {
  const springs: { name?: string; joints: { node: number }[] }[] =
    json.extensions.VRMC_springBone?.springs ?? [];
  const ring = springs.filter((s) => s.name?.replace(/\d+$/, "") === skirt);
  if (ring.length < 3) {
    const names = springs.flatMap((s) => (s.name ? [`"${s.name}"`] : []));
    throw new Error(
      `skirt: "${skirt}" needs at least 3 springs named "${skirt}" and a number ("${skirt}0", "${skirt}1", …), in the order around the hem, but there are ${ring.length}. The names of the springs in the VRM: ${names.join(", ") || "none"}`,
    );
  }
  return ring.map((s) => s.joints[s.joints.length - 1].node);
}

/** How many times a leg is outside the ring of the hem during a motion, counted for each leg and frame. vrma: a motion file, or its contents. */
export async function legsOutside(
  json: Gltf,
  skirt: string,
  vrma: string | Uint8Array,
) {
  const tips = hem(json, skirt);
  const vrm = await loadBones(json);
  const at = (node: number) =>
    vrm.scene
      .getObjectByName(json.nodes[node].name)
      ?.getWorldPosition(new Vector3()) ?? new Vector3();
  const bone = (b: string): Vector3 =>
    at(json.extensions.VRMC_vrm.humanoid.humanBones[b].node);
  let out = 0;
  await rehearse(vrm, vrma, (time) => {
    // At the start of a motion, the swinging parts still have the shape of only moving together with the bones. Wait until they hang and settle
    if (time < 0.5) return;
    const ring = tips.map(at);
    const y = ring.reduce((n, p) => n + p.y, 0) / ring.length;
    for (const side of ["left", "right"]) {
      // Where the leg is at the height of the hem. Look at the thigh if the hem is above the knee, and at the shin if it is below
      const knee = bone(`${side}LowerLeg`);
      const [top, low] =
        y > knee.y
          ? [bone(`${side}UpperLeg`), knee]
          : [knee, bone(`${side}Foot`)];
      const t = (top.y - y) / (top.y - low.y);
      const leg = top.lerp(low, Math.min(1, Math.max(0, t)));
      if (!within(leg, ring)) out += 1;
    }
  });
  return out;
}
