// How far the eyes are open, seen from the front.
import type { readGlb } from "./glb.ts";

/** Seen from the front, the ratio of the iris vertices that the other surfaces of the face do not hide, for each eye. */
export function openness(
  { json, accessor }: Pick<ReturnType<typeof readGlb>, "json" | "accessor">,
  expression?: string,
) {
  const face =
    json.meshes[json.nodes.find((n) => n.name === "Face")?.mesh ?? -1];
  const bind =
    expression &&
    json.extensions.VRMC_vrm.expressions.preset[expression].morphTargetBinds[0];
  const isIris = (p: { material: number }) =>
    json.materials[p.material].name === "Eye";
  const irises = json.meshes
    .flatMap((m) => m.primitives)
    .filter(isIris)
    .map((p) => accessor(p.attributes.POSITION));
  const low = [Number.POSITIVE_INFINITY, Number.POSITIVE_INFINITY];
  const high = low.map((v) => -v);
  for (const p of irises)
    for (let i = 0; i < p.length; i += 3)
      for (const k of [0, 1]) {
        low[k] = Math.min(low[k], p[i + k]);
        high[k] = Math.max(high[k], p[i + k]);
      }
  // The vertices of an iris are exactly on its own surface, so rounding alone would decide whether it hides them
  const covers = face.primitives
    .filter((p) => !isIris(p))
    .map((p) => {
      const points = Float32Array.from(accessor(p.attributes.POSITION));
      const move = bind && p.targets?.[bind.index].POSITION;
      if (move !== undefined)
        accessor(move).forEach((d, i) => {
          points[i] += d;
        });
      // Keep only the triangles in front of the irises. Checking all triangles of the face is slow, because it repeats for every point
      const index = accessor(p.indices);
      const near: number[] = [];
      for (let i = 0; i < index.length; i += 3) {
        const corners = [index[i], index[i + 1], index[i + 2]];
        const over = [0, 1].every((k) => {
          const at = corners.map((c) => points[c * 3 + k]);
          return Math.max(...at) >= low[k] && Math.min(...at) <= high[k];
        });
        if (over) near.push(...corners);
      }
      return { points, index: near };
    });
  const covered = (x: number, y: number, z: number) =>
    covers.some(({ points, index }) => {
      for (let i = 0; i < index.length; i += 3) {
        const [a, b, c] = [index[i] * 3, index[i + 1] * 3, index[i + 2] * 3];
        const side = (p: number, q: number) =>
          (points[q] - points[p]) * (y - points[p + 1]) -
          (points[q + 1] - points[p + 1]) * (x - points[p]);
        const [u, v, w] = [side(b, c), side(c, a), side(a, b)];
        const area = u + v + w;
        // Count only the triangles that face the front
        if (
          area > 0 &&
          Math.min(u, v, w) >= 0 &&
          (u * points[a + 2] + v * points[b + 2] + w * points[c + 2]) / area > z
        )
          return true;
      }
      return false;
    });
  const open = { left: 0, right: 0 };
  const all = { left: 0, right: 0 };
  for (const p of irises)
    for (let i = 0; i < p.length; i += 3) {
      const eye = p[i] > 0 ? "left" : "right";
      all[eye]++;
      if (!covered(p[i], p[i + 1], p[i + 2])) open[eye]++;
    }
  for (const eye of ["left", "right"] as const)
    if (!all[eye])
      throw new Error(
        `the ${eye} eye has no iris: no vertices of the material "Eye" are on its side (${eye === "left" ? "x > 0" : "x <= 0"})`,
      );
  return { left: open.left / all.left, right: open.right / all.right };
}
