// Makes the surfaces of the moved body (the shape after calculating the swinging parts and the twist of the forearms), and measures the poke-through of parts that must not touch, and the folds of surfaces.
// Usage: ningyo run tools/model/strain.ts <model name> <motion.vrma,...> <ratio of the time,...> <material>/<material> ... fold/<material> ... hole/<material>+<material> ...
// hole prints the area (mm²) of holes in the cloth where the background shows through, when the surfaces of the listed materials are seen from many directions. The height and width of the first material decide the range to look at.
// Adding :left or :right after a material looks only at the character's own left or right part (for example Shoe:left/Shoe:right). Adding @ and part of a bone name looks only at the places that mainly follow that bone (for example Hoodie@LowerArm, Hoodie@hips|spine|chest).
// sink/<material>/<material> prints how deep (mm) the surface of the first material goes behind the surface of the second one. It shows whether they only touch or one is buried in the other. It counts only the places that are reached from an intersection of the two surfaces by staying behind the second one, so a separate part that is completely buried and intersects nothing is not counted.
// loose/<material>+<connected material>/<material>+<material>+... looks at the first material (such as the temples of glasses) from the side and from diagonally in front. It prints the length (mm) of pieces that look separated from the connected material, because the materials at the end (such as hair) hide the part between.
// The coordinates are positions (m) after moving. The point at the feet, in the middle of the body, is 0.
import { existsSync } from "node:fs";
import { basename, resolve } from "node:path";
import { MathUtils, Matrix4, type Object3D, Triangle, Vector3 } from "three";
import { PROJECT } from "../places.ts";
import { readGlb } from "./glb.ts";
import { duration, loadBones, rehearse } from "./rehearse.ts";

/** The surface of one material. moved has the vertices after moving. */
export interface Surface {
  material: string;
  node: string;
  position: ArrayLike<number>;
  index: ArrayLike<number>;
  /** For each vertex, the name of the bone with the largest weight. */
  bone: string[];
  moved: Float32Array;
}

/** Play a motion from the start and pass the moved surfaces to each at every ratio of the time in parts. The swinging parts have the same shape every time. */
export async function strained(
  path: string,
  vrma: string | Uint8Array,
  parts: number[],
  each: (surfaces: Surface[], time: number) => void,
) {
  const { json, accessor } = readGlb(path);
  const vrm = await loadBones(json);
  const surfaces = json.nodes.flatMap((node) => {
    if (node.mesh === undefined || node.skin === undefined) return [];
    const skin = json.skins[node.skin];
    const inverse = accessor(skin.inverseBindMatrices);
    const bones = skin.joints.map(
      (j) => vrm.scene.getObjectByName(json.nodes[j].name) as Object3D,
    );
    return json.meshes[node.mesh].primitives.map((p) => {
      const joints = accessor(p.attributes.JOINTS_0);
      const position = accessor(p.attributes.POSITION);
      return {
        material: json.materials[p.material].name,
        node: node.name,
        position,
        index: accessor(p.indices),
        joints,
        weights: accessor(p.attributes.WEIGHTS_0),
        // The weights are written from the largest
        bone: Array.from(
          { length: position.length / 3 },
          (_, i) => bones[joints[i * 4]].name,
        ),
        moved: new Float32Array(position.length),
        bones,
        inverse,
      };
    });
  });
  const length = duration(vrma);
  const times = new Set(parts.map((p) => Math.round(length * p * 60)));
  await rehearse(vrm, vrma, (time) => {
    if (!times.has(Math.round(time * 60))) return;
    vrm.scene.updateMatrixWorld(true);
    for (const s of surfaces) {
      const matrices = s.bones.map(
        (bone, k) =>
          new Matrix4().multiplyMatrices(
            bone.matrixWorld,
            new Matrix4().fromArray(s.inverse, k * 16),
          ).elements,
      );
      s.moved.fill(0);
      for (let i = 0; i < s.moved.length / 3; i++) {
        const [x, y, z] = [0, 1, 2].map((k) => s.position[i * 3 + k]);
        for (let k = i * 4; k < i * 4 + 4; k++) {
          const w = s.weights[k];
          if (!w) continue;
          const m = matrices[s.joints[k]];
          for (let r = 0; r < 3; r++)
            s.moved[i * 3 + r] +=
              w * (m[r] * x + m[r + 4] * y + m[r + 8] * z + m[r + 12]);
        }
      }
    }
    each(surfaces, time);
  });
}

