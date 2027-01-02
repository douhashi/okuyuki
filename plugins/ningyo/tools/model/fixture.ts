// Synthetic VRMs and motions for the tests of the checks that play motions.
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { MathUtils, Matrix4, Quaternion, Vector3 } from "three";
import { modelOf, restOf, SHARED_BODY } from "../motion/rest.ts";
import { writeVrma } from "../motion/vrma.ts";
import { type Gltf, writeGlb } from "./glb.ts";

const rest = restOf(modelOf(SHARED_BODY));

/** The names of the springs of a ring, in the order around the hem. */
export const ring = (name: string, count = 16) =>
  Array.from({ length: count }, (_, k) => `${name}${k}`);

/** Gives a bone its name in the file, from its plain name and its number. */
type Naming = (name: string, node: number) => string;
/** Names that the loader changes: it turns spaces into "_", and removes dots. */
export const NAMINGS: [string, Naming][] = [
  ["spaces", (name) => name.replace(/(?<=[a-z])(?=[A-Z\d])/g, " ")],
  ["dots", (name) => name.replace(/(?<=[a-z])(?=[A-Z\d])/g, ".")],
  [
    "pairs that are the same without the dot",
    (_, node) => `bone${node % 2 ? "" : "."}${node >> 1}`,
  ],
];

/** The group of the colliders on the thighs. */
export const THIGHS = "thighs";

/** A VRM with only the bones of the shared body, and one spring from the hips to the hem for each name. Its hem is a circle of radius 0.2 m at the middle of the thighs. With thighs, the springs touch a sphere on the left thigh and a capsule on the right one. */
export function wearing(
  springs: (string | undefined)[],
  { naming = (name) => name, thighs }: { naming?: Naming; thighs?: true } = {},
): Gltf {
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
    return { name, joints, ...(thighs && { colliderGroups: [0] }) };
  });
  const shape = { offset: [0, -0.1, 0], radius: 0.08 };
  return {
    scenes: [{ nodes: [bones.indexOf("hips")] }],
    nodes: nodes.map((node, i) => ({ ...node, name: naming(node.name, i) })),
    extensions: {
      VRMC_vrm: {
        specVersion: "1.0",
        meta: { licenseUrl: "https://vrm.dev/licenses/1.0/" },
        humanoid: {
          humanBones: Object.fromEntries(bones.map((b, node) => [b, { node }])),
        },
      },
      VRMC_springBone: {
        specVersion: "1.0",
        springs: chains,
        ...(thighs && {
          colliders: [
            { node: bones.indexOf("leftUpperLeg"), shape: { sphere: shape } },
            {
              node: bones.indexOf("rightUpperLeg"),
              shape: { capsule: { ...shape, tail: [0, -0.3, 0] } },
            },
          ],
          colliderGroups: [{ name: THIGHS, colliders: [0, 1] }],
        }),
      },
    },
  } as unknown as Gltf;
}

/** The position of each node before moving, in the order of the nodes. */
export function positions({ nodes }: Gltf): Vector3[] {
  const at = (node: number): Vector3 => {
    const parent = nodes.findIndex((n) => n.children?.includes(node));
    const from = parent < 0 ? new Vector3() : at(parent);
    return from.add(new Vector3().fromArray(nodes[node].translation ?? []));
  };
  return nodes.map((_, node) => at(node));
}

/** Triangles of one material that follow one bone. corners are positions (m) measured from the bone, 9 numbers for each triangle. */
export interface Patch {
  material: string;
  bone: number;
  corners: number[];
  doubleSided?: boolean;
  alphaMode?: "BLEND";
}

/** At every bone, a triangle of the material Cloth and a triangle of the material Skin that cross each other. */
const crossed = ({ nodes }: Gltf): Patch[] =>
  nodes.flatMap((_, bone) => [
    {
      material: "Cloth",
      bone,
      corners: [-0.01, -0.01, 0, 0.01, -0.01, 0, 0, 0.01, 0],
    },
    {
      material: "Skin",
      bone,
      corners: [0.001, 0, -0.01, 0.001, 0.003, 0.01, 0.001, -0.003, 0.01],
    },
  ]);

