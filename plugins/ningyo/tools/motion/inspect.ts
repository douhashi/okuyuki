// Examines motions numerically. It prints the values for broken poses (the join of the loop, sudden movements, sliding feet, joints bent too far, going into the body) and for how feminine the poses look.
// Usage: ningyo run tools/motion/inspect.ts <VRM> <motion.vrma>...
import { basename } from "node:path";
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { MathUtils, Matrix4, Quaternion, Vector3 } from "three";
import { readGlb } from "../model/glb.ts";
import { restOf } from "./rest.ts";
import { type Rest, SIDES, twistOf } from "./rig.ts";

const deg = MathUtils.radToDeg;
type Bone = VRMHumanBoneName;

export interface Baked {
  duration: number;
  times: Float32Array;
  rotations: Map<Bone, Float32Array>;
  hips: Float32Array;
  /** The base height of the hips. Used to correct by the ratio of the leg lengths when the motion moves another body. */
  height: number;
}

/** Read a VRMA as a list of rotations for each bone. */
export function readMotion(path: string): Baked {
  const { json, accessor } = readGlb(path);
  const bones = json.extensions.VRMC_vrm_animation.humanoid
    .humanBones as Record<string, { node: number }>;
  const named = new Map(
    Object.entries(bones).map(([b, { node }]) => [node, b]),
  );
  const { channels, samplers } = (
    json as unknown as {
      animations: {
        channels: { sampler: number; target: { node: number; path: string } }[];
        samplers: { input: number; output: number }[];
      }[];
    }
  ).animations[0];
  const out: Baked = {
    duration: 0,
    times: new Float32Array(),
    rotations: new Map(),
    hips: new Float32Array(),
    height: json.nodes[bones.hips.node].translation?.[1] ?? 1,
  };
  for (const { sampler, target } of channels) {
    const values = accessor(samplers[sampler].output) as Float32Array;
    if (target.path === "translation") out.hips = values;
    else out.rotations.set(named.get(target.node) as Bone, values);
    out.times = accessor(samplers[sampler].input) as Float32Array;
  }
  out.duration = out.times[out.times.length - 1];
  return out;
}

/** The positions and directions of the bones at each time. */
export function frames(rest: Rest, motion: Baked) {
  const scale = (rest.get("hips")?.position.y ?? 1) / motion.height;
  return Array.from(motion.times, (_, i) => {
    const at = new Map<Bone, Vector3>();
    const world = new Map<Bone, Quaternion>();
    const local = new Map<Bone, Quaternion>();
    for (const [bone, { position, parent }] of rest) {
      const values = motion.rotations.get(bone);
      const q = values
        ? new Quaternion().fromArray(values, i * 4)
        : new Quaternion();
      local.set(bone, q);
      if (!parent) {
        world.set(bone, q);
        at.set(
          bone,
          new Vector3().fromArray(motion.hips, i * 3).multiplyScalar(scale),
        );
        continue;
      }
      const turn = world.get(parent) as Quaternion;
      world.set(bone, turn.clone().multiply(q));
      at.set(
        bone,
        position
          .clone()
          .sub((rest.get(parent) as { position: Vector3 }).position)
          .applyQuaternion(turn)
          .add(at.get(parent) as Vector3),
      );
    }
    return { at, world, local };
  });
}

export interface Report {
  /** The largest difference between the first and the last pose (degrees). */
  loop: number;
  /** The largest rotation speed of a bone (degrees/second), and how sharply it changes (degrees/second²). */
  speed: number;
  jolt: number;
  /** The largest slide of toes that are on the floor (cm/second), and how far a foot goes below the floor at most (mm). */
  slide: number;
  sink: number;
  /** The largest wrist bend, forearm twist, and elbow and knee bend (degrees). */
  wrist: number;
  twist: number;
  elbow: number;
  knee: number;
  /** How far a hand or forearm goes into the core of the body, the head or the other hand at most (mm). */
  dig: number;
  /** Values for a feminine look: opposite tilt of the hips and shoulders (degrees), distance between the ankles (m), distance between the knees (m), distance of the elbows from the body (m), tilt of the head (degrees). Each is the average over time. */
  counter: number;
  stance: number;
  knees: number;
  elbows: number;
  tilt: number;
  /** The ratio of the time when some part of the upper body is moving (closer to 1 when there is less time that looks frozen). */
  alive: number;
  /** The time and the bone of each largest value. */
  where: Partial<Record<Worst, string>>;
}
type Worst =
  | "loop"
  | "speed"
  | "jolt"
  | "slide"
  | "sink"
  | "wrist"
  | "twist"
  | "elbow"
  | "knee"
  | "dig";