/** The vertex numbers of the selected surfaces. Each selection is computed only once. */
const picked = new WeakMap<Surface[], Map<string, [Surface, Uint32Array][]>>();
function pick(surfaces: Surface[], what: string) {
  const kept =
    picked.get(surfaces) ?? new Map<string, [Surface, Uint32Array][]>();
  picked.set(surfaces, kept);
  const done = kept.get(what);
  if (done) return done;
  const [, material, side, bone] = what.match(
    /^([^:@]+)(?::(left|right))?(?:@(.+))?$/,
  ) ?? [undefined, what];
  const only = bone ? new RegExp(bone) : undefined;
  const some = surfaces
    .filter((s) => s.material === material)
    .map((s): [Surface, Uint32Array] => {
      const ids: number[] = [];
      for (let t = 0; t < s.index.length; t += 3) {
        const x = s.position[s.index[t] * 3];
        if (side && x > 0 !== (side === "left")) continue;
        if (only && !only.test(s.bone[s.index[t]])) continue;
        ids.push(s.index[t], s.index[t + 1], s.index[t + 2]);
      }
      return [s, Uint32Array.from(ids)];
    });
  if (!some.some(([, ids]) => ids.length))
    throw new Error(`there is no surface for ${what}`);
  kept.set(what, some);
  return some;
}

/** The vertices of the triangles (9 numbers each) of the surfaces selected with "material:side@bone". If at is rest, the shape before moving. */
export function triangles(surfaces: Surface[], what: string, at = "moved") {
  const some = pick(surfaces, what);
  const out = new Float32Array(
    some.reduce((n, [, ids]) => n + ids.length * 3, 0),
  );
  let k = 0;
  for (const [s, ids] of some) {
    const from = at === "rest" ? s.position : s.moved;
    for (const i of ids) {
      out[k++] = from[i * 3];
      out[k++] = from[i * 3 + 1];
      out[k++] = from[i * 3 + 2];
    }
  }
  return out;
}

/** The point where the segment p–q passes through a triangle (starting at number k of t). */
function through(
  s: Float32Array,
  p: number,
  q: number,
  t: Float32Array,
  k: number,
) {
  const [e1x, e1y, e1z] = [
    t[k + 3] - t[k],
    t[k + 4] - t[k + 1],
    t[k + 5] - t[k + 2],
  ];
  const [e2x, e2y, e2z] = [
    t[k + 6] - t[k],
    t[k + 7] - t[k + 1],
    t[k + 8] - t[k + 2],
  ];
  const [dx, dy, dz] = [s[q] - s[p], s[q + 1] - s[p + 1], s[q + 2] - s[p + 2]];
  const [hx, hy, hz] = [
    dy * e2z - dz * e2y,
    dz * e2x - dx * e2z,
    dx * e2y - dy * e2x,
  ];
  const a = e1x * hx + e1y * hy + e1z * hz;
  if (Math.abs(a) < 1e-15) return;
  const [sx, sy, sz] = [s[p] - t[k], s[p + 1] - t[k + 1], s[p + 2] - t[k + 2]];
  const u = (sx * hx + sy * hy + sz * hz) / a;
  if (u < 0 || u > 1) return;
  const [gx, gy, gz] = [
    sy * e1z - sz * e1y,
    sz * e1x - sx * e1z,
    sx * e1y - sy * e1x,
  ];
  const v = (dx * gx + dy * gy + dz * gz) / a;
  if (v < 0 || u + v > 1) return;
  const w = (e2x * gx + e2y * gy + e2z * gz) / a;
  if (w <= 1e-6 || w >= 1 - 1e-6) return;
  return new Vector3(s[p] + w * dx, s[p + 1] + w * dy, s[p + 2] + w * dz);
}

