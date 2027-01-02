# Motion

The single source of truth for how to make motions, and for what goes into a VRMA and what does not.

## Terms

- **VRMA (VRM Animation 1.0)**: The output file of a motion. It is glTF with the extension `VRMC_vrm_animation`, and stores movement for the bones that all VRMs share.
- **Motion set**: For each model, the combination of motion and expression for each role. The format is in "Motion set" below.

## VRMA limits

From the [specification](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_vrm_animation-1.0/README.md), the export follows these.

- The pose without any motion is the VRM T-pose.
- Bones move only by rotation. Only `hips` may have translation, and no bone may have scale.
- The eye bones (`leftEye`, `rightEye`) may not have movement.

## Using motions on models with different proportions

The export does not adapt a motion to the proportions of a model. On the playback side, `@pixiv/three-vrm-animation` scales the translation of the hips by the ratio of the hip heights of the VRMA and the model. For this reason, all models can basically share a VRMA.
Keep the horizontal movement of the hips to the sway of the weight in place. This is because the consuming app may show the body at a fixed position on the screen.

Only when a motion that touches the body or clothes does not fit a model with different proportions, export the same choreography with that model's bone lengths as a motion with a different `id`.

- In `characters/<name>/clips.ts`, add to the original motion only `model` (the model to take the bone lengths from) and the offsets of the wrist positions. Do not copy the choreography. When you fix the original motion, the remade motion changes with it.
- Wrist positions are measured from the chest bone. So if you only replace the bone lengths, the hands move up or down by the difference in the height of the chest bone. Decide the offsets so that the hand positions at the start match those of the idle motion, which plays a shared motion.
- The bone lengths of the shared motions are fixed in `tools/motion/shared-rest.json`. The shared motions do not change even when a shipped model is rebuilt.
- For the `id`, add a feature of the body to the original `id`. Do not use the name of the model. Another model with similar proportions can use it too, after you check it by eye.

## Making a motion

`tools/motion/` makes motions from code that contains key poses. There are 10 motions shared by all models, motions remade to fit a body ("Using motions on models with different proportions" above), and custom motions made to fit a character ("Making a custom motion" below). They are exported to `motions/<id>.vrma`. Write the shared motions in `tools/motion/clips.ts` on the tools side, and all other motions in `characters/<name>/clips.ts` on the project side. Those motions join the list when the file exports them as `CLIPS`. No outside material is included, so there are no limits on distribution.
The `id` is the name of the motion written in `clips.ts`, in lowercase with hyphens (Graceful Idle is `graceful-idle`).

These are the shared motions.

![List of motions](images/motions-3d.webp)

Top row from the left: Graceful Idle, Greeting Wave, Polite Bow, Soft Talking, Gentle Thinking. Bottom row from the left: Happy Clasp, Hair Tuck, Shy Cheeks, Check Time, Hand on Heart.

### Procedure

1. **Check whose motion it is and for which role.** Open Behavior and the Motions table of the character profile (`docs/business/<name>.md`), and the gesture samples. How the character stands, the speed, the size and "Never does" are the basis for the decisions from here on.
2. **Decide the key poses.** Split the motion into 3 to 6 key poses, such as the start, anticipation, peak and return, and write them with their times in `characters/<name>/clips.ts` of the character that uses the motion. Use the character's standing pose for the start and the end. Motions with the same standing pose all connect with each other.
3. **Write only what changes.** In each key pose, write only the items that change from the previous key pose.

   ```ts
   clip("Graceful Idle", 14, [
     [2.6, { head: [1, 7, 6], chest: [-3, 5, -5] }],   // 2.6 s: tilt the head
     [5.4, { hips: [-0.02, -0.005, 0.004], pelvis: [2, 3, -3.6] }], // move the weight to the right foot
   ])
   ```

4. **Export.** `ningyo motions:build` makes the VRMA files in `motions/`, and measures and shows the values below. If an arm does not reach the wrist position you wrote, `⚠` shows the motion, the second and the missing length. This makes the speed values jump, so fix it first.
5. **Look.** Play the motion in `ningyo viewer`, and line up all of them with `tools/shoot-motions.ts`. Always capture enlarged images of the places where a hand touches the face or the other hand.
6. **Fix.** If a value is out of range, look at the time and bone it shows, and fix the key poses before and after it.
7. Keep `motions/*.vrma` by the project's rules, and run `ningyo check` until it passes. It fails if the kept motions are not the same as what the current code exports. Only rounding errors that differ between Node.js builds are allowed (the tolerances are in `tools/motion/same.ts`). When you export again, the files of motions that differ only by rounding error do not change.
8. Add the motion to `characters/<name>/motions.json` of the model that uses it, with its role and expression (the format is in "Motion set" below).