/** The limits for having no broken poses. The loop joins, the feet do not slide or sink, the joints stay in the range a person can move, and the hands do not go into the body. */
export const SOUND = {
  loop: 0.5,
  speed: 400,
  jolt: 6000,
  slide: 6,
  sink: 2,
  wrist: 75,
  twist: 100,
  elbow: 155,
  dig: 8,
} satisfies Partial<Record<Worst, number>>;
/** The limits when playing on a body with different bone lengths. They are wider, because the hands and feet are off by a little. */
export const BORROWED: typeof SOUND = { ...SOUND, slide: 8, sink: 3, dig: 10 };

/** List the values that reached their limits, with the time and the bone. */
export const unsound = (got: Report, limits: typeof SOUND = SOUND) =>
  (Object.keys(limits) as (keyof typeof SOUND)[])
    .filter((key) => !(got[key] < limits[key]))
    .map(
      (key) =>
        `${key}: ${got[key].toFixed(1)} (make it less than ${limits[key]}. ${got.where[key]})`,
    );

/** The distance from the point p to the surface of the thick rod a–b (negative inside). */
function gap(p: Vector3, a: Vector3, b: Vector3, r: number) {
  const d = b.clone().sub(a);
  const t = MathUtils.clamp(
    p.clone().sub(a).dot(d) / Math.max(d.lengthSq(), 1e-9),
    0,
    1,
  );
  return p.distanceTo(a.addScaledVector(d, t)) - r;
}

