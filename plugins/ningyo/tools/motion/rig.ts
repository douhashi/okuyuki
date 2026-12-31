// The base of the motions. Solves the rotations of all VRM bones from the directions of the hips, spine and head and the targets of the hands and feet.
// Every bone rotation is a difference from the T-pose (the rule for the common VRM bones).
import type { VRMHumanBoneName } from "@pixiv/three-vrm";
import { Euler, MathUtils, Matrix4, Quaternion, Vector3 } from "three";

export type Rest = Map<
  VRMHumanBoneName,
  { position: Vector3; parent: VRMHumanBoneName | null }
>;
export type V3 = [number, number, number];
export type Side = "left" | "right";
export const SIDES: Side[] = ["left", "right"];
export const FINGERS = ["Index", "Middle", "Ring", "Little"] as const;

/** The pose at one moment. Angles are in degrees and positions in m. For directions, x is the character's own left, y is up and z is forward. */
export interface Pose {
  /** The offset of the hips from the standing position. */
  hips: V3;
  /** The direction of the hips [lean forward, turn left, tilt right]. */
  pelvis: V3;
  /** The direction of the chest relative to the hips (in the same order). It is divided among the 3 spine bones. */
  chest: V3;
  /** The direction of the head relative to the chest (in the same order). It is divided between the neck and the head. */
  head: V3;
  left: Arm;
  right: Arm;
  leftFoot: Foot;
  rightFoot: Foot;
}
export interface Arm {
  /** The position of the wrist. The origin is the chest bone (upperChest), and it is measured in the direction of the chest. */
  at: V3;
  /** The direction of the fingertips and the direction of the palm (measured in the direction of the chest). */
  fingers: V3;
  palm: V3;
  /** The direction the elbow points out to (measured in the direction of the chest). */
  elbow: V3;
  /** The shrug of the shoulder [raise, push forward] (degrees). */
  shoulder: [number, number];
  /** The bend of the fingers [index, middle, ring, little] (0 is straight, 1 is a fist), their spread (degrees), and the bend of the thumb (0 to 1). */
  curl: [number, number, number, number];
  fan: number;
  thumb: number;
  /** How far to bring the thumb toward the shape where it lies across the bent index and middle fingers (0 to 1). Used for a fist. 0 if not given. */
  cross?: number;
}
export interface Foot {
  /** The offset of the ankle from the standing position. */
  at: V3;
  /** The direction of the toes (positive is outward) and how far the heel is raised (degrees). */
  turn: number;
  heel: number;
  /** The direction of the knee (negative is inward, in degrees). */
  knee: number;
}

/** The bend of a thumb that lies across a fist, from the base to the tip (left hand, degrees). */
const CROSSED: V3[] = [
  [32, -4, -21],
  [0, 57, 0],
  [0, 51, 0],
];

const rad = MathUtils.degToRad;
const vec = (v: V3) => new Vector3(v[0], v[1], v[2]);
/** Turn [lean forward, turn left, tilt right] into a rotation. */
const lean = ([pitch, yaw, roll]: V3, share = 1) =>
  new Quaternion().setFromEuler(
    new Euler(rad(pitch * share), rad(yaw * share), rad(roll * share), "YXZ"),
  );
const basis = (x: Vector3, y: Vector3, z: Vector3) =>
  new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(x, y, z));

/** Reach a target with 2 bones. Returns the position of the joint between them and the direction of the bending plane. */
function reach(
  from: Vector3,
  to: Vector3,
  a: number,
  b: number,
  pole: Vector3,
) {
  const d = to.clone().sub(from);
  // A fully straight limb has no definite joint direction and moves jerkily, so keep a slight bend
  const length = Math.min(
    Math.max(d.length(), Math.abs(a - b) + 1e-3),
    (a + b) * 0.998,
  );
  d.normalize();
  const k = (length * length + a * a - b * b) / (2 * length);
  const side = pole.clone().addScaledVector(d, -pole.dot(d)).normalize();
  const mid = from
    .clone()
    .addScaledVector(d, k)
    .addScaledVector(side, Math.sqrt(Math.max(0, a * a - k * k)));
  return {
    mid,
    end: from.clone().addScaledVector(d, length),
    /** The length by which the target was not reached (m). */
    short: to.distanceTo(from) - length,
  };
}