const CELL = 0.012;
/** The places where the surfaces a and b intersect: the point, and where the triangle starts in a. One for each pair of triangles. */
export function meet(a: Float32Array, b: Float32Array) {
  const span = (t: Float32Array, i: number, k: number) => [
    Math.min(t[i + k], t[i + 3 + k], t[i + 6 + k]),
    Math.max(t[i + k], t[i + 3 + k], t[i + 6 + k]),
  ];
  const cells = (t: Float32Array, i: number, each: (key: number) => void) => {
    const [x, y, z] = [0, 1, 2].map((k) =>
      span(t, i, k).map((v) => Math.floor(v / CELL) + 512),
    );
    for (let p = x[0]; p <= x[1]; p++)
      for (let q = y[0]; q <= y[1]; q++)
        for (let r = z[0]; r <= z[1]; r++) each((p * 1024 + q) * 1024 + r);
  };
  const grid = new Map<number, number[]>();
  for (let i = 0; i < b.length; i += 9)
    cells(b, i, (key) => {
      const some = grid.get(key);
      if (some) some.push(i);
      else grid.set(key, [i]);
    });
  const out: { at: Vector3; triangle: number }[] = [];
  const all = [0, 1, 2].map((k) => {
    let [low, high] = [Infinity, -Infinity];
    for (let i = k; i < b.length; i += 3) {
      low = Math.min(low, b[i]);
      high = Math.max(high, b[i]);
    }
    return [low, high];
  });
  for (let i = 0; i < a.length; i += 9) {
    if (
      all.some(([low, high], k) => {
        const [from, to] = span(a, i, k);
        return to < low || from > high;
      })
    )
      continue;
    const near = new Set<number>();
    cells(a, i, (key) => {
      for (const j of grid.get(key) ?? []) near.add(j);
    });
    const box = [0, 1, 2].map((k) => span(a, i, k));
    for (const j of near) {
      if (
        box.some(([low, high], k) => {
          const [from, to] = span(b, j, k);
          return to < low || from > high;
        })
      )
        continue;
      for (const [p, q] of [
        [0, 3],
        [3, 6],
        [6, 0],
      ]) {
        const hit =
          through(a, i + p, i + q, b, j) ?? through(b, j + p, j + q, a, i);
        if (!hit) continue;
        out.push({ at: hit, triangle: i });
        break;
      }
    }
  }
  return out;
}

