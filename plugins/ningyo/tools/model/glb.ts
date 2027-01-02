// Reads and writes GLB without a DOM. Textures are not read.
import { readFileSync } from "node:fs";

export interface Gltf {
  asset: { generator?: string };
  nodes: {
    name: string;
    children?: number[];
    translation?: number[];
    rotation?: number[];
    mesh?: number;
    skin?: number;
  }[];
  meshes: {
    name: string;
    primitives: {
      attributes: Record<string, number>;
      indices: number;
      material: number;
      targets?: Record<string, number>[];
    }[];
  }[];
  materials: {
    name: string;
    doubleSided?: boolean;
    alphaMode?: "OPAQUE" | "MASK" | "BLEND";
  }[];
  skins: { joints: number[]; inverseBindMatrices: number }[];
  accessors: {
    bufferView?: number;
    byteOffset?: number;
    componentType: number;
    count: number;
    type: string;
    min?: number[];
    max?: number[];
    sparse?: {
      count: number;
      indices: { bufferView: number; componentType: number };
      values: { bufferView: number };
    };
  }[];
  bufferViews: {
    byteOffset?: number;
    byteLength: number;
    byteStride?: number;
  }[];
  buffers: { byteLength: number }[];
  images?: { bufferView: number }[];
  // biome-ignore lint/suspicious/noExplicitAny: the contents differ for each extension, and are checked where they are used
  extensions: Record<string, any>;
}

/** The name of a swinging part, from the name of one of its springs: without the number at the end. */
export const unnumbered = (spring: string) => spring.replace(/\d+$/, "");

const ARRAYS = {
  5121: Uint8Array,
  5123: Uint16Array,
  5125: Uint32Array,
  5126: Float32Array,
} as const;
export const SIZE = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 } as const;

/** from: the path of a file, or its contents. */
export function readGlb(from: string | Uint8Array) {
  const file = new Uint8Array(
    typeof from === "string" ? readFileSync(from) : from,
  );
  const view = new DataView(file.buffer);
  const length = view.getUint32(12, true);
  const json: Gltf = JSON.parse(
    new TextDecoder().decode(file.subarray(20, 20 + length)),
  );
  const start = 28 + length;
  const read = (
    view: number,
    componentType: number,
    length: number,
    offset = 0,
  ) => {
    const v = json.bufferViews[view];
    if (v.byteStride)
      throw new Error(
        "an accessor with a stride (gaps between the values) is not supported",
      );
    const at = start + (v.byteOffset ?? 0) + offset;
    const Type = ARRAYS[componentType as keyof typeof ARRAYS];
    return new Type(
      file.buffer.slice(at, at + length * Type.BYTES_PER_ELEMENT),
    );
  };
  const accessor = (index: number) => {
    const a = json.accessors[index];
    const size = SIZE[a.type as keyof typeof SIZE];
    const n = a.count * size;
    const out =
      a.bufferView === undefined
        ? new ARRAYS[a.componentType as keyof typeof ARRAYS](n)
        : read(a.bufferView, a.componentType, n, a.byteOffset);
    if (a.sparse) {
      // For the amounts moved by an expression, only the vertices that move are written
      const { count, indices, values } = a.sparse;
      const to = read(indices.bufferView, indices.componentType, count);
      const v = read(values.bufferView, a.componentType, count * size);
      to.forEach((k, i) => {
        out.set(v.subarray(i * size, (i + 1) * size), k * size);
      });
    }
    return out;
  };
  const bufferView = (index: number) => {
    const v = json.bufferViews[index];
    const at = start + (v.byteOffset ?? 0);
    return file.subarray(at, at + v.byteLength);
  };
  return { json, accessor, bufferView };
}

/** Align the chunks to 4 bytes before passing them. */
export function writeGlb(gltf: object, chunks: ArrayBufferView[]) {
  const text = new TextEncoder().encode(JSON.stringify(gltf));
  const jsonLength = Math.ceil(text.length / 4) * 4;
  const binLength = chunks.reduce((n, c) => n + c.byteLength, 0);
  const out = new Uint8Array(12 + 8 + jsonLength + 8 + binLength);
  const view = new DataView(out.buffer);
  const u32 = (at: number, ...values: number[]) => {
    values.forEach((v, i) => {
      view.setUint32(at + i * 4, v, true);
    });
  };
  u32(0, 0x46546c67, 2, out.length, jsonLength, 0x4e4f534a);
  out.fill(0x20, 20, 20 + jsonLength);
  out.set(text, 20);
  u32(20 + jsonLength, binLength, 0x004e4942);
  let at = 28 + jsonLength;
  for (const c of chunks) {
    out.set(new Uint8Array(c.buffer, c.byteOffset, c.byteLength), at);
    at += c.byteLength;
  }
  return out;
}
