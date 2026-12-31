// Compares a rebuilt VRM (or an intermediate GLB) with the previous version, and prints the changes in the contract with the consuming app and in the shape. If the contract changed, it exits with code 1.
// Usage: ningyo run tools/model/diff-vrm.ts <previous version> <new version>
// Contract: node names and order, humanoid bones, expressions, gaze, terms of use, spring bones, materials. The consuming app depends on these names and settings.
// Shape: the movement of bones, the number of triangles of each material, and whether every single triangle is the same (differences in order are ignored). The amounts moved by expressions are not compared.
// Whether the triangles are the same is used to check that other bodies do not change when the shared code (blender/rigging.py) is changed.
import { isDeepStrictEqual } from "node:util";
import { type Gltf, readGlb } from "./glb.ts";

/** The contract that the consuming app depends on. The spring bones do not include the positions of the colliders, which change with the bone lengths. */
function contract({ nodes, materials, extensions = {} }: Gltf) {
  const vrm = extensions.VRMC_vrm ?? {};
  return {
    "node names and order": nodes.map((n) => n.name),
    "humanoid bones": vrm.humanoid,
    expressions: vrm.expressions,
    gaze: vrm.lookAt,
    "terms of use": vrm.meta,
    "spring bones": extensions.VRMC_springBone?.springs,
    materials,
  };
}

/** Mix in 32 bits at a time. Two seeds make 64 bits, so the chance that different triangles get the same value is small enough to ignore. */
const mix = (h: number, v: number) => {
  const x = Math.imul(h ^ v, 0x9e3779b1);
  return (x ^ (x >>> 15)) >>> 0;
};

/** The value of each triangle, sorted from the smallest. It does not depend on the order of vertices and triangles. */
function faces({ json, accessor }: ReturnType<typeof readGlb>) {
  const out = new Map<string, BigUint64Array>();
  for (const mesh of json.meshes)
    for (const [i, p] of mesh.primitives.entries()) {
      const { JOINTS_0, WEIGHTS_0, ...rest } = p.attributes;
      const vertices = json.accessors[p.attributes.POSITION].count;
      const plain = Object.keys(rest)
        .sort()
        .map((k) => {
          const a = accessor(rest[k]);
          return new Uint32Array(Float32Array.from(a).buffer);
        });
      const joints = JOINTS_0 === undefined ? [] : accessor(JOINTS_0);
      const weights =
        WEIGHTS_0 === undefined
          ? new Uint32Array()
          : new Uint32Array(Float32Array.from(accessor(WEIGHTS_0)).buffer);
      const [low, high] = [0x811c9dc5, 0x2545f491].map((seed) => {
        const hash = new Uint32Array(vertices);
        for (let v = 0; v < vertices; v++) {
          let h = seed;
          for (const a of plain) {
            const n = a.length / vertices;
            for (let k = 0; k < n; k++) h = mix(h, a[v * n + k]);
          }
          // The order of the bones within one vertex has no meaning
          let bones = 0;
          for (let k = v * 4; k < v * 4 + 4 && k < weights.length; k++)
            if (weights[k])
              bones = (bones + mix(mix(seed, joints[k]), weights[k])) >>> 0;
          hash[v] = mix(h, bones);
        }
        return hash;
      });
      const index = accessor(p.indices);
      const list = new BigUint64Array(index.length / 3);
      for (let t = 0; t < list.length; t++) {
        const three = [0, 1, 2].map((k) => index[t * 3 + k]);
        // Give the same value whichever vertex comes first. Keep the difference in the turning direction (front or back)
        const first = [0, 1, 2].reduce((a, b) =>
          low[three[b]] < low[three[a]] ? b : a,
        );
        const [a, b] = [low, high].map((hash) =>
          [0, 1, 2].reduce((h, k) => mix(h, hash[three[(first + k) % 3]]), 0),
        );
        list[t] = (BigInt(a) << 32n) | BigInt(b);
      }
      const name = json.materials[p.material]?.name ?? i;
      const key = `${mesh.name}/${name}`;
      out.set(out.has(key) ? `${key}#${i}` : key, list.sort());
    }
  return out;
}

export function diff(before: string, after: string) {
  const [a, b] = [before, after].map(readGlb);
  const [was, now] = [contract(a.json), contract(b.json)];
  const broken = (Object.keys(was) as (keyof typeof was)[]).filter(
    (k) => !isDeepStrictEqual(was[k], now[k]),
  );
  const old = new Map(a.json.nodes.map((n) => [n.name, n.translation]));
  const moved = b.json.nodes.flatMap(({ name, translation = [0, 0, 0] }) => {
    if (!old.has(name)) return [];
    const from = old.get(name) ?? [0, 0, 0];
    const mm = translation.map((v, k) => (v - from[k]) * 1000);
    return Math.hypot(...mm) > 0.1 ? [{ name, mm }] : [];
  });
  const [x, y] = [faces(a), faces(b)];
  const shapes = [...new Set([...x.keys(), ...y.keys()])].map((name) => {
    const [p, q] = [x.get(name), y.get(name)];
    return {
      name,
      before: p?.length ?? 0,
      after: q?.length ?? 0,
      same: !!p && !!q && isDeepStrictEqual(p, q),
    };
  });
  return { broken, moved, shapes };
}

if (import.meta.main) {
  const [before, after] = process.argv.slice(2);
  if (!before || !after)
    throw new Error(
      "Usage: ningyo run tools/model/diff-vrm.ts <previous version> <new version>",
    );
  const { broken, moved, shapes } = diff(before, after);
  console.log(
    broken.length
      ? `changes in the contract: ${broken.join(", ")}`
      : "the contract with the consuming app is the same",
  );
  for (const { name, mm } of moved)
    console.log(`bone ${name}: ${mm.map((v) => v.toFixed(1)).join(", ")} mm`);
  for (const { name, before, after, same } of shapes)
    console.log(
      `surface ${name}: ${before} → ${after}${same ? " (same)" : ""}`,
    );
  if (broken.length) process.exitCode = 1;
}