/** How deep to search for sinking (m). Places deeper than this are not counted, because there is no surface nearby. */
const REACH = 0.06;
const RINGS = 4;
/** The largest depth (mm) that a vertex of surface a goes behind surface b, and its place. If starts (where triangles start in a) is given, counts only the vertices reached from them along the edges of a without leaving the back of b. */
export function sink(a: Float32Array, b: Float32Array, starts?: number[]) {
  const grid = new Map<number, number[]>();
  const key = (x: number, y: number, z: number) =>
    ((x + 512) * 1024 + y + 512) * 1024 + z + 512;
  const cell = (v: number) => Math.floor(v / (REACH / RINGS));
  const faces: { face: Triangle; normal: Vector3 }[] = [];
  for (let i = 0; i < b.length; i += 9) {
    const [p, q, r] = [0, 3, 6].map((k) => new Vector3().fromArray(b, i + k));
    const face = new Triangle(p, q, r);
    if (!face.getArea()) continue;
    const [lx, ly, lz] = [0, 1, 2].map((k) =>
      cell(Math.min(b[i + k], b[i + 3 + k], b[i + 6 + k])),
    );
    const [hx, hy, hz] = [0, 1, 2].map((k) =>
      cell(Math.max(b[i + k], b[i + 3 + k], b[i + 6 + k])),
    );
    for (let x = lx; x <= hx; x++)
      for (let y = ly; y <= hy; y++)
        for (let z = lz; z <= hz; z++) {
          const some = grid.get(key(x, y, z));
          if (some) some.push(faces.length);
          else grid.set(key(x, y, z), [faces.length]);
        }
    faces.push({ face, normal: face.getNormal(new Vector3()) });
  }
  const on = new Vector3();
  /** The distance to the nearest place of b, and how directly p is behind it (1: straight behind, negative: in front). */
  const nearest = (p: Vector3) => {
    const [x, y, z] = p.toArray().map(cell);
    let [best, side] = [REACH, 1];
    // Widen the search from the nearest cells, and stop when it is certain that no surface is closer
    for (let r = 0; r <= RINGS && best > (r - 1) * (REACH / RINGS); r++)
      for (let u = -r; u <= r; u++)
        for (let v = -r; v <= r; v++) {
          const rim = Math.max(Math.abs(u), Math.abs(v)) === r;
          for (let w = -r; w <= r; w += rim ? 1 : 2 * r)
            for (const j of grid.get(key(x + u, y + v, z + w)) ?? []) {
              faces[j].face.closestPointToPoint(p, on);
              const far = on.distanceTo(p);
              if (far >= best) continue;
              best = far;
              side = far ? on.sub(p).dot(faces[j].normal) / far : 0;
            }
        }
    return { best, side };
  };
  /** The vertices at different positions, in the order of a, and which of them each corner of the triangles is. */
  const points: Vector3[] = [];
  const corners: number[] = [];
  const numbers = new Map<string, number>();
  for (let i = 0; i < a.length; i += 3) {
    const name = `${a[i]},${a[i + 1]},${a[i + 2]}`;
    const n = numbers.get(name) ?? points.length;
    if (n === points.length) {
      numbers.set(name, n);
      points.push(new Vector3().fromArray(a, i));
    }
    corners.push(n);
  }
  const reached =
    starts &&
    spread(
      corners,
      starts.map((i) => i / 3),
      (n) => {
        const { best, side } = nearest(points[n]);
        return side > 0 && best < REACH;
      },
    );
  const worst = { depth: 0, at: new Vector3() };
  // The vertices are dense, so looking at every third one does not change the depth
  for (let n = 2; n < points.length; n += 3) {
    if (reached && !reached.has(n)) continue;
    const { best, side } = nearest(points[n]);
    // Count only the points directly behind a surface. For a point floating outside the edge of the cloth, the nearest place is the edge, so the direction is slanted
    if (side > 0.8 && best < REACH && best * 1000 > worst.depth) {
      worst.depth = best * 1000;
      worst.at = points[n];
    }
  }
  return worst;
}

/** The vertices reached from the triangles in starts along the edges, passing only the vertices that inside accepts. corners has 3 vertices for each triangle. */
function spread(
  corners: number[],
  starts: number[],
  inside: (vertex: number) => boolean,
) {
  const around = new Map<number, number[]>();
  for (const [i, n] of corners.entries()) {
    const some = around.get(n);
    const triangle = i - (i % 3);
    if (some) some.push(triangle);
    else around.set(n, [triangle]);
  }
  const seen = new Set<number>();
  const reached = new Set<number>();
  const todo = [...starts];
  for (let i = todo.pop(); i !== undefined; i = todo.pop())
    for (const n of corners.slice(i, i + 3)) {
      if (seen.has(n)) continue;
      seen.add(n);
      if (!inside(n)) continue;
      reached.add(n);
      todo.push(...(around.get(n) ?? []));
    }
  return reached;
}