### Writing poses

| Item | Meaning |
|---|---|
| `hips`, `pelvis` | The position (m) and direction (degrees) of the hips. The direction is [lean forward, turn left, tilt right] |
| `chest`, `head` | The direction of the chest relative to the hips, and of the head relative to the chest. The code splits them over the 3 spine bones, and over the neck and head |
| `left`, `right` | The wrist position (measured from the chest as the origin, in the direction of the chest), the direction of the fingertips and the palm, how far the elbow sticks out, the shoulder, and the bend of the fingers |
| `touch` (inside `left`, `right`) | Instead of a wrist position, decides the place for a fingertip or finger base from the bones of what it touches. The wrist is solved from the length of the hand, so the contact point does not change even when the size of the hand changes. It lasts until the next key pose with `at`, and during that time the hand does not come away even when breathing or head movement is added |
| `cross` (inside `left`, `right`) | In a closed hand, how far the thumb goes over the index and middle fingers (0 to 1). Used for a fist |
| `leftFoot`, `rightFoot` | The offset of the ankle, the direction of the toes, the heel, the direction of the knee |

- Do not write bone rotations. `rig.ts` solves the bend of the arms and legs from the targets for the hands and feet. The wrist positions are measured from the chest, so the hands follow when the body twists.
- Between key poses, the motion is connected with curves whose speed and acceleration do not break at the key poses (`timeline.ts`). Each part is delayed by 0 to 0.16 seconds, so that they start moving in the order hips, head, chest, arms, wrists, fingers.
- The third value of a key pose is the overshoot. It goes slightly past the pose, comes back and stops softly. Use 0.05 to 0.15. Too much looks like a bounce.
- Breathing and the sway of the weight are added to all motions automatically (`alive`). Add repeated movement such as waving with a formula, not with key poses.

### Rules

- Decide the standing pose and the habits from Behavior of the character profile. For a character who stands differently, decide another standing pose before you make the motions.
- The shared motions (`STAND` in `gentle.ts`) are all made with the way a gentle woman stands. The weight is on one leg, the hips and shoulders tilt in opposite directions, the knees are close together, and the elbows stay near the body. The fingers are straighter toward the index finger, and bend more and more toward the little finger.
- When you move a lowered hand to the front of the body, add a key pose that takes it around the outside of the body. If it moves straight, it passes through the thigh.
- Place the point a hand touches slightly outside the surface of the cloth or skin. If you place it with no margin, a small fix to the shape of the hand causes poke-through.
- Connect the direction of the hand as a rotation. If you connect it component by component, the wrist flips on the way.
- When an arm goes behind the head, pull the shoulder back too. If only the arm turns, the shoulder of the clothes folds and looks torn.
- Separate hands that lie on each other before you move them. When a hand goes toward the face, add one pose on the way, and take a path where the wrist does not bend sharply.
- In motions that bend deeply, such as a bow, make the return slower than the bend. While the body bends, the skirt sticks out to the front, so move the hands up and forward by that amount.
- The positions of the fingertips depend on the bone lengths of the model used when the motion was made. When you reuse it on a model with different proportions, check that the places where a hand touches the cheek, chin, clothes or the other hand have not shifted.

### Allowed ranges

The ranges are defined in `tools/motion/inspect.ts`. `model:pass` of the `motion` step checks the motions used in the motion set. For the shared motions, `clips.test.ts` also checks them where the tools are developed. "Distance between the knees" and "how much the hips and shoulders tilt in opposite directions" measure features of the shared way of standing, so they are not used for custom motions. Instead, custom motions are checked with the ranges of the character (`manner` in "Decision record").

| What is measured | Range |
|---|---|
| Difference between start and end | Less than 0.5 degrees |
| Sliding and sinking of a foot on the floor | Less than 6 cm per second, less than 2 mm |
| Joint speed and sudden change | Less than 400 degrees per second, less than 6,000 degrees per second squared |
| Wrist bend, forearm twist, elbow bend | Less than 75, 100, 155 degrees |
| How deep a hand goes into the core of the body | Less than 8 mm |
| Distance between the knees (only the shared way of standing) | Less than 14 cm |
| How much the hips and shoulders tilt in opposite directions (average; only the shared way of standing) | More than 1 degree |
| Ratio of the time in movement | More than 95% |

These ranges are checked for each motion on the model its bone lengths were taken from. On models with different proportions, the motions used in the motion set are checked with wider limits: 8 cm per second for foot sliding, 3 mm for sinking and 10 mm for a hand going into the body.
Besides these, `clips.test.ts` checks the following 2 things. Both need a finished VRM, so they run only where a VRM exists.