/** The twist around axis within the rotation q (radians). */
export function twistOf(q: Quaternion, axis: Vector3) {
  const s = q.x * axis.x + q.y * axis.y + q.z * axis.z;
  let a = 2 * Math.atan2(s, q.w);
  if (a > Math.PI) a -= 2 * Math.PI;
  if (a < -Math.PI) a += 2 * Math.PI;
  return a;
}

/** How much of the forearm twist rotates the forearm bone itself. The wrist takes the rest. */
const FOREARM = 0.35;
/** The angle of each joint when the finger makes a fist (degrees). */
const GRIP = { Proximal: 68, Intermediate: 88, Distal: 48 };

export interface Solved {
  local: Map<VRMHumanBoneName, Quaternion>;
  world: Map<VRMHumanBoneName, Quaternion>;
  at: Map<VRMHumanBoneName, Vector3>;
  /** The length by which the wrist did not reach the target (m). */
  short: Record<Side, number>;
}

export function solve(rest: Rest, pose: Pose): Solved {
  const local: Solved["local"] = new Map();
  const world: Solved["world"] = new Map();
  const at: Solved["at"] = new Map();
  const short = { left: 0, right: 0 };
  const origin = (b: VRMHumanBoneName) => {
    const bone = rest.get(b);
    if (!bone) throw new Error(`bone ${b} is missing`);
    return bone;
  };
  /** The position of a bone after following the movement of its parent. */
  const place = (b: VRMHumanBoneName) => {
    const { position, parent } = origin(b);
    const p = parent
      ? position
          .clone()
          .sub(origin(parent).position)
          .applyQuaternion(world.get(parent) as Quaternion)
          .add(at.get(parent) as Vector3)
      : position.clone().add(vec(pose.hips));
    at.set(b, p);
    return p;
  };
  const turn = (b: VRMHumanBoneName, q: Quaternion) => {
    const { parent } = origin(b);
    place(b);
    local.set(b, q.normalize());
    world.set(
      b,
      parent ? (world.get(parent) as Quaternion).clone().multiply(q) : q,
    );
  };
  /** Place a bone by its direction in the world. */
  const face = (b: VRMHumanBoneName, q: Quaternion) => {
    const { parent } = origin(b);
    turn(
      b,
      (world.get(parent as VRMHumanBoneName) as Quaternion)
        .clone()
        .invert()
        .multiply(q),
    );
  };

  turn("hips", lean(pose.pelvis));
  // Give more of the forward-backward and sideways lean to the bones near the hips, and more of the twist to the upper bones
  const spine: [VRMHumanBoneName, V3][] = [
    ["spine", [0.34, 0.2, 0.36]],
    ["chest", [0.36, 0.35, 0.34]],
    ["upperChest", [0.3, 0.45, 0.3]],
  ];
  for (const [b, share] of spine)
    turn(b, lean(pose.chest.map((v, i) => v * share[i]) as V3));
  turn("neck", lean(pose.head, 0.42));
  turn("head", lean(pose.head, 0.58));

  const chest = world.get("upperChest") as Quaternion;
  const heart = at.get("upperChest") as Vector3;
  for (const side of SIDES) {
    const s = side === "left" ? 1 : -1;
    const arm = pose[side];
    const name = (b: string) => (side + b) as VRMHumanBoneName;
    const [up, forward] = arm.shoulder;
    turn(
      name("Shoulder"),
      new Quaternion().setFromEuler(
        new Euler(0, rad(-s * forward), rad(s * up), "ZYX"),
      ),
    );
    const body = (v: V3) => vec(v).applyQuaternion(chest);
    const root = place(name("UpperArm"));
    const a = origin(name("UpperArm")).position.distanceTo(
      origin(name("LowerArm")).position,
    );
    const b = origin(name("LowerArm")).position.distanceTo(
      origin(name("Hand")).position,
    );
    const goal = body(arm.at).add(heart);
    const hit = reach(root, goal, a, b, body(arm.elbow).normalize());
    short[side] = Math.max(0, hit.short);
    const d = hit.mid.clone().sub(root).normalize();
    const f = hit.end.clone().sub(hit.mid).normalize();
    // The arms in the T-pose point to +x (left) and -x (right), and the elbows bend forward (+z)
    const hinge = d.clone().cross(f).normalize().multiplyScalar(-s);
    const frame = (x: Vector3) => {
      const c = x.clone().multiplyScalar(s);
      return basis(c, hinge, c.clone().cross(hinge));
    };
    face(name("UpperArm"), frame(d));
    const fore = frame(f);
    // Hand: the fingertips are at ±x, and the palm at -y
    const x = body(arm.fingers).normalize();
    const y = body(arm.palm).negate();
    y.addScaledVector(x, -y.dot(x)).normalize();
    const c = x.clone().multiplyScalar(s);
    const hand = basis(c, y, c.clone().cross(y));
    const axis = new Vector3(1, 0, 0);
    const roll = twistOf(fore.clone().invert().multiply(hand), axis);
    face(
      name("LowerArm"),
      fore.multiply(new Quaternion().setFromAxisAngle(axis, roll * FOREARM)),
    );
    face(name("Hand"), hand);
    FINGERS.forEach((finger, i) => {
      const bend = arm.curl[i];
      const open = arm.fan * (1 - i) * (1 - 0.7 * bend) * 0.5;
      for (const [j, most] of Object.entries(GRIP))
        turn(
          name(finger + j),
          new Quaternion().setFromEuler(
            new Euler(
              0,
              j === "Proximal" ? rad(s * -open) : 0,
              rad(-s * most * bend),
              "ZYX",
            ),
          ),
        );
    });
    const { thumb: t, cross = 0 } = arm;
    const thumb: [string, V3][] = [
      // The reference thumb of VRM is open by 42 degrees, so bring it closer to the shape of a relaxed hand
      ["ThumbMetacarpal", [18 * t, s * (12 + 6 * t), -s * (6 + 14 * t)]],
      ["ThumbProximal", [0, s * (4 + 30 * t), 0]],
      ["ThumbDistal", [0, s * 46 * t, 0]],
    ];
    const toTurn = ([x, y, z]: V3) =>
      new Quaternion().setFromEuler(new Euler(rad(x), rad(y), rad(z), "XYZ"));
    thumb.forEach(([j, e], i) => {
      const [x, y, z] = CROSSED[i];
      turn(name(j), toTurn(e).slerp(toTurn([x, s * y, s * z]), cross));
    });

    const foot = pose[`${side}Foot`];
    const hip = place(name("UpperLeg"));
    const thigh = origin(name("UpperLeg")).position.distanceTo(
      origin(name("LowerLeg")).position,
    );
    const shin = origin(name("LowerLeg")).position.distanceTo(
      origin(name("Foot")).position,
    );
    const ankle = origin(name("Foot")).position.clone();
    const ball = origin(name("Toes")).position.clone().sub(ankle);
    // When raising the heel, keep the base of the toes on the floor
    const sole = new Quaternion().setFromEuler(
      new Euler(rad(foot.heel), rad(s * foot.turn), 0, "YXZ"),
    );
    const flat = new Quaternion().setFromEuler(
      new Euler(0, rad(s * foot.turn), 0),
    );
    const target = ankle
      .add(vec(foot.at))
      .add(ball.clone().applyQuaternion(flat))
      .sub(ball.applyQuaternion(sole));
    const front = rad(s * (foot.turn + foot.knee));
    const leg = reach(
      hip,
      target,
      thigh,
      shin,
      new Vector3(Math.sin(front), 0, Math.cos(front)),
    );
    const down = (from: Vector3, to: Vector3) => {
      const y = from.clone().sub(to).normalize();
      const z = new Vector3(Math.sin(front), 0, Math.cos(front));
      // When the shin kicks up behind above horizontal, the forward direction flips, so flip it back
      const kicked = y.y < 0 && y.dot(z) > 0;
      z.addScaledVector(y, -z.dot(y)).normalize();
      if (kicked) z.negate();
      return basis(y.clone().cross(z), y, z);
    };
    face(name("UpperLeg"), down(hip, leg.mid));
    face(name("LowerLeg"), down(leg.mid, leg.end));
    face(name("Foot"), sole);
    // When the toes are raised, point the toes in the same direction as the sole too
    face(name("Toes"), foot.heel < 0 ? sole : flat);
  }
  return { local, world, at, short };
}