/** The difference between the directions of the triangles s and t (degrees). 0 for a degenerate triangle. */
function bend(p: Float32Array, s: number, t: number) {
  const n = [s, t].flatMap((i) => {
    const [ax, ay, az] = [
      p[i + 3] - p[i],
      p[i + 4] - p[i + 1],
      p[i + 5] - p[i + 2],
    ];
    const [bx, by, bz] = [
      p[i + 6] - p[i],
      p[i + 7] - p[i + 1],
      p[i + 8] - p[i + 2],
    ];
    return [ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx];
  });
  const size = Math.hypot(n[0], n[1], n[2]) * Math.hypot(n[3], n[4], n[5]);
  if (!size) return 0;
  const cos = (n[0] * n[3] + n[1] * n[4] + n[2] * n[5]) / size;
  return MathUtils.radToDeg(Math.acos(MathUtils.clamp(cos, -1, 1)));
}

/** For the edges bent by at most 60 degrees before moving: [the triangles on both sides, the position of the start of the edge, the bend]. */
type Edge = [number, number, number, number];
const known = new WeakMap<Float32Array, Edge[]>();
function edgesOf(rest: Float32Array) {
  const done = known.get(rest);
  if (done) return done;
  const edges = new Map<string, [number, number][]>();
  const name = (i: number) =>
    [0, 1, 2].map((k) => Math.round(rest[i + k] * 2e5)).join();
  for (let t = 0; t < rest.length; t += 9) {
    const keys = [t, t + 3, t + 6].map(name);
    for (const k of [0, 1, 2]) {
      const e = [keys[k], keys[(k + 1) % 3]].sort().join("|");
      const some = edges.get(e);
      if (some) some.push([t, t + k * 3]);
      else edges.set(e, [[t, t + k * 3]]);
    }
  }
  const flat = [...edges.values()].flatMap((sides): Edge[] => {
    if (sides.length !== 2) return [];
    const [[s, i], [t]] = sides;
    const angle = bend(rest, s, t);
    return angle > 60 ? [] : [[s, t, i, angle]];
  });
  known.set(rest, flat);
  return flat;
}

/** The total length (mm) and the middle points of the edges that folded by more than 100 degrees compared with before moving. When cloth folds sharply, the outline comes to the front and looks like a black line. If the same rest is passed each time, the edges are searched only once. */
export function folds(rest: Float32Array, moved: Float32Array) {
  let length = 0;
  const at: Vector3[] = [];
  for (const [s, t, i, angle] of edgesOf(rest)) {
    if (bend(moved, s, t) < angle + 100) continue;
    const a = new Vector3().fromArray(moved, i);
    const b = new Vector3().fromArray(moved, s + ((i - s + 3) % 9));
    length += a.distanceTo(b) * 1000;
    at.push(a.lerp(b, 0.5));
  }
  return { length, at };
}

