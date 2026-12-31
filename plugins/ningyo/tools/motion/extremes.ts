// Extreme poses that are not in the list of motions (raised arms, crossed arms, squatting, twisting the neck, a deep bow and so on). Used to check that the weights and the swinging parts do not break outside the motions either.
// Usage: ningyo run tools/motion/extremes.ts <output folder> <model name>
// With .tmp/motions as the output folder, they appear in the motion list of the viewer. They are not motions to deliver, so do not put them in motions/.
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { idOf } from "./clips.ts";
import { STAND } from "./gentle.ts";
import { modelOf, restOf } from "./rest.ts";
import type { Arm, Rest, V3 } from "./rig.ts";
import { altered, bake, type Change, type Clip } from "./timeline.ts";
import { writeVrma } from "./vrma.ts";

/** Put both arms in symmetric positions. left is the shape of the left arm. */
const both = (left: Partial<Arm>): Change => {
  const flip = (v?: V3): V3 | undefined => v && [-v[0], v[1], v[2]];
  const right = structuredClone(left);
  for (const k of ["at", "fingers", "palm", "elbow"] as const) {
    const v = flip(left[k]);
    if (v) right[k] = v;
  }
  return { left, right };
};
const LOOSE = {
  curl: [0.12, 0.16, 0.2, 0.24] as Arm["curl"],
  fan: 3,
  thumb: 0.2,
};
/** The arms hanging at the sides of the body. Poses that move the neck or the hips a lot also start from here. */
const DOWN = both({
  ...LOOSE,
  at: [0.245, -0.36, 0.02],
  fingers: [0.05, -1, 0.06],
  palm: [-1, -0.05, 0],
  elbow: [0.3, 0, -1],
  shoulder: [0, 0],
});
const STRAIGHT: Change = {
  hips: [0, -0.004, 0],
  pelvis: [0, 0, 0],
  chest: [0, 0, 0],
  head: [0, 0, 0],
};

/** The name and the pose at the peak. It goes from standing to the pose in 0.8 seconds, and holds it until 2 seconds. */
const POSES: [string, Change][] = [
  ["Arms Down", {}],
  [
    "Arms Up",
    both({
      at: [0.2, 0.55, 0.02],
      fingers: [0.05, 1, 0],
      palm: [-1, 0, 0.2],
      elbow: [1, 0, 0],
      shoulder: [22, 0],
    }),
  ],
  [
    "Arms Wide",
    both({
      at: [0.52, 0.12, 0.02],
      fingers: [1, 0, 0],
      palm: [0, -1, 0],
      elbow: [0, -0.3, -1],
    }),
  ],
  [
    "Arms Forward",
    both({
      at: [0.13, 0.12, 0.46],
      fingers: [0, 0, 1],
      palm: [0, -1, 0],
      elbow: [1, -0.3, 0],
      shoulder: [0, 15],
    }),
  ],
  [
    "Arms Folded",
    {
      left: {
        at: [-0.075, -0.075, 0.175],
        fingers: [-0.96, 0.1, -0.1],
        palm: [0, 0.1, -1],
        elbow: [0.9, -0.8, 0.1],
        shoulder: [0, 10],
        curl: [0.2, 0.24, 0.28, 0.32],
        fan: 2,
        thumb: 0.3,
      },
      right: {
        at: [0.07, -0.045, 0.225],
        fingers: [0.96, 0.12, -0.1],
        palm: [0, 0.1, -1],
        elbow: [-0.9, -0.8, 0.1],
        shoulder: [0, 12],
        curl: [0.2, 0.24, 0.28, 0.32],
        fan: 2,
        thumb: 0.3,
      },
    },
  ],
  [
    "Elbows Bent",
    both({
      at: [0.21, 0.1, 0.13],
      fingers: [-0.1, 1, 0.1],
      palm: [-0.2, -0.1, 1],
      elbow: [0.4, -1, -0.1],
    }),
  ],
  [
    "Hand Behind Neck",
    {
      right: {
        at: [-0.1, 0.17, -0.06],
        fingers: [0.75, 0.3, -0.45],
        palm: [0.4, 0, 0.9],
        elbow: [-1, 0.1, 0.35],
        shoulder: [14, 0],
        curl: [0.2, 0.25, 0.3, 0.35],
      },
    },
  ],
  [
    "Squat",
    {
      hips: [0, -0.42, -0.06],
      pelvis: [18, 0, 0],
      chest: [16, 0, 0],
      head: [-20, 0, 0],
      leftFoot: { at: [0.03, 0, 0], turn: 18, knee: 8 },
      rightFoot: { at: [-0.03, 0, 0], turn: 18, knee: 8 },
      ...both({
        ...LOOSE,
        at: [0.12, -0.14, 0.36],
        fingers: [-0.5, -0.2, 1],
        palm: [-0.4, -1, 0],
        elbow: [1, -0.4, 0],
      }),
    },
  ],
  [
    "Deep Bow",
    {
      hips: [0, -0.02, -0.14],
      pelvis: [48, 0, 0],
      chest: [26, 0, 0],
      head: [16, 0, 0],
    },
  ],
  ["Look Left", { head: [0, 72, 0] }],
  ["Look Right", { head: [0, -72, 0] }],
  ["Look Down", { head: [38, 0, 0] }],
  ["Look Up", { head: [-38, 0, 0] }],
  ["Head Tilt", { head: [0, 0, 32] }],
  ["Waist Twist", { pelvis: [0, -12, 0], chest: [0, 48, 0] }],
  ["Side Bend", { chest: [0, 0, 28] }],
  [
    "Leg Raised",
    {
      hips: [0.05, -0.01, 0],
      rightFoot: { at: [0.02, 0.4, 0.3], turn: 4, heel: 30, knee: 0 },
      leftFoot: { at: [-0.02, 0, 0] },
    },
  ],
  [
    "On Tiptoe",
    {
      hips: [0, 0.05, 0],
      leftFoot: { heel: 40 },
      rightFoot: { heel: 40 },
    },
  ],
];

/** Make the extreme poses for a body with the bone lengths rest. */
export function extremes(rest: Rest) {
  const upright = altered(altered(STAND, STRAIGHT), DOWN);
  const flat = altered(upright, {
    leftFoot: { at: [0, 0, 0], turn: 8, heel: 0, knee: 0 },
    rightFoot: { at: [0, 0, 0], turn: 8, heel: 0, knee: 0 },
  });
  const clips: Clip[] = POSES.map(([name, change]) => ({
    name,
    model: "",
    length: 3,
    base: flat,
    keys: [
      [0.8, change],
      [2, change],
    ],
  }));
  // Shake the head quickly to the left and right. The hair follows late and swings the most
  clips.push({
    name: "Head Shake",
    model: "",
    length: 3,
    base: flat,
    keys: Array.from({ length: 9 }, (_, i): [number, Change] => [
      0.3 + i * 0.25,
      { head: [0, i % 2 ? -55 : 55, 0] },
    ]),
  });
  return clips.map((clip) => ({
    id: idOf(clip),
    vrma: writeVrma(clip.name, bake(rest, clip)),
  }));
}

if (import.meta.main) {
  const [out, model] = process.argv.slice(2);
  if (!out || !model)
    throw new Error(
      "Usage: ningyo run tools/motion/extremes.ts <output folder> <model name>",
    );
  mkdirSync(out, { recursive: true });
  for (const { id, vrma } of extremes(restOf(modelOf(model))))
    writeFileSync(join(out, `${id}.vrma`), vrma);
  console.log(out, POSES.length + 1, "motions");
}
