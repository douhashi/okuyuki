// The shared motions. The custom motions of a character are in characters/<name>/clips.ts, and list.ts adds them. The consuming app shows the body from the hips up, so the motions are made mainly with the upper body and the expression of the hands.
//
// Rules for a feminine look:
// - Put the weight on one foot, and tilt the hips and the shoulders in opposite directions. Keep the knees together and stand narrow.
// - Keep the arms close to the sides, and move the hands in small movements near the body. The index finger is the straightest, and the fingers bend more toward the little finger.
// - The head moves first, and the chest, arms, wrists and fingers follow in that order with a delay. The hands move in arcs and slow down before they stop.
import { FOLDED, standing } from "./gentle.ts";
import { SHARED_BODY } from "./rest.ts";
import { SIDES } from "./rig.ts";
import { during } from "./shape.ts";
import type { Clip } from "./timeline.ts";

/** The id of a motion. It becomes the file name, and motion sets refer to the motion by it. */
export const idOf = ({ name }: Clip) => name.toLowerCase().replaceAll(" ", "-");

const clip = standing(SHARED_BODY);

/** The motions used on any body. They are made with a calm way of standing. */
export const SHARED: Clip[] = [
  // Waiting: tilt the head, slowly move the weight to the right foot, and return
  clip("Graceful Idle", 14, [
    [2.6, { head: [1, 7, 6], chest: [-3, 5, -5] }],
    [
      5.4,
      {
        hips: [-0.02, -0.005, 0.004],
        pelvis: [2, 3, -3.6],
        chest: [-3, -2, 5],
        head: [3, -5, -4],
        leftFoot: { knee: -14 },
        rightFoot: { knee: -8 },
      },
    ],
    [8.2, { head: [0, -8, -6], chest: [-3.5, -4, 5.5] }],
    [
      11,
      {
        hips: [0.012, -0.004, 0],
        pelvis: [2, -3, 3],
        chest: [-3, 2, -4.4],
        head: [3, 3, 4],
      },
    ],
  ]),
  // Greeting: a small wave of the hand beside the face
  clip(
    "Greeting Wave",
    4.8,
    [
      [
        0.45,
        {
          head: [0, -2, 5],
          right: {
            at: [-0.13, -0.09, 0.225],
            fingers: [0.25, 0.75, 0.6],
            palm: [0.55, 0.1, -0.8],
            elbow: [-0.6, -1, -0.1],
          },
        },
      ],
      [
        1.05,
        {
          hips: [0.022, -0.004, 0],
          pelvis: [1, -3, 4.5],
          chest: [-4, 1, -7],
          head: [-1, -3, 9],
          right: {
            at: [-0.205, 0.165, 0.165],
            fingers: [-0.12, 1, 0.1],
            palm: [0.12, 0, 1],
            elbow: [-0.55, -1, 0.05],
            shoulder: [3, 4],
            curl: [0.04, 0.06, 0.1, 0.14],
            fan: 9,
            thumb: 0.05,
          },
        },
      ],
      [3.25, { head: [1, 0, 7], chest: [-4, 2, -6] }],
      [
        3.9,
        {
          head: [3, 1, 4],
          right: {
            at: [-0.13, -0.08, 0.225],
            fingers: [0.45, 0.5, 0.75],
            palm: [0.35, -0.4, -0.8],
            shoulder: [0, 3],
            curl: [0.12, 0.18, 0.24, 0.3],
            fan: 4,
            thumb: 0.18,
          },
        },
      ],
    ],
    (t, pose) => {
      const k = during(t, 1.0, 3.35, 0.4);
      const w = Math.sin(2 * Math.PI * 1.75 * (t - 1.0));
      pose.right.fingers[0] += 0.34 * w * k;
      pose.right.at[0] += 0.02 * w * k;
      pose.head[2] += 1.2 * Math.sin(2 * Math.PI * 0.875 * (t - 1)) * k;
    },
  ),
  // Bow: with the hands on top of each other, slowly bend from the hips. Return more slowly than bending
  clip(
    "Polite Bow",
    4.8,
    [
      [0.35, { head: [-1, 0, 1], chest: [-4, 1, -2], pelvis: [1, -2, 1.5] }],
      [
        1.45,
        {
          hips: [0.004, -0.012, -0.06],
          pelvis: [19, 0, 0],
          chest: [11, 0, 0],
          head: [9, 0, 0],
          left: { at: [0.05, -0.262, 0.166], elbow: [0.8, -0.35, -0.7] },
          right: { at: [-0.055, -0.246, 0.186], elbow: [-0.8, -0.35, -0.7] },
        },
      ],
      [2.25, { pelvis: [20, 0, 0], chest: [11.5, 0, 0], head: [10, 0, 0] }],
      [
        3.75,
        {
          hips: [0.012, -0.004, 0],
          pelvis: [2, -3, 2.5],
          chest: [-3, 2, -4],
          head: [0, 1, 5],
          left: { at: [0.05, -0.222, 0.166], elbow: [0.85, -0.45, -0.5] },
          right: { at: [-0.055, -0.206, 0.186], elbow: [-0.85, -0.45, -0.5] },
        },
      ],
    ],
    // While bending, keep the hands above the skirt, which sticks out in front
    (t, pose) => {
      const k = during(t, 0.5, 3.5, 0.9);
      for (const side of SIDES) {
        pose[side].at[1] += 0.05 * k;
        pose[side].at[2] += 0.07 * k;
      }
    },
  ),
  // Talking: open one hand to show something, make a small shape with both hands, and bring them together in front of the chest
  clip(
    "Soft Talking",
    9,
    [
      [0.5, { head: [2, -5, 4] }],
      [
        1.2,
        {
          chest: [-2, -3, -5],
          head: [1, -6, 6],
          right: {
            at: [-0.165, -0.115, 0.235],
            fingers: [-0.3, 0.22, 0.95],
            palm: [0.3, 0.95, 0.05],
            elbow: [-0.55, -1, -0.35],
            curl: [0.08, 0.16, 0.24, 0.32],
            fan: 7,
            thumb: 0.1,
          },
        },
      ],
      [
        2.3,
        {
          head: [4, -2, 2],
          right: { at: [-0.15, -0.085, 0.245], fingers: [-0.1, 0.35, 0.92] },
        },
      ],
      [
        3.4,
        {
          chest: [-3, 4, -4],
          head: [0, 5, -3],
          left: {
            at: [0.12, -0.1, 0.235],
            fingers: [-0.25, 0.42, 0.88],
            palm: [-0.85, 0.45, -0.2],
            elbow: [0.6, -1, -0.35],
            curl: [0.1, 0.18, 0.26, 0.34],
            fan: 6,
            thumb: 0.1,
          },
          right: {
            at: [-0.12, -0.1, 0.235],
            fingers: [0.25, 0.42, 0.88],
            palm: [0.85, 0.45, -0.2],
          },
        },
      ],
      [
        4.5,
        {
          head: [5, 3, -5],
          left: { at: [0.145, -0.07, 0.235], fingers: [-0.1, 0.5, 0.85] },
          right: { at: [-0.145, -0.07, 0.235], fingers: [0.1, 0.5, 0.85] },
        },
      ],
      [
        5.6,
        {
          chest: [-3, 1, -5],
          head: [1, -3, 5],
          left: {
            at: [0.052, -0.09, 0.215],
            fingers: [-0.6, 0.55, 0.6],
            palm: [-0.55, -0.15, -0.8],
            curl: [0.2, 0.28, 0.34, 0.4],
            fan: 3,
          },
          right: {
            at: [-0.066, -0.072, 0.247],
            fingers: [0.62, 0.55, 0.55],
            palm: [0.55, -0.15, -0.8],
            curl: [0.16, 0.24, 0.32, 0.4],
            fan: 3,
          },
        },
      ],
      [6.9, { head: [5, 1, 3], chest: [-2, 2, -5] }],
      [
        8,
        {
          head: [2, 1, 4],
          ...structuredClone(FOLDED),
        },
      ],
    ],
    (t, pose) => {
      // Small nods that go with the words
      const k = during(t, 0.8, 7.6, 0.6);
      pose.head[0] +=
        k *
        (1.6 * Math.sin(2 * Math.PI * 0.62 * t) +
          0.9 * Math.sin(2 * Math.PI * 1.1 * t));
    },
  ),
  // Thinking: support the right elbow with the left hand, and put the right index finger on the chin
  clip("Gentle Thinking", 8, [
    [0.4, { head: [3, 4, 0], right: { at: [-0.075, -0.18, 0.215] } }],
    [
      1.5,
      {
        hips: [0.02, -0.005, 0],
        pelvis: [2, -5, 4.5],
        chest: [-2, 3, -6],
        head: [-1, -6, 8],
        left: {
          at: [-0.012, -0.105, 0.17],
          fingers: [-0.96, 0.12, 0.05],
          palm: [-0.05, 0.42, -0.9],
          elbow: [0.9, -0.6, -0.3],
          curl: [0.3, 0.34, 0.38, 0.42],
          fan: 3,
          thumb: 0.3,
        },
        right: {
          at: [-0.076, 0.13, 0.136],
          fingers: [0.42, 0.88, -0.2],
          palm: [0.62, -0.42, -0.66],
          elbow: [-0.42, -1, 0.12],
          shoulder: [1, 6],
          curl: [0.1, 0.62, 0.74, 0.8],
          fan: 2,
          thumb: 0.55,
        },
      },
    ],
    [3.2, { head: [-5, -9, 9], chest: [-3, 1, -6] }],
    [4.9, { head: [-3, 5, 6], chest: [-2, 4, -6] }],
    [6.1, { head: [3, 2, 7], right: { curl: [0.16, 0.62, 0.74, 0.8] } }],
    [
      7.0,
      {
        head: [2, 1, 5],
        left: { ...structuredClone(FOLDED.left), at: [0.062, -0.19, 0.16] },
        right: {
          ...structuredClone(FOLDED.right),
          at: [-0.085, -0.12, 0.225],
        },
      },
    ],
  ]),
  // Happy: put both hands together in front of the chest, lift the heels and bounce a little
  clip(
    "Happy Clasp",
    5,
    [
      [
        0.35,
        {
          hips: [0.008, -0.026, 0],
          chest: [2, 1, -2],
          head: [6, 0, 2],
          left: { at: [0.085, -0.16, 0.185] },
          right: { at: [-0.09, -0.15, 0.205] },
        },
      ],
      [
        0.7,
        {
          left: {
            at: [0.075, -0.05, 0.2],
            fingers: [-0.55, 0.45, 0.62],
            palm: [-0.75, -0.25, -0.6],
          },
          right: {
            at: [-0.075, -0.05, 0.205],
            fingers: [0.55, 0.45, 0.62],
            palm: [0.75, -0.25, -0.6],
          },
        },
      ],
      [
        1.05,
        {
          hips: [0.006, 0.02, 0.012],
          pelvis: [1, 0, 1],
          chest: [-6, 0, -3],
          head: [-4, 0, 7],
          left: {
            at: [0.036, 0.018, 0.205],
            fingers: [-0.1, 0.92, 0.32],
            palm: [-1, -0.08, 0.02],
            elbow: [0.8, -0.8, -0.15],
            shoulder: [5, 5],
            curl: [0.06, 0.07, 0.08, 0.1],
            fan: 2,
            thumb: 0.1,
          },
          right: {
            at: [-0.036, 0.018, 0.205],
            fingers: [0.1, 0.92, 0.32],
            palm: [1, -0.08, 0.02],
            elbow: [-0.8, -0.8, -0.15],
            shoulder: [5, 5],
            curl: [0.06, 0.07, 0.08, 0.1],
            fan: 2,
            thumb: 0.1,
          },
          leftFoot: { heel: 17, knee: -12 },
          rightFoot: { heel: 17, knee: -12 },
        },
      ],
      [
        1.5,
        {
          hips: [0.01, -0.01, 0.002],
          chest: [-3, 0, -5],
          head: [1, 2, 10],
          leftFoot: { heel: 0 },
          rightFoot: { heel: 0 },
        },
      ],
      [2.4, { chest: [-4, 3, -1], head: [0, 3, 4] }],
      [3.3, { chest: [-3, -2, -5], head: [0, -2, 9] }],
      [
        3.75,
        {
          left: {
            at: [0.075, -0.09, 0.19],
            fingers: [-0.55, 0.45, 0.62],
            palm: [-0.75, -0.25, -0.6],
          },
          right: {
            at: [-0.075, -0.08, 0.215],
            fingers: [0.55, 0.45, 0.62],
            palm: [0.75, -0.25, -0.6],
          },
        },
      ],
      [
        4.3,
        {
          ...structuredClone(FOLDED),
          head: [2, 1, 5],
          leftFoot: { knee: -6 },
          rightFoot: { knee: -16 },
        },
      ],
    ],
    (t, pose) => {
      const k = during(t, 1.5, 3.4, 0.4);
      const w = Math.sin(2 * Math.PI * 1.15 * (t - 1.5));
      pose.hips[1] += 0.006 * w * k;
      pose.left.at[1] += 0.006 * w * k;
      pose.right.at[1] += 0.006 * w * k;
    },
  ),
  // Tucking the hair behind the ear: pick up the hair at the side with the fingertips and move it behind the ear
  clip("Hair Tuck", 5.6, [
    [0.4, { head: [3, 3, -2], right: { at: [-0.085, -0.17, 0.215] } }],
    [
      1.25,
      {
        hips: [0.02, -0.004, 0],
        chest: [-3, 5, -6],
        head: [5, 6, -7],
        right: {
          at: [-0.15, 0.19, 0.145],
          fingers: [0.18, 0.9, -0.28],
          palm: [0.85, -0.2, -0.45],
          elbow: [-0.75, -0.9, 0.25],
          shoulder: [4, 6],
          curl: [0.12, 0.2, 0.3, 0.4],
          fan: 5,
          thumb: 0.3,
        },
      },
    ],
    [
      2.05,
      {
        head: [5, 8, -9],
        right: {
          at: [-0.166, 0.212, 0.09],
          fingers: [0.24, 0.84, -0.5],
          palm: [0.9, -0.1, -0.35],
          elbow: [-0.9, -0.7, 0.2],
          curl: [0.18, 0.28, 0.38, 0.46],
        },
      },
    ],
    [
      2.75,
      {
        head: [3, 5, -6],
        right: {
          at: [-0.186, 0.1, 0.105],
          fingers: [0.3, 0.92, -0.12],
          curl: [0.12, 0.2, 0.28, 0.36],
        },
      },
    ],
    [
      3.2,
      {
        right: {
          at: [-0.18, 0.01, 0.165],
          fingers: [0.3, 0.8, 0.45],
          palm: [0.75, -0.4, -0.5],
        },
      },
    ],
    [
      3.7,
      {
        chest: [-3, 3, -5],
        head: [1, -1, 6],
        right: {
          at: [-0.16, -0.08, 0.2],
          fingers: [0.5, 0.35, 0.75],
          palm: [0.4, -0.55, -0.6],
          elbow: [-0.7, -0.9, -0.3],
          shoulder: [0, 3],
          curl: [0.12, 0.18, 0.24, 0.3],
          fan: 4,
          thumb: 0.2,
        },
      },
    ],
  ]),
  // Shy: put both hands on the cheeks and twist the body a little to the left and right
  clip(
    "Shy Cheeks",
    6.4,
    [
      [
        0.4,
        {
          head: [6, 4, 2],
          left: { at: [0.07, -0.18, 0.175] },
          right: { at: [-0.075, -0.17, 0.205] },
        },
      ],
      [
        1.3,
        {
          hips: [0.012, -0.012, 0],
          pelvis: [3, 0, 3],
          chest: [3, 3, -4],
          head: [9, 3, 6],
          left: {
            at: [0.09, 0.145, 0.12],
            fingers: [-0.06, 0.96, -0.2],
            palm: [-0.72, 0.1, -0.66],
            elbow: [0.45, -1, 0.1],
            shoulder: [4, 7],
            curl: [0.1, 0.14, 0.2, 0.26],
            fan: 4,
            thumb: 0.15,
          },
          right: {
            at: [-0.09, 0.145, 0.12],
            fingers: [0.06, 0.96, -0.2],
            palm: [0.72, 0.1, -0.66],
            elbow: [-0.45, -1, 0.1],
            shoulder: [4, 7],
            curl: [0.1, 0.14, 0.2, 0.26],
            fan: 4,
            thumb: 0.15,
          },
          leftFoot: { knee: -20, turn: 2 },
          rightFoot: { knee: -24, turn: 4 },
        },
      ],
      [2.5, { chest: [3, -5, 2], head: [8, -3, -5] }],
      [3.7, { chest: [2, 5, -4], head: [7, 3, 6] }],
      [
        4.2,
        {
          left: {
            at: [0.095, 0, 0.19],
            fingers: [-0.55, 0.45, 0.62],
            palm: [-0.75, -0.25, -0.6],
          },
          right: {
            at: [-0.1, 0.01, 0.215],
            fingers: [0.55, 0.45, 0.62],
            palm: [0.75, -0.25, -0.6],
          },
        },
      ],
      [
        4.7,
        {
          chest: [-1, 1, -4],
          head: [5, 2, 6],
          ...structuredClone(FOLDED),
          leftFoot: { knee: -10, turn: 6 },
          rightFoot: { knee: -18, turn: 10 },
        },
      ],
    ],
    (t, pose) => {
      const k = during(t, 1.1, 4.2, 0.5);
      pose.pelvis[1] += 5 * k * Math.sin((2 * Math.PI * (t - 1.3)) / 2.4);
    },
  ),
  // Checking the time: bring the left wrist closer, put the right fingertips on the cuff and look down
  clip("Check Time", 5.6, [
    [0.35, { head: [4, 2, 1] }],
    [
      1.2,
      {
        chest: [0, 4, -4],
        head: [15, 6, 3],
        left: {
          at: [0.012, -0.03, 0.238],
          fingers: [-0.97, 0.12, 0.05],
          palm: [0.02, -0.72, -0.62],
          elbow: [0.9, -0.55, -0.15],
          shoulder: [1, 6],
          curl: [0.22, 0.28, 0.34, 0.4],
          fan: 2,
          thumb: 0.3,
        },
        right: {
          at: [-0.075, -0.082, 0.262],
          fingers: [0.9, 0.36, -0.02],
          palm: [-0.1, 0.5, -0.8],
          elbow: [-0.8, -0.75, -0.2],
          curl: [0.14, 0.3, 0.42, 0.5],
          fan: 3,
          thumb: 0.3,
        },
      },
    ],
    [2.7, { head: [16, 7, 4] }],
    [3.4, { head: [2, 0, 6], chest: [-2, 3, -5] }],
  ]),
  // Accepting a request: put the right hand on the chest and bow lightly
  clip("Hand on Heart", 5, [
    [0.4, { head: [1, -2, 4] }],
    [
      1.2,
      {
        chest: [-3, 2, -5],
        head: [1, -2, 7],
        right: {
          at: [-0.088, 0.012, 0.168],
          fingers: [0.9, 0.36, -0.06],
          palm: [0.06, -0.05, -1],
          elbow: [-0.85, -0.7, -0.05],
          shoulder: [0, 6],
          curl: [0.06, 0.09, 0.13, 0.18],
          fan: 5,
          thumb: 0.05,
        },
      },
    ],
    [2.2, { pelvis: [7, -2, 2], chest: [4, 1, -3], head: [9, 0, 5] }],
    [3.3, { pelvis: [2, -4, 3.5], chest: [-3, 3, -5], head: [0, 0, 8] }],
  ]),
];