- Hands put together (`happy-clasp` and its remade versions): the distance between the bones of the middle fingertips is less than 3.5 cm.
- Motions in the motion set of a model that wears a skirt: the wrist and fingertip bones are more than 8 mm in front of the front surface of the swinging skirt.

## Making a custom motion

Play the shared motion on the model. If how the character stands, the speed, the size, the head tilt, how close the hands are, "Never does" or the contact with the clothes feels wrong in any way, always make a custom motion for that role. The procedure for telling is in the skill `ningyo:model-motion`.

- Write it in `characters/<name>/clips.ts` of the character that uses it. Import the parts from `@ningyo/motion/`. The standing pose with the hands close together is defined in `@ningyo/motion/gentle.ts`.
- Name the `id` after a feature of the pose (`side-fist`). Do not use the name of a model or a character.
- Before you write the key poses, decide the pose at the peak from the drawing and write it in `peak` ("Peak pose" below).
- Do not change the shared motions.

### Decision record

Record the decision for each role in `characters/<model name>/motions-review.json`. `ningyo run tools/motion/review.ts <model name>` reads it and decides whether the `motion` step passes.

```json
{
  "manner": { "rise": [0.3, 0.9], "tilt": [0, 1.5] },
  "roles": {
    "Greeting": { "use": "shared", "why": "reason" },
    "Bashful": {
      "use": "custom",
      "why": "reason",
      "manner": { "rise": [0.3, 0.65] },
      "peak": {
        "from": "gestures.png, frame 4: the right elbow is low and a little open, and the fingers are at the neck",
        "time": [1.15, 2.4],
        "left": { "lift": [5, 25], "spread": [0, 20] },
        "right": { "lift": [25, 50], "spread": [5, 30] },
        "reach": [{ "hand": "right", "to": "neck", "range": [100, 150] }]
      },
      "touch": [
        {
          "hand": "Hand:right@Index|Middle",
          "on": "Skin",
          "time": [1.15, 2.4],
          "gap": 2,
          "sink": 1.5,
          "past": { "bone": "neck", "least": 15 }
        }
      ]
    }
  }
}
```

| Item | Meaning |
|---|---|
| `roles` | Every role in `motions.json`. `use` is `shared` or `custom`, and `why` is which part of the character profile it fits or does not fit |
| `manner` | The ranges (lowest and highest) that every custom motion must stay in. They are Behavior turned into numbers. The names and units of the measured values are defined in `tools/motion/manner.ts` |
| `manner` inside `roles` | Ranges changed only for that role. Only the values written there are replaced |
| `peak` inside `roles` | The pose at the peak, decided from the drawing. Every custom motion needs it, including the idle motion. The items are in "Peak pose" below |
| `touch` inside `roles` | Where a hand stops while touching. `hand` and `on` are the surfaces that touch (`material:side@bone`), `time` is how long they touch (seconds), `gap` is the distance they may be apart, and `sink` is the depth they may sink (mm). When the hand goes around something, write in `past` the least amount (mm) it must go past the center line of the bone |

`review.ts` fails the step if any of the following is not met. It compares the table with the record even when there is no VRM.

- Every role in the Motions table of the character profile is in the motion set, with the same expression and strength.
- Every role has a decision and a reason, and `shared` or `custom` matches the actual motion.
- All motions, including the shared ones, stay in the "Allowed ranges" above with the bones of this model (using the wider limits for playing on a model with different proportions).
- At the places written in `touch`, the distance between the surfaces, the sinking and the amount past the center line stay within their limits for the whole time of contact (measured every 0.2 seconds; needs a VRM).
- Custom motions have a `peak`, and the pose stays within its ranges for the whole time of the peak.
- Custom motions are within the ranges of the character, and the directions of the head, chest and both arms differ by 20 degrees or more on average from the motions of other characters in the same role.

The 20 degrees was set slightly below the closest pair (thinking motions, 25 degrees) of the 7 pairs that looked like different people when their images were put side by side. **Even when the numbers pass, decide by the images side by side.**

### Peak pose

`peak` keeps the pose of the drawing while you fix other things, such as poke-through. **Decide the ranges from the drawing before you make the motion. Do not fit them to the values of the motion you have now.** If a value is outside its range, fix the motion, not the range. Change a range only when you read the drawing wrong, and write in `from` what you read.

| Item | Meaning |
|---|---|
| `from` | The drawing and the frame, and what you read there. For a role that is not drawn, the sentence of the character profile that decides the pose |
| `time` | From when to when the pose is held (seconds). Write the whole time it is held. Every frame in it is checked |
| `left`, `right` | The direction of each upper arm (degrees), measured in the direction of the chest. Write both arms, also the one that does nothing |
| `lift` inside them | The height of the elbow. 0 is straight down, and 90 is level with the shoulder |
| `spread` inside them | How far the elbow opens to the outside. 0 is straight below or in front of the shoulder, 90 is straight out to the side, and a negative value is toward the center of the body |
| `reach` | The distance (mm) from the bone of a hand (`hand`: `left` or `right`, measured at the wrist) to another bone (`to`, such as `head`, `neck` or `leftHand`). Write every hand that touches something or comes near it. Every hand in `touch` must be here too. Use `[]` only when no hand does |