/** The contents of a VRM file with surfaces on the bones of json. */
export function dressed(json: Gltf, patches = crossed(json)): Uint8Array {
  const at = positions(json);
  const materials = [...Map.groupBy(patches, (p) => p.material).values()];
  const chunks: ArrayBufferView[] = [];
  const accessors: Gltf["accessors"] = [];
  const bufferViews: Gltf["bufferViews"] = [];
  const add = (
    data: Float32Array | Uint32Array,
    type: string,
    size: number,
  ) => {
    bufferViews.push({
      byteOffset: chunks.reduce((n, c) => n + c.byteLength, 0),
      byteLength: data.byteLength,
    });
    chunks.push(data);
    accessors.push({
      bufferView: bufferViews.length - 1,
      componentType: data instanceof Float32Array ? 5126 : 5125,
      count: data.length / size,
      type,
    });
    return accessors.length - 1;
  };
  const inverseBindMatrices = add(
    Float32Array.from(
      at.flatMap((p) =>
        new Matrix4().makeTranslation(p.clone().negate()).toArray(),
      ),
    ),
    "MAT4",
    16,
  );
  const primitives = materials.map((some, material) => {
    const points = some.flatMap(({ bone, corners }) =>
      corners.map((v, i) => v + at[bone].getComponent(i % 3)),
    );
    const bones = some.flatMap(({ bone, corners }) =>
      Array<number>(corners.length / 3).fill(bone),
    );
    return {
      attributes: {
        POSITION: add(Float32Array.from(points), "VEC3", 3),
        JOINTS_0: add(
          Uint32Array.from(bones.flatMap((bone) => [bone, 0, 0, 0])),
          "VEC4",
          4,
        ),
        WEIGHTS_0: add(
          Float32Array.from(bones.flatMap(() => [1, 0, 0, 0])),
          "VEC4",
          4,
        ),
      },
      indices: add(Uint32Array.from(bones.keys()), "SCALAR", 1),
      material,
    };
  });
  return writeGlb(
    {
      ...json,
      nodes: [...json.nodes, { name: "Body", mesh: 0, skin: 0 }],
      meshes: [{ name: "Body", primitives }],
      materials: materials.map(([{ material, doubleSided, alphaMode }]) => ({
        name: material,
        doubleSided,
        alphaMode,
      })),
      skins: [{ joints: [...at.keys()], inverseBindMatrices }],
      accessors,
      bufferViews,
    },
    chunks,
  );
}

/** A motion that raises one leg sideways by this angle (degrees). Without held, the leg is up the whole time. With held, it goes up just before held[0], and comes down just after held[1] (seconds). */
export function raised(
  side: "left" | "right",
  angle: number,
  { length = 1, held }: { length?: number; held?: [number, number] } = {},
) {
  const at = (degrees: number) =>
    new Quaternion()
      .setFromAxisAngle(
        new Vector3(0, 0, side === "left" ? 1 : -1),
        MathUtils.degToRad(degrees),
      )
      .toArray();
  const keys: [number, number][] = held
    ? [
        [0, 0],
        [held[0] - 0.05, 0],
        [held[0], angle],
        [held[1], angle],
        [held[1] + 0.05, 0],
        [length, 0],
      ]
    : [
        [0, angle],
        [length, angle],
      ];
  const hips = rest.get("hips")?.position.toArray() as number[];
  return writeVrma("raised", {
    duration: length,
    rest,
    rotations: new Map([
      [
        `${side}UpperLeg` as VRMHumanBoneName,
        {
          times: Float32Array.from(keys.map(([time]) => time)),
          values: Float32Array.from(keys.flatMap(([, degrees]) => at(degrees))),
        },
      ],
    ]),
    hips: {
      times: Float32Array.from([0, length]),
      values: Float32Array.from([...hips, ...hips]),
    },
  });
}