const PIXEL = 0.0006;
/** The directions to look for holes from (left-right, up-down, in degrees). The front and the back have the same outline, so only the front is used. A deep hole, such as the crotch, shows through only near the front. */
const VIEWS = [-12, 0, 12].flatMap((turn) =>
  [-10, 0, 10].map((tilt) => [turn, tilt]),
);
/** The ratio of the height at the hem that is left out of the bottom of the frame. */
const HEM = 0.15;
/** The area (mm²), in the direction where it is largest, and the place where the background shows through inside surrounding surfaces. It looks at the frame of the first surface, and does not count gaps that continue outside the frame (such as the crotch, which opens toward the hem). The thickness of the outline is not included, so the value is slightly larger than it looks. */
export function holes(parts: Float32Array[]) {
  let worst = { area: 0, at: [] as Vector3[], view: [0, 0] };
  for (const view of VIEWS) {
    const [turn, tilt] = view.map(MathUtils.degToRad);
    const right = new Vector3(Math.cos(turn), 0, -Math.sin(turn));
    const up = new Vector3(
      Math.sin(tilt) * Math.sin(turn),
      Math.cos(tilt),
      Math.sin(tilt) * Math.cos(turn),
    );
    const flat = parts.map((t) => {
      const out = new Float64Array((t.length / 3) * 2);
      for (let i = 0; i < t.length / 3; i++) {
        const [x, y, z] = [t[i * 3], t[i * 3 + 1], t[i * 3 + 2]];
        out[i * 2] = (x * right.x + y * right.y + z * right.z) / PIXEL;
        out[i * 2 + 1] = (x * up.x + y * up.y + z * up.z) / PIXEL;
      }
      return out;
    });
    const low = [Infinity, Infinity];
    const high = [-Infinity, -Infinity];
    for (let i = 0; i < flat[0].length; i++) {
      low[i % 2] = Math.min(low[i % 2], flat[0][i]);
      high[i % 2] = Math.max(high[i % 2], flat[0][i]);
    }
    // Leave out the hem. When the legs touch, it is normal that the background shows from below
    low[1] += (high[1] - low[1]) * HEM;
    const [x0, y0] = low.map(Math.floor);
    const [wide, tall] = high.map((v, k) => Math.ceil(v) - [x0, y0][k] + 1);
    /** 0: background, 1: a surface, or a place already looked at. */
    const seen = new Uint8Array(wide * tall);
    for (const t of flat)
      for (let i = 0; i < t.length; i += 6) {
        const [ax, ay] = [t[i] - x0, t[i + 1] - y0];
        const [bx, by] = [t[i + 2] - x0, t[i + 3] - y0];
        const [cx, cy] = [t[i + 4] - x0, t[i + 5] - y0];
        const area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
        if (!area) continue;
        const left = Math.max(0, Math.ceil(Math.min(ax, bx, cx)));
        const last = Math.min(wide - 1, Math.floor(Math.max(ax, bx, cx)));
        const from = Math.max(0, Math.ceil(Math.min(ay, by, cy)));
        const to = Math.min(tall - 1, Math.floor(Math.max(ay, by, cy)));
        // Inside the edges, all 3 are 0 or more. Widen it slightly, so that a border between neighbors that falls on a pixel does not look like a gap
        const s = Math.sign(area);
        for (let y = from; y <= to; y++)
          for (let x = left; x <= last; x++)
            if (
              s * ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) >= -1e-6 &&
              s * ((cx - bx) * (y - by) - (cy - by) * (x - bx)) >= -1e-6 &&
              s * ((ax - cx) * (y - cy) - (ay - cy) * (x - cx)) >= -1e-6
            )
              seen[y * wide + x] = 1;
      }
    let area = 0;
    const at: Vector3[] = [];
    for (let i = 0; i < seen.length; i++) {
      if (seen[i]) continue;
      seen[i] = 1;
      const some = [i];
      let open = false;
      for (let k = 0; k < some.length; k++) {
        const [x, y] = [some[k] % wide, Math.floor(some[k] / wide)];
        if (!x || !y || x === wide - 1 || y === tall - 1) open = true;
        const step = (j: number) => {
          if (seen[j]) return;
          seen[j] = 1;
          some.push(j);
        };
        if (x > 0) step(some[k] - 1);
        if (x < wide - 1) step(some[k] + 1);
        if (y > 0) step(some[k] - wide);
        if (y < tall - 1) step(some[k] + wide);
      }
      if (open) continue;
      area += some.length * (PIXEL * 1000) ** 2;
      const [x, y] = [0, 1].map(
        (k) =>
          some.reduce(
            (n, j) => n + (k ? Math.floor(j / wide) + y0 : (j % wide) + x0),
            0,
          ) / some.length,
      );
      at.push(
        right
          .clone()
          .multiplyScalar(x * PIXEL)
          .addScaledVector(up, y * PIXEL),
      );
    }
    if (area > worst.area) worst = { area, at, view };
  }
  return worst;
}

