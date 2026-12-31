import { existsSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import {
  Line3,
  MathUtils,
  Matrix4,
  type Object3D,
  Quaternion,
  Vector3,
} from "three";
import { describe, expect, test } from "vitest";
import { PROJECT } from "../places.ts";
import { timeout } from "../timeout.ts";
import {
  boneGaps,
  lowered,
  type Part,
  type Reference,
  shoulderGaps,
} from "./body.ts";
import { type Gltf, readGlb } from "./glb.ts";
import { loadBones, rehearse } from "./rehearse.ts";

const motions = resolve(PROJECT, "motions");
const BONES = [
  "hips spine chest upperChest neck head",
  ...["left", "right"].map((s) =>
    "Shoulder UpperArm LowerArm Hand UpperLeg LowerLeg Foot Toes Eye ThumbMetacarpal ThumbProximal ThumbDistal IndexProximal IndexIntermediate IndexDistal MiddleProximal MiddleIntermediate MiddleDistal RingProximal RingIntermediate RingDistal LittleProximal LittleIntermediate LittleDistal"
      .split(" ")
      .map((b) => s + b)
      .join(" "),
  ),
].flatMap((s) => s.split(" "));

/** The world matrices of the bones. The bones have no rotation, so the rotations of a VRMA can be applied directly. */
function pose(json: Gltf, turns: Map<number, Quaternion>) {
  const world: Matrix4[] = [];
  const one = new Vector3(1, 1, 1);
  const visit = (i: number, parent: Matrix4) => {
    const node = json.nodes[i];
    world[i] = new Matrix4()
      .compose(
        new Vector3().fromArray(node.translation ?? [0, 0, 0]),
        turns.get(i) ??
          new Quaternion().fromArray(node.rotation ?? [0, 0, 0, 1]),
        one,
      )
      .premultiply(parent);
    for (const c of node.children ?? []) visit(c, world[i]);
  };
  const children = new Set(json.nodes.flatMap((n) => n.children ?? []));
  json.nodes.forEach((_, i) => {
    if (!children.has(i)) visit(i, new Matrix4());
  });
  return world;
}

// The finished model is not in Git. It is checked only where the actual file was fetched or the model was rebuilt.
/** Checks that are needed depending on how the body is made. */
interface Extra {
  /** The nodes of accessories that can be put on and taken off. */
  accessories?: string[];
  /** The swinging part of cloth that hangs from the hips. Checks that the legs do not go outside its ring at the height of the hem. */
  skirt?: string;
  /** The fingers from the index finger to the little finger are made separately from each other. */
  apart?: boolean;
  /** The palm is one smooth surface, with no trace of a filled hole. */
  palm?: boolean;
  /** The expressions that close the eyes completely at full strength. This can be checked only for a body whose irises are surfaces of the Eye material, separate from the face. */
  shut?: string[];
  /** The expressions that open the eyes wide. Checks that they weaken the blink, so that the two do not add up and stop with the eyes half open. */
  wide?: string[];
  /** Pass false only for a model that was exported without blinkLeft and blinkRight and cannot be rebuilt with the current tools. */
  wink?: boolean;
  /** The angles by which the arms are raised from horizontal (degrees). Pass the contents of pose.json as they are. */
  pose?: Record<string, number>;
  /**
   * A humanoid with tall proportions, whose skeleton and shoulder lines are compared with a body reference (reference/). reference is the one to compare with. The default is the human body.
   * bones has the measurements that differ from the reference for a reason, and the allowed difference (m). line is how far the shoulder lines may be inside and outside the bare body outline (m).
   * top is the hair material used to measure the top of the head. When hair is tied up higher than the top of the head, it names the surface that follows the head. By default, all of the hair and the body is measured.
   */
  body?: {
    reference?: Reference;
    bones?: Partial<Record<Part, number>>;
    line?: [number, number];
    top?: string;
  };
}

/** How far the length or position of a bone may be from the human body reference (m). */
const BONE_GAP = 0.02;
/** How far the shoulder lines may be inside and outside the bare body outline (m). Inside means the cloth is cut too much, and outside means it bulges too much. */
const LINE_GAP: [number, number] = [0.01, 0.025];

/** The fingers to check for being separate. The thumb grows apart from them, so it is not included. */
const FOUR = ["Index", "Middle", "Ring", "Little"];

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

/** The two blinks of one eye, and the side of the vertices they move (the sign of x). */
const WINKS = [
  { name: "blinkLeft", eye: "left", other: "right", side: 1 },
  { name: "blinkRight", eye: "right", other: "left", side: -1 },
] as const;

/** Seen from the front, the ratio of the iris vertices that the face surfaces do not hide, for each eye. */
function openness(
  { json, accessor }: Pick<ReturnType<typeof readGlb>, "json" | "accessor">,
  expression?: string,
) {
  const face =
    json.meshes[json.nodes.find((n) => n.name === "Face")?.mesh ?? -1];
  const bind =
    expression &&
    json.extensions.VRMC_vrm.expressions.preset[expression].morphTargetBinds[0];
  const irises = json.meshes
    .flatMap((m) => m.primitives)
    .filter((p) => json.materials[p.material].name === "Eye")
    .map((p) => accessor(p.attributes.POSITION));
  const low = [Number.POSITIVE_INFINITY, Number.POSITIVE_INFINITY];
  const high = low.map((v) => -v);
  for (const p of irises)
    for (let i = 0; i < p.length; i += 3)
      for (const k of [0, 1]) {
        low[k] = Math.min(low[k], p[i + k]);
        high[k] = Math.max(high[k], p[i + k]);
      }
  const skin = face.primitives.map((p) => {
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
    skin.some(({ points, index }) => {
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
  expect(Math.min(all.left, all.right)).toBeGreaterThan(0);
  return { left: open.left / all.left, right: open.right / all.right };
}

/** The width from the left end to the right end at the height y. */
function span(moved: Float32Array[], y: number) {
  let [low, high] = [Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY];
  for (const p of moved)
    for (let i = 0; i < p.length; i += 3)
      if (Math.abs(p[i + 1] - y) < 0.006) {
        low = Math.min(low, p[i]);
        high = Math.max(high, p[i]);
      }
  return high - low;
}

/** Check the expressions, the bones, how light the model is, and flaws when it moves. springs: the names of the swinging parts (without the numbers). */
export function checkVrm(
  name: string,
  file: string,
  springs: string[],
  {
    accessories = [],
    skirt,
    apart,
    palm,
    shut = [],
    wide = [],
    wink = true,
    pose: lift = {},
    body,
  }: Extra = {},
) {
  describe.skipIf(!existsSync(file))(name, { timeout }, () => {
    const { json, accessor } = existsSync(file)
      ? readGlb(file)
      : ({} as ReturnType<typeof readGlb>);
    const vrm = json?.extensions?.VRMC_vrm;

    test("is VRM 1.0 and has all bones that motions need", () => {
      expect(vrm.specVersion).toBe("1.0");
      expect(Object.keys(vrm.humanoid.humanBones)).toEqual(
        expect.arrayContaining(BONES),
      );
    });

    test("the bones are in the T-pose and have no rotation", () => {
      const at = (bone: string) =>
        new Vector3().setFromMatrixPosition(
          pose(json, new Map())[vrm.humanoid.humanBones[bone].node],
        );
      for (const { node } of Object.values(vrm.humanoid.humanBones) as {
        node: number;
      }[])
        expect(json.nodes[node].rotation).toBeUndefined();
      /** The angle from bone a to bone b, up from horizontal (degrees). */
      const rise = (a: string, b: string) => {
        const d = at(b).sub(at(a));
        return MathUtils.radToDeg(Math.atan2(d.y, Math.abs(d.x)));
      };
      for (const s of ["left", "right"]) {
        const [upper, fore] = ["UpperArm", "LowerArm"].map(
          (b) => lift[s + b] ?? 0,
        );
        expect(rise(`${s}UpperArm`, `${s}LowerArm`)).toBeCloseTo(upper, 0);
        expect(rise(`${s}LowerArm`, `${s}Hand`)).toBeCloseTo(fore, 0);
        for (const f of FOUR)
          expect(rise(`${s}${f}Proximal`, `${s}${f}Distal`)).toBeCloseTo(
            fore,
            0,
          );
      }
      expect(at("leftHand").x).toBeGreaterThan(0.3);
      expect(at("head").y).toBeGreaterThan(1.2);
    });

    test("has all expressions, mouth shapes and the blinks, and the eyes do not collapse when an expression that narrows them overlaps with a blink", () => {
      const { preset } = vrm.expressions;
      expect(Object.keys(preset)).toEqual(
        expect.arrayContaining(
          [
            "happy angry sad relaxed surprised aa ih ou ee oh blink neutral",
            ...(wink ? WINKS.map((w) => w.name) : []),
          ].flatMap((s) => s.split(" ")),
        ),
      );
      for (const name of ["happy", "angry", "sad", "relaxed", ...wide])
        expect(preset[name].overrideBlink).toBe("blend");
    });

    test.skipIf(!shut.length)(
      `the eyes close completely with ${shut.join(", ")} at full strength`,
      () => {
        const { left, right } = openness({ json, accessor });
        expect(Math.min(left, right)).toBeGreaterThan(0.5);
        for (const name of shut)
          expect(openness({ json, accessor }, name), name).toEqual({
            left: 0,
            right: 0,
          });
      },
    );

    test.skipIf(!wink)(
      "the left and right blinks move only the vertices of their own side, and together they are the same as the blink",
      () => {
        const { preset } = vrm.expressions;
        type Bind = { node: number; index: number; weight: number };
        /** How far the expression moves the vertices of one surface. */
        const moves = (name: string, node: number, surface: number) => {
          const bind = (preset[name].morphTargetBinds as Bind[]).find(
            (b) => b.node === node,
          );
          const { targets } =
            json.meshes[json.nodes[node].mesh as number].primitives[surface];
          return bind && targets
            ? accessor(targets[bind.index].POSITION).map((d) => d * bind.weight)
            : undefined;
        };
        const nodes = new Set(
          ["blink", ...WINKS.map((w) => w.name)].flatMap((name) =>
            (preset[name].morphTargetBinds as Bind[]).map((b) => b.node),
          ),
        );
        const moved = { blinkLeft: 0, blinkRight: 0 };
        const stray = { blinkLeft: 0, blinkRight: 0 };
        let gap = 0;
        for (const node of nodes)
          json.meshes[json.nodes[node].mesh as number].primitives.forEach(
            (p, surface) => {
              const at = accessor(p.attributes.POSITION);
              const sum = new Float64Array(at.length);
              for (const { name, side } of WINKS)
                moves(name, node, surface)?.forEach((d, i) => {
                  sum[i] += d;
                  if (!d) return;
                  moved[name]++;
                  if (at[i - (i % 3)] * side <= 0) stray[name]++;
                });
              const both = moves("blink", node, surface);
              sum.forEach((d, i) => {
                gap = Math.max(gap, Math.abs(d - (both?.[i] ?? 0)));
              });
            },
          );
        expect(Math.min(moved.blinkLeft, moved.blinkRight)).toBeGreaterThan(0);
        expect(stray).toEqual({ blinkLeft: 0, blinkRight: 0 });
        expect(gap).toBeLessThan(1e-6);
      },
    );

    test.skipIf(!wink || !shut.includes("blink"))(
      "a blink of one eye closes that eye completely and leaves the other as in the neutral face",
      () => {
        const open = openness({ json, accessor });
        for (const { name, eye, other } of WINKS) {
          const got = openness({ json, accessor }, name);
          expect(got[eye], name).toBe(0);
          expect(got[other], name).toBe(open[other]);
        }
      },
    );

    test(`these parts swing: ${springs.join(", ")}`, () => {
      const names = json.extensions.VRMC_springBone.springs.map(
        (s: { name: string }) => s.name.replace(/\d+$/, ""),
      );
      expect(new Set(names)).toEqual(new Set(springs));
    });

    test("is light enough to be always on the screen", () => {
      const triangles = json.meshes
        .flatMap((m) => m.primitives)
        .reduce((n, p) => n + json.accessors[p.indices].count / 3, 0);
      // Every model aims for about 290,000 triangles. This notices when the reduction is skipped or stops working
      expect(triangles).toBeLessThan(320_000);
    });

    test.skipIf(!accessories.length)(
      "accessories are parts separate from the body, so that they can be put on and taken off",
      () => {
        const meshes = json.nodes.filter((n) => n.mesh !== undefined);
        expect(meshes.map((n) => n.name)).toEqual(
          expect.arrayContaining(accessories),
        );
        const primitives = (detachable: boolean) =>
          meshes
            .filter((n) => accessories.includes(n.name) === detachable)
            .flatMap((n) => json.meshes[n.mesh as number].primitives);
        const materials = (detachable: boolean) =>
          primitives(detachable).map((p) => json.materials[p.material].name);
        // If the body also has a material of an accessory, part of it stays after the accessory is taken off
        for (const name of materials(true))
          expect(materials(false)).not.toContain(name);
        const triangles = primitives(true).reduce(
          (n, p) => n + json.accessors[p.indices].count / 3,
          0,
        );
        // The accessories aim for about 10,000 triangles in total
        expect(triangles).toBeLessThan(11_000);
      },
    );

    /** The vertices and triangles of each material of a mesh (the body by default). */
    const parts = (mesh = "BodyMesh") => {
      const body = json.nodes.find((n) => n.name === mesh);
      return json.meshes[body?.mesh as number].primitives.map((p) => ({
        position: accessor(p.attributes.POSITION),
        joints: accessor(p.attributes.JOINTS_0),
        weights: accessor(p.attributes.WEIGHTS_0),
        index: accessor(p.indices),
        material: json.materials[p.material].name as string,
      }));
    };

    /** The vertices of a mesh when the bones are in the pose world. The swinging parts have the shape of only moving together with the bones. */
    const skinned = (world: Matrix4[], mesh = "BodyMesh") => {
      const skin =
        json.skins[json.nodes.find((n) => n.name === mesh)?.skin as number];
      const inverse = accessor(skin.inverseBindMatrices);
      const matrices = skin.joints.map((j, k) =>
        world[j].clone().multiply(new Matrix4().fromArray(inverse, k * 16)),
      );
      const v = new Vector3();
      return parts(mesh).map(({ position, joints, weights }) => {
        const out = new Float32Array(position.length);
        for (let i = 0; i < position.length / 3; i++)
          for (let k = 0; k < 4; k++) {
            const w = weights[i * 4 + k];
            if (!w) continue;
            v.fromArray(position, i * 3).applyMatrix4(
              matrices[joints[i * 4 + k]],
            );
            out[i * 3] += v.x * w;
            out[i * 3 + 1] += v.y * w;
            out[i * 3 + 2] += v.z * w;
          }
        return out;
      });
    };

    /** The height of the top of the head. */
    const crown = () => {
      const tops = ["Hair", "BodyMesh"].flatMap((mesh) => {
        const materials = parts(mesh).map((p) => p.material);
        return skinned(pose(json, new Map()), mesh).flatMap((p, i) =>
          body?.top && materials[i] !== body.top
            ? []
            : p.reduce((m, v, k) => (k % 3 === 1 && v > m ? v : m), 0),
        );
      });
      expect(tops, `material ${body?.top}`).not.toHaveLength(0);
      return Math.max(...tops);
    };

    test.skipIf(!body)(
      "the positions and lengths of the bones are not too far from the body reference",
      () => {
        const world = pose(json, new Map());
        const gaps = boneGaps(
          (bone) =>
            new Vector3().setFromMatrixPosition(
              world[vrm.humanoid.humanBones[bone].node],
            ),
          crown(),
          body?.reference,
        );
        if (process.env.REPORT)
          console.log(
            name,
            "difference between the bones and the reference",
            gaps,
          );
        const over = Object.entries(gaps).filter(
          ([part, gap]) =>
            Math.abs(gap) > (body?.bones?.[part as Part] ?? BONE_GAP),
        );
        expect(Object.fromEntries(over)).toEqual({});
      },
    );

    test.skipIf(!body)(
      "the shoulder lines with the arms down are not cut too far inside the bare body outline and do not bulge too far outside it",
      () => {
        const turns = new Map(
          [...lowered(lift, body?.reference)].map(([bone, turn]) => [
            vrm.humanoid.humanBones[bone].node as number,
            turn,
          ]),
        );
        const moved = skinned(pose(json, turns));
        const gaps = shoulderGaps(
          parts().map(({ index }, i) => ({ position: moved[i], index })),
          crown(),
          body?.reference,
        );
        if (process.env.REPORT)
          console.log(
            name,
            "offset of the shoulder lines (mm)",
            gaps.map((s) => s.map((g) => Math.round(g * 1000)).join(" ")),
          );
        const [inner, outer] = body?.line ?? LINE_GAP;
        expect(Math.min(...gaps.flat())).toBeGreaterThan(-inner);
        expect(Math.max(...gaps.flat())).toBeLessThan(outer);
      },
    );

    /** In the middle of a motion (0 to 1), the vertices of the body moved only by the bones, and the matrices of the bones. */
    const moment = (vrma: string, part: number) => {
      const motion = readGlb(resolve(motions, vrma));
      const animation = (
        motion.json as unknown as {
          animations: {
            samplers: { input: number; output: number }[];
            channels: {
              sampler: number;
              target: { node: number; path: string };
            }[];
          }[];
        }
      ).animations[0];
      const humanBones: Record<string, { node: number }> =
        motion.json.extensions.VRMC_vrm_animation.humanoid.humanBones;
      const bone = new Map(
        Object.entries(humanBones).map(([b, v]) => [v.node, b]),
      );
      const turns = new Map(
        animation.channels
          .filter((c) => c.target.path === "rotation")
          .flatMap((c) => {
            const target =
              vrm.humanoid.humanBones[bone.get(c.target.node) as string];
            if (!target) return [];
            const values = motion.accessor(
              animation.samplers[c.sampler].output,
            );
            const i = Math.floor((values.length / 4) * part) * 4;
            return [[target.node, new Quaternion().fromArray(values, i)]];
          }) as [number, Quaternion][],
      );
      const world = pose(json, turns);
      return { world, moved: skinned(world) };
    };

    test.skipIf(!apart)(
      "neighboring fingers are separate up to the tips, with no web between them",
      () => {
        const world = pose(json, new Map());
        const at = (bone: string) =>
          new Vector3().setFromMatrixPosition(
            world[vrm.humanoid.humanBones[bone].node],
          );
        const moved = skinned(world);
        const skin =
          json.skins[
            json.nodes.find((n) => n.name === "BodyMesh")?.skin as number
          ];
        const joint = new Map(
          skin.joints.map((node, i) => [json.nodes[node].name, i]),
        );
        for (const side of ["left", "right"]) {
          /** From the number of a bone, which finger it belongs to. */
          const finger = new Map(
            FOUR.flatMap((f, i) =>
              ["Proximal", "Intermediate", "Distal"].map((b) => [
                joint.get(side + f + b),
                i,
              ]),
            ) as [number, number][],
          );
          // Take only the triangles beyond the first joint, connect them at vertices in the same position, and split them into connected pieces
          const group = new Map<string, string>();
          const root = (k: string): string => {
            let r = k;
            while (group.get(r) !== r) r = group.get(r) as string;
            group.set(k, r);
            return r;
          };
          const owner = new Map<string, number>();
          const reach = new Map<string, number>();
          for (const [n, { index, joints, weights }] of parts().entries()) {
            const p = moved[n];
            const key = (i: number) =>
              [0, 1, 2].map((k) => Math.round(p[i * 3 + k] * 1e6)).join();
            const whose = (i: number) => {
              const share = [0, 0, 0, 0];
              for (let k = 0; k < 4; k++) {
                const f = finger.get(joints[i * 4 + k]);
                if (f !== undefined) share[f] += weights[i * 4 + k];
              }
              const f = share.indexOf(Math.max(...share));
              const x = Math.abs(p[i * 3]);
              return share.reduce((a, b) => a + b) > 0.5 &&
                x > Math.abs(at(`${side}${FOUR[f]}Intermediate`).x)
                ? f
                : -1;
            };
            for (let t = 0; t < index.length; t += 3) {
              const face = [index[t], index[t + 1], index[t + 2]];
              const owners = face.map(whose);
              if (owners.includes(-1)) continue;
              const keys = face.map(key);
              keys.forEach((k, i) => {
                if (!group.has(k)) group.set(k, k);
                owner.set(k, owners[i]);
                reach.set(k, Math.abs(p[face[i] * 3]));
              });
              group.set(root(keys[1]), root(keys[0]));
              group.set(root(keys[2]), root(keys[0]));
            }
          }
          const members = new Map<string, Set<number>>();
          const tip = [0, 0, 0, 0];
          for (const [k, f] of owner) {
            const r = root(k);
            members.set(r, (members.get(r) ?? new Set()).add(f));
            tip[f] = Math.max(tip[f], reach.get(k) as number);
          }
          // If vertices of 2 or more fingers are connected, there is a web between them
          for (const fingers of members.values())
            expect(
              [...fingers].map((f) => side + FOUR[f]),
              "connected fingers",
            ).toHaveLength(1);
          // Each separate piece is one finger, and there are no extra fragments
          expect(members.size).toBe(4);
          FOUR.forEach((f, i) => {
            expect(tip[i]).toBeGreaterThan(
              Math.abs(at(`${side}${f}Distal`).x) + 0.01,
            );
          });
        }
      },
    );

    test.skipIf(!palm)("the palm has no folds, holes or fragments", () => {
      const world = pose(json, new Map());
      const at = (bone: string) =>
        new Vector3().setFromMatrixPosition(
          world[vrm.humanoid.humanBones[bone].node],
        );
      const moved = skinned(world);
      const faces = parts().flatMap(({ index }, n) =>
        Array.from({ length: index.length / 3 }, (_, t) =>
          [0, 1, 2].map((k) =>
            new Vector3().fromArray(moved[n], index[t * 3 + k] * 3),
          ),
        ),
      );
      const key = (v: Vector3) =>
        v
          .toArray()
          .map((c) => Math.round(c * 1e5))
          .join();
      for (const side of ["left", "right"]) {
        const [wrist, middle, index, little] = [
          "Hand",
          "MiddleProximal",
          "IndexProximal",
          "LittleProximal",
        ].map((b) => at(side + b));
        const along = middle.clone().sub(wrist);
        const length = along.length();
        along.normalize();
        const across = index.clone().sub(little);
        across.addScaledVector(along, -across.dot(along));
        const width = across.length();
        across.normalize();
        const down = along.clone().cross(across);
        if (down.y > 0) down.negate();
        const center = index.clone().add(little).divideScalar(2);
        // The surface on the palm side of the bones, between the wrist and the base of the fingers. It is not selected by direction, so that flipped triangles are included too
        const inside = (v: Vector3) => {
          const a = v.clone().sub(wrist).dot(along) / length;
          const b = v.clone().sub(center).dot(across) / width;
          const h = v.clone().sub(wrist).dot(down);
          return a > 0.35 && a < 1.05 && Math.abs(b) < 0.5 && h > 0.008;
        };
        const edges = new Map<string, Vector3[]>();
        const next = new Map<string, Set<string>>();
        const region = new Set<string>();
        for (const f of faces) {
          if (Math.abs(f[0].x - middle.x) > length * 3) continue;
          const keys = f.map(key);
          const mid = f[0].clone().add(f[1]).add(f[2]).divideScalar(3);
          const normal = f[1]
            .clone()
            .sub(f[0])
            .cross(f[2].clone().sub(f[0]))
            .normalize();
          const palmar = inside(mid);
          if (palmar) for (const k of keys) region.add(k);
          for (const [i, j] of [
            [0, 1],
            [1, 2],
            [2, 0],
          ]) {
            const link = (a: string, b: string) =>
              next.set(a, (next.get(a) ?? new Set()).add(b));
            link(keys[i], keys[j]);
            link(keys[j], keys[i]);
            if (!inside(f[i].clone().add(f[j]).divideScalar(2))) continue;
            const e = [keys[i], keys[j]].sort().join("|");
            edges.set(e, [...(edges.get(e) ?? []), normal]);
          }
        }
        expect(region.size).toBeGreaterThan(50);
        expect(
          [...edges.values()].filter((n) => n.length !== 2).length,
          `${side}: the edge of a hole, or overlapping surfaces`,
        ).toBe(0);
        const fold = Math.max(
          ...[...edges.values()].map(([a, b]) =>
            MathUtils.radToDeg(a.angleTo(b)),
          ),
        );
        if (process.env.REPORT)
          console.log(
            name,
            side,
            "difference between the directions of the triangles",
            fold,
          );
        // Over 90 degrees, the surface folds back. A trace of a filled hole goes over 170 degrees
        expect(
          fold,
          `${side}: difference between the directions of the triangles`,
        ).toBeLessThan(90);
        // Starting from one point, every vertex of the palm can be reached
        const seen = new Set([[...region][0]]);
        for (const k of seen) for (const n of next.get(k) ?? []) seen.add(n);
        expect([...region].filter((k) => !seen.has(k))).toHaveLength(0);
      }
    });

    const vrmas = existsSync(motions)
      ? readdirSync(motions).filter((f) => f.endsWith(".vrma"))
      : [];
    test.skipIf(!vrmas.length).each(vrmas)(
      "moving with %s does not stretch the surface like a web",
      (vrma) => {
        const primitives = parts();
        const length = (p: ArrayLike<number>, a: number, b: number) =>
          Math.hypot(
            p[a * 3] - p[b * 3],
            p[a * 3 + 1] - p[b * 3 + 1],
            p[a * 3 + 2] - p[b * 3 + 2],
          );
        let worst = 0;
        for (const part of [0.1, 0.3, 0.5, 0.7, 0.9]) {
          const { moved: all } = moment(vrma, part);
          let total = 0;
          let stretched = 0;
          for (const [i, { position, index }] of primitives.entries()) {
            const moved = all[i];
            for (let t = 0; t < index.length; t += 3)
              for (const [a, b] of [
                [0, 1],
                [1, 2],
                [2, 0],
              ]) {
                const [i, j] = [index[t + a], index[t + b]];
                total += 1;
                // Edges stretched by more than 3 cm. A web between the sleeve and the torso, or a shoe attached to the other foot, shows up here
                if (length(moved, i, j) - length(position, i, j) > 0.03)
                  stretched += 1;
              }
          }
          worst = Math.max(worst, stretched / total);
        }
        if (process.env.REPORT)
          console.log(name, vrma, "ratio of stretched edges", worst);
        expect(worst).toBeLessThan(0.0005);
      },
    );

    test.skipIf(!vrmas.length)(
      "with the arms down, the body widens smoothly from the base of the neck to the cuffs",
      () => {
        expect(
          vrmas,
          "the shared motion motions/graceful-idle.vrma is missing. Write it with `ningyo motions:build`",
        ).toContain("graceful-idle.vrma");
        const { world, moved } = moment("graceful-idle.vrma", 0.5);
        const at = (bone: string) =>
          new Vector3().setFromMatrixPosition(
            world[vrm.humanoid.humanBones[bone].node],
          );
        const width = (y: number) => span(moved, y);
        const [neck, shoulder, elbow] = ["neck", "UpperArm", "LowerArm"].map(
          (b) => (b === "neck" ? at(b) : at(`left${b}`)).y,
        );
        const slope = [0.35, 0.7, 1].map((t) =>
          width(neck + (shoulder - neck) * t),
        );
        expect(slope).toEqual([...slope].sort((a, b) => a - b));
        // If the shoulders bulge up round, the width at the shoulders is already the same as at the elbows, and the upper body looks square
        expect(slope[2] / width(elbow)).toBeLessThan(0.85);
      },
    );

    test.skipIf(!vrmas.length || !skirt).each(vrmas)(
      "moving with %s does not make the legs come out of the cloth",
      async (vrma) => {
        const vrm = await loadBones(json);
        const at = (node: number) =>
          vrm.scene
            .getObjectByName(json.nodes[node].name)
            ?.getWorldPosition(new Vector3()) ?? new Vector3();
        /** The hem bones of the swinging cloth. */
        const hem: number[] = json.extensions.VRMC_springBone.springs
          .filter((s: { name: string }) => s.name.replace(/\d+$/, "") === skirt)
          .map((s: { joints: { node: number }[] }) => s.joints.at(-1)?.node);
        const bone = (b: string): Vector3 =>
          at(json.extensions.VRMC_vrm.humanoid.humanBones[b].node);
        let out = 0;
        await rehearse(vrm, resolve(motions, vrma), (time) => {
          // At the start of a motion, the swinging parts still have the shape of only moving together with the bones. Wait until they hang and settle
          if (time < 0.5) return;
          const ring = hem.map(at);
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
        expect(out).toBe(0);
      },
    );
  });
}

/** How deep a joint of a swinging part may go into a collider (m). This much remains, because the bone length is restored after pushing the joint back. */
const DIP = 0.002;

/** Check that, during the whole motion, the joints of the swinging part spring do not go inside the collider group, and that its tip stays in front of the chest. */
export function checkClear(
  name: string,
  path: string,
  spring: string,
  group: string,
  moves: string[],
) {
  const files = moves.map((m) => resolve(motions, `${m}.vrma`));
  describe.skipIf(![path, ...files].every((f) => existsSync(f)))(
    `${spring} of ${name}`,
    { timeout },
    () => {
      test.each(moves)(
        "in every frame of %s, it does not go inside the colliders and is seen in front",
        async (move) => {
          const { json } = readGlb(path);
          const vrm = await loadBones(json);
          const { springs, colliders, colliderGroups } =
            json.extensions.VRMC_springBone;
          const node = (i: number) =>
            vrm.scene.getObjectByName(json.nodes[i].name) as Object3D;
          const chain = springs.find(
            (s: { name: string }) => s.name === spring,
          );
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
          const tips = chain.joints
            .slice(1)
            .map((j: { node: number }) => node(j.node));
          const tip = new Vector3();
          const near = new Vector3();
          const line = new Line3();
          const chest = vrm.humanoid.getRawBoneNode("upperChest") as Object3D;
          let frames = 0;
          let front = Number.POSITIVE_INFINITY;
          let worst = { depth: Number.NEGATIVE_INFINITY, time: 0, tip: "" };
          await rehearse(vrm, resolve(motions, `${move}.vrma`), (time) => {
            frames += 1;
            vrm.scene.updateMatrixWorld(true);
            tip.setFromMatrixPosition((tips.at(-1) as Object3D).matrixWorld);
            front = Math.min(front, chest.worldToLocal(tip).z);
            for (const { bone, from, to, radius } of shapes) {
              line.start.copy(from).applyMatrix4(bone.matrixWorld);
              line.end.copy(to).applyMatrix4(bone.matrixWorld);
              for (const t of tips) {
                tip.setFromMatrixPosition(t.matrixWorld);
                if (line.distanceSq())
                  line.closestPointToPoint(tip, true, near);
                else near.copy(line.start);
                const depth = radius - near.distanceTo(tip);
                if (depth > worst.depth) worst = { depth, time, tip: t.name };
              }
            }
          });
          if (process.env.REPORT) console.log(name, move, frames, worst, front);
          expect(frames).toBeGreaterThan(60);
          expect(worst.depth).toBeLessThan(DIP);
          expect(front).toBeGreaterThan(0);
        },
      );
    },
  );
}