export function inspect(rest: Rest, motion: Baked): Report {
  const all = frames(rest, motion);
  const dt = motion.duration / (all.length - 1);
  const get = (i: number, b: string) => all[i].at.get(b as Bone) as Vector3;
  const turn = (i: number, b: string) =>
    all[i].world.get(b as Bone) as Quaternion;
  const own = (i: number, b: string) =>
    all[i].local.get(b as Bone) as Quaternion;
  const out: Report = {
    loop: 0,
    speed: 0,
    jolt: 0,
    slide: 0,
    sink: 0,
    wrist: 0,
    twist: 0,
    elbow: 0,
    knee: 0,
    dig: 0,
    counter: 0,
    stance: 0,
    knees: 0,
    elbows: 0,
    tilt: 0,
    alive: 0,
    where: {},
  };
  const worst = (key: Worst, value: number, i: number, bone: string) => {
    if (value <= out[key]) return;
    out[key] = value;
    out.where[key] = `${(i * dt).toFixed(1)}s ${bone}`;
  };
  const last = all.length - 1;
  for (const bone of rest.keys())
    worst("loop", deg(own(0, bone).angleTo(own(last, bone))), 0, bone);
  // The fingers make small, fast movements, so look at the speed only for the body and the arms
  const large = [...rest.keys()].filter(
    (b) => !/(Thumb|Index|Middle|Ring|Little)/.test(b),
  );
  const upper = large.filter((b) => !/(Leg|Foot|Toes)/.test(b));
  let moving = 0;
  for (let i = 1; i <= last; i++) {
    let most = 0;
    for (const bone of large) {
      const v = (k: number) => {
        const d = own(k - 1, bone)
          .clone()
          .invert()
          .multiply(own(k, bone));
        if (d.w < 0) d.set(-d.x, -d.y, -d.z, -d.w);
        const angle = 2 * Math.acos(Math.min(1, d.w));
        const s = Math.hypot(d.x, d.y, d.z);
        return new Vector3(d.x, d.y, d.z).multiplyScalar(
          s > 1e-9 ? deg(angle) / s / dt : 0,
        );
      };
      const now = v(i);
      worst("speed", now.length(), i, bone);
      if (upper.includes(bone)) most = Math.max(most, now.length());
      if (i > 1) worst("jolt", now.distanceTo(v(i - 1)) / dt, i, bone);
    }
    if (most > 0.5) moving++;
  }
  out.alive = moving / last;
  const floor = (rest.get("leftToes") as { position: Vector3 }).position.y;
  const width =
    (rest.get("leftUpperArm") as { position: Vector3 }).position.x * 2;
  for (let i = 0; i <= last; i++) {
    for (const side of SIDES) {
      const s = side === "left" ? 1 : -1;
      const toes = get(i, `${side}Toes`);
      if (i && toes.y < floor + 0.004) {
        const before = get(i - 1, `${side}Toes`);
        worst(
          "slide",
          (Math.hypot(toes.x - before.x, toes.z - before.z) / dt) * 100,
          i,
          side,
        );
      }
      worst("sink", (floor - toes.y) * 1000, i, side);
      const [a, b, c] = ["UpperArm", "LowerArm", "Hand"].map((n) =>
        get(i, side + n),
      );
      worst("elbow", deg(b.clone().sub(a).angleTo(c.clone().sub(b))), i, side);
      const [h, k, f] = ["UpperLeg", "LowerLeg", "Foot"].map((n) =>
        get(i, side + n),
      );
      worst("knee", deg(k.clone().sub(h).angleTo(f.clone().sub(k))), i, side);
      const axis = new Vector3(1, 0, 0);
      const hand = own(i, `${side}Hand`);
      const roll = twistOf(hand, axis);
      const fore = twistOf(own(i, `${side}LowerArm`), axis);
      worst("twist", Math.abs(deg(roll + fore)), i, side);
      const bend = new Vector3(s, 0, 0);
      worst(
        "wrist",
        deg(bend.angleTo(bend.clone().applyQuaternion(hand))),
        i,
        side,
      );
      // How far the points of the hand and the forearm go into the core of the body (a group of rods)
      const tip = get(i, `${side}MiddleDistal`);
      const points = [
        c,
        b.clone().lerp(c, 0.6),
        get(i, `${side}MiddleProximal`),
        tip,
        get(i, `${side}IndexDistal`),
        get(i, `${side}LittleDistal`),
      ];
      const crown = new Vector3(0, 0.12, 0.02)
        .applyQuaternion(turn(i, "head"))
        .add(get(i, "head"));
      const body: [Vector3, Vector3, number][] = [
        [get(i, "hips"), get(i, "chest"), 0.088],
        // The ends are round, so stop below the base of the neck. If it went up to the top, a hand touching the neck would count as inside the chest
        [get(i, "chest"), get(i, "neck").lerp(get(i, "chest"), 0.3), 0.082],
        [get(i, "neck"), get(i, "head"), 0.045],
        [get(i, "head").lerp(crown, 0.3), crown, 0.066],
      ];
      const other = side === "left" ? "right" : "left";
      body.push([
        get(i, `${other}Hand`),
        get(i, `${other}MiddleProximal`),
        0.013,
      ]);
      const names = [
        "wrist",
        "forearm",
        "palm",
        "middle finger",
        "index finger",
        "little finger",
      ];
      const cores = ["belly", "chest", "neck", "head", "other hand"];
      points.forEach((p, a) => {
        body.forEach(([from, to, r], b) => {
          const depth = -gap(p, from.clone(), to, r) * 1000;
          worst("dig", depth, i, `${side} ${names[a]}→${cores[b]}`);
        });
      });
    }
    const slope = (a: string, b: string) => {
      const d = get(i, a).clone().sub(get(i, b));
      return deg(Math.atan2(d.y, Math.hypot(d.x, d.z)));
    };
    const pelvis = slope("leftUpperLeg", "rightUpperLeg");
    const shoulders = slope("leftUpperArm", "rightUpperArm");
    // Count only when they tilt in opposite directions
    if (pelvis * shoulders < 0)
      out.counter += Math.min(20, Math.abs(pelvis) + Math.abs(shoulders));
    out.stance += Math.abs(get(i, "leftFoot").x - get(i, "rightFoot").x);
    out.knees += Math.abs(get(i, "leftLowerLeg").x - get(i, "rightLowerLeg").x);
    for (const side of SIDES) {
      const p = get(i, `${side}LowerArm`).clone().sub(get(i, "chest"));
      p.applyQuaternion(turn(i, "upperChest").clone().invert());
      out.elbows += (Math.abs(p.x) - width / 2) / 2;
    }
    const up = new Vector3(0, 1, 0).applyMatrix4(
      new Matrix4().makeRotationFromQuaternion(turn(i, "head")),
    );
    out.tilt += deg(Math.atan2(Math.abs(up.x), up.y));
  }
  for (const k of ["counter", "stance", "knees", "elbows", "tilt"] as const)
    out[k] /= all.length;
  return out;
}

/** Print the measured values as a table, one row for each motion. */
export function report(model: string, files: string[]) {
  const rest = restOf(model);
  const reports = files.map(
    (f) => [basename(f, ".vrma"), inspect(rest, readMotion(f))] as const,
  );
  console.table(
    Object.fromEntries(
      reports.map(([name, { where, ...numbers }]) => [
        name,
        Object.fromEntries(
          Object.entries(numbers).map(([k, v]) => [
            k,
            Math.round(v * (Math.abs(v) < 1 ? 1000 : 10)) /
              (Math.abs(v) < 1 ? 1000 : 10),
          ]),
        ),
      ]),
    ),
  );
  for (const [name, { where }] of reports)
    console.log(
      name,
      ...(["speed", "jolt", "wrist", "twist", "dig"] as const).map(
        (k) => `${k}: ${where[k] ?? "-"}`,
      ),
    );
}

if (import.meta.main) {
  const [model, ...files] = process.argv.slice(2);
  if (!model || !files.length)
    throw new Error(
      "Usage: ningyo run tools/motion/inspect.ts <VRM> <motion.vrma>...",
    );
  report(model, files);
}