const DOT = 0.0005;
/** The directions to look for separated pieces from (degrees from the front). Look from the side where the surface is. */
const SIDES = [25, 40, 55, 70, 85];
/** The length (mm) and the middle of the longest piece of the surface part that looks separated from the connected surface base, because covers hide the part between. 0 if it enters the hair at only one place. */
export function loose(
  part: Float32Array,
  base: Float32Array,
  covers: Float32Array[],
) {
  let x = 0;
  for (let i = 0; i < part.length; i += 3) x += part[i];
  let worst = { length: 0, at: new Vector3(), turn: 0 };
  for (const side of SIDES) {
    const turn = Math.sign(x) * side;
    const [sin, cos] = [turn, turn + 90].map((v) =>
      Math.sin(MathUtils.degToRad(v)),
    );
    // Right, up, toward the viewer
    const flat = [part, base, ...covers].map((t) => {
      const out = new Float64Array(t.length);
      for (let i = 0; i < t.length; i += 3) {
        out[i] = (t[i] * cos - t[i + 2] * sin) / DOT;
        out[i + 1] = t[i + 1] / DOT;
        out[i + 2] = t[i] * sin + t[i + 2] * cos;
      }
      return out;
    });
    const low = [Infinity, Infinity];
    const high = [-Infinity, -Infinity];
    for (const t of flat.slice(0, 2))
      for (let i = 0; i < t.length; i += 3)
        for (const k of [0, 1]) {
          low[k] = Math.min(low[k], t[i + k]);
          high[k] = Math.max(high[k], t[i + k]);
        }
    const [x0, y0] = low.map(Math.floor);
    const wide = Math.ceil(high[0]) - x0 + 1;
    const tall = Math.ceil(high[1]) - y0 + 1;
    const near = new Float64Array(wide * tall).fill(-Infinity);
    /** The frontmost surface. 1: part, 2: base, 3: covers. */
    const front = new Uint8Array(wide * tall);
    for (const [k, t] of flat.entries())
      for (let i = 0; i < t.length; i += 9) {
        const [ax, ay, az] = [t[i] - x0, t[i + 1] - y0, t[i + 2]];
        const [bx, by, bz] = [t[i + 3] - x0, t[i + 4] - y0, t[i + 5]];
        const [cx, cy, cz] = [t[i + 6] - x0, t[i + 7] - y0, t[i + 8]];
        const area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
        if (!area) continue;
        const left = Math.max(0, Math.ceil(Math.min(ax, bx, cx)));
        const last = Math.min(wide - 1, Math.floor(Math.max(ax, bx, cx)));
        const from = Math.max(0, Math.ceil(Math.min(ay, by, cy)));
        const to = Math.min(tall - 1, Math.floor(Math.max(ay, by, cy)));
        for (let v = from; v <= to; v++)
          for (let u = left; u <= last; u++) {
            const a = ((cx - bx) * (v - by) - (cy - by) * (u - bx)) / area;
            const b = ((ax - cx) * (v - cy) - (ay - cy) * (u - cx)) / area;
            const c = 1 - a - b;
            if (a < -1e-6 || b < -1e-6 || c < -1e-6) continue;
            const z = a * az + b * bz + c * cz;
            if (z <= near[v * wide + u]) continue;
            near[v * wide + u] = z;
            front[v * wide + u] = Math.min(k + 1, 3);
          }
      }
    for (let i = 0; i < front.length; i++) {
      if (front[i] !== 1 && front[i] !== 2) continue;
      let joined = front[i] === 2;
      front[i] = 0;
      const some = [i];
      for (let k = 0; k < some.length; k++) {
        const [u, v] = [some[k] % wide, Math.floor(some[k] / wide)];
        for (let q = Math.max(0, v - 1); q <= Math.min(tall - 1, v + 1); q++)
          for (
            let p = Math.max(0, u - 1);
            p <= Math.min(wide - 1, u + 1);
            p++
          ) {
            const j = q * wide + p;
            if (front[j] !== 1 && front[j] !== 2) continue;
            joined ||= front[j] === 2;
            front[j] = 0;
            some.push(j);
          }
      }
      if (joined) continue;
      const span = [
        (j: number) => j % wide,
        (j: number) => Math.floor(j / wide),
      ]
        .map((of) => some.map(of))
        .map((v) => [Math.min(...v), Math.max(...v)]);
      const length =
        Math.hypot(...span.map(([a, b]) => b - a + 1)) * DOT * 1000;
      if (length <= worst.length) continue;
      const [u, v] = span.map(([a, b]) => (a + b) / 2);
      const z = near[some[some.length >> 1]];
      const h = (u + x0) * DOT;
      worst = {
        length,
        turn,
        at: new Vector3(h * cos + z * sin, (v + y0) * DOT, z * cos - h * sin),
      };
    }
  }
  return worst;
}