Read the values from the drawing like this.

1. Mark the shoulder, the elbow and the wrist of each arm. Take the length of the upper arm from the turnaround, at the same scale, because in the gesture samples an arm that points to the front looks shorter.
2. Measure how far the elbow is below the shoulder, along the direction of the chest. That drop ÷ the length of the upper arm = cos(`lift`). If the elbow is above the shoulder, the drop is negative.
3. Measure how far the elbow is to the outside of the shoulder. That offset ÷ the length of the upper arm = sin(`spread`). Toward the center of the body, the offset is negative.
4. Measure the distance from the wrist to the place of the other bone, and turn it into mm with the height of the head: distance in the drawing ÷ head height in the drawing × head height of the model. The `head` bone is at the base of the skull, not in the middle of the face. A drawing does not show the depth, so add it from how far the hand is in front of the bone.
5. Make each range only as wide as the error of reading the drawing.

`review.ts` prints, for each range, the value closest to its ends or farthest outside it, with the time.

### When the peak pokes through

When something pokes through at the peak, fix it in this order. Do not give up the pose first.

1. **Fix the clothes.** Look at the weights, the shape and what the cloth collides with. The agent that makes the motion does not fix them. It stops and returns a handoff that names the step to go back to: `weights` for the weights and the swinging parts, `clothes` for the shape.
2. **Move the pose inside its ranges**, if it still pokes through.
3. **Keep the pose**, if both are not possible. Do not widen the ranges of `peak`. If what is left is over the limits, write it in `kept` of `checkStrain` with the reason (see [Visible poke-through](pipeline.md#visible-poke-through)), and in `journal.md`. Small poke-through under the limits may stay: do not bend the pose to remove it.

## Motion set

For each model, write in `characters/<name>/motions.json` which motion to play for which role and which expression to add.

| Item | Required | Meaning |
|---|---|---|
| `idle` | No | The idle motion |
| `motions` | Yes | Motions with the role names as keys. If there are none, make it empty (`{}`). `idle` cannot be used as a key |

The role names exist so that every model answers the same signal with its own motion. They are defined in [6. Motion design](character-design.md#6-motion-design).
The values of `idle` and of `motions` have the same form, and all 4 items are required.

| Item | Value |
|---|---|
| `id` | The motion to play. One of `motions/<id>.vrma`. Several models and roles may use the same motion. How to decide between a shared motion and a custom one is in "Making a custom motion" |
| `expression` | The expression to add. The name of an expression in the VRM of that model. For no expression, an empty string (`""`) |
| `exprWeight` | The strength of the expression. An integer from 0 to 100 (%). 0 for no expression, and 1 or more with an expression |
| `blink` | `auto` blinks as usual. `off` stops blinking only while the motion plays. Use it for expressions with closed eyes |

`model:pass` of the `motion` step checks that the motion set matches the Motions table of the character profile and that all the motions it uses exist. It does not check that the expression names are in the VRM, so play the motions in the viewer to confirm that.

Write which model shows which character in `characters/characters.json`. `tools/motion/review.ts` reads it to compare with the motions of other characters.

```json
[{ "id": "<character>", "name": "<name shown on the screen>", "variants": [{ "id": "standard", "name": "Standard", "model": "<folder name in characters/>" }] }]
```

List other models of the same character in `variants`. If the project uses other items, you may add them.

## Where each setting is defined

**Tuning means choosing good default values, not adding settings.** When you want to change a value, first consider whether changing the overall default is enough. Make a setting per motion only for things that really need a different value for each motion.

| Setting | Where it is defined |
|---|---|
| Bone rotations, hip translation, length | VRMA |
| Which motion belongs to which role, the idle motion | Motion set (`characters/<name>/motions.json`) |
| Expression, strength, whether to stop blinking | Motion set. Even for the same motion, the right values depend on the expressions of the model and on the character |
| Transition (fade) time, times around speech, how often to play | The consuming app. It keeps them as default values shared by all models |

- Do not put expressions into a VRMA. Mixing them with mouth movement and blinks is the job of the consuming app. If they are baked into the motion, they cannot be changed for each model.
- Match the expressions and strengths to the Motions table of the character profile. Decide the values of roles that are not in the table in the motion set.
- A motion you do not want to play can simply be left out of `motions`. There is no setting to enable or disable it.