/** Group nearby points and write them as "(x, y, z)×count". At most most groups, from the largest. */
export function places(points: Vector3[], most = 4) {
  const groups = Map.groupBy(points, (p) =>
    p
      .toArray()
      .map((v) => Math.floor(v / 0.04))
      .join(),
  );
  return [...groups.values()]
    .sort((a, b) => b.length - a.length)
    .slice(0, most)
    .map((some) => {
      const c = some
        .reduce((n, p) => n.add(p), new Vector3())
        .divideScalar(some.length);
      return `(${c
        .toArray()
        .map((v) => v.toFixed(3))
        .join(", ")})×${some.length}`;
    })
    .join(" ");
}

/** The shape before moving. Kept and used again, so that the fold check searches the edges only once. */
const rests = new WeakMap<Surface[], Map<string, Float32Array>>();
/** Measure one rule (<material>/<material>, fold, hole, sink or loose in the usage). Returns the value and a note such as the place. */
export function measure(surfaces: Surface[], rule: string) {
  const [a, b, c] = rule.split("/");
  if (a === "fold") {
    const kept = rests.get(surfaces) ?? new Map<string, Float32Array>();
    rests.set(surfaces, kept);
    const rest = kept.get(b) ?? triangles(surfaces, b, "rest");
    kept.set(b, rest);
    const { length, at } = folds(rest, triangles(surfaces, b));
    return { value: length, note: `mm ${places(at)}` };
  }
  if (a === "hole") {
    const { area, at, view } = holes(
      b.split("+").map((m) => triangles(surfaces, m)),
    );
    const from = `left-right ${view[0]}°, up-down ${view[1]}°`;
    return { value: area, note: `mm² ${from} ${places(at)}` };
  }
  if (a === "sink") {
    const [from, to] = [triangles(surfaces, b), triangles(surfaces, c)];
    const hits = meet(from, to);
    if (!hits.length) return { value: 0, note: "" };
    const { depth, at } = sink(
      from,
      to,
      hits.map((hit) => hit.triangle),
    );
    return { value: depth, note: `mm ${places([at])}` };
  }
  if (a === "loose") {
    const [part, base] = b.split("+").map((m) => triangles(surfaces, m));
    const { length, at, turn } = loose(
      part,
      base,
      c.split("+").map((m) => triangles(surfaces, m)),
    );
    return { value: length, note: `mm left-right ${turn}° ${places([at])}` };
  }
  const hits = meet(triangles(surfaces, a), triangles(surfaces, b));
  return {
    value: hits.length,
    note: ` pairs ${places(hits.map((hit) => hit.at))}`,
  };
}

if (import.meta.main) {
  const [model, files, parts, ...rules] = process.argv.slice(2);
  if (!rules.length)
    throw new Error(
      "Usage: ningyo run tools/model/strain.ts <model name> <motion.vrma,...> <ratio of the time,...> <material>/<material> ... fold/<material> ... hole/<material>+<material> ... sink/<material>/<material> ... loose/<material>+<material>/<material> ...",
    );
  const path = [
    `characters/${model}/dist/${model}.vrm`,
    `.tmp/models/${model}.vrm`,
  ]
    .map((f) => resolve(PROJECT, f))
    .find((f) => existsSync(f));
  if (!path) throw new Error(`there is no VRM for ${model}`);
  for (const file of files.split(","))
    await strained(path, file, parts.split(",").map(Number), (all, time) => {
      for (const rule of rules) {
        const { value, note } = measure(all, rule);
        if (value)
          console.log(
            `${basename(file, ".vrma")} ${time.toFixed(2)} s ${rule} ${+value.toFixed(1)}${note}`,
          );
      }
    });
}
