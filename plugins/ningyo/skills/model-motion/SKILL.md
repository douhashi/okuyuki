---
name: model-motion
description: Decides the motions that fit a character's design sheets and personality (idle, greeting, happy and so on), makes custom motions for the roles that feel wrong, and checks them with numbers and images. Make motions, motion, idle motion, the motion does not feel like the character, fix a gesture
argument-hint: "<name>"
---

# Motion

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods, the ranges and the format of the records is [`motion.md`](../../docs/motion.md).

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS motion` until it passes.
2. Read Behavior, "Never does" and the Motions table of the character profile (the command above shows where it is), and the gesture samples. If the samples and the table disagree, follow the table.
3. Put the way this character moves into words and numbers.

   | What to decide | What to turn into numbers |
   |---|---|
   | How they stand | Distance between the hands, distance between the knees, tilt of the shoulder line |
   | Speed | Seconds to reach the peak, seconds to return |
   | Size | How high the hands are raised, how far the elbows are from the body, number of gestures in one motion |
   | How they stop | Seconds of holding still, whether they bounce or ease |
   | Head | Tilt angle, number of nods |

4. Write down what needs care because of the clothes and the build (sleeves, wide hems, long hair, accessories on the wrist).

## 2. Check the reference

1. The references for motions are the shared motions and the motions of other characters. For each role in the profile, **play the motion on this model** and capture it (`ningyo run tools/shoot-motions.ts .tmp/$ARGUMENTS-motions $ARGUMENTS`).
2. For each role, look for what feels wrong with the table below. **If even one row applies, always make a custom motion.** Do not settle for changing only the times or the hand positions.

   | What to look at | It feels wrong when |
   |---|---|
   | How they stand | Where the hands rest, the distance between the feet or the shoulder line at the start and end differs from the profile |
   | Speed and pauses | Slower or faster than the personality. Pauses are too long or too short |
   | Size | The height or spread of the hands is more reserved or more exaggerated than the profile |
   | Head tilt | A character who does not tilt their head tilts it, or the reverse |
   | How close the hands are | A character who keeps their hands apart brings them close or puts them together, or the reverse |
   | Never does | Even one thing in "Never does" of the profile applies |
   | Contact with the clothes or the build | A hand goes into a sleeve, hem, hair or accessory, does not reach, or floats in the air |
   | Telling them apart | Next to the same role of another character, with the face and clothes hidden, they look like the same person |

3. If the idle motion feels wrong, it is a sign that the standing pose is different. Decide the character's own standing pose, and make **every role** with that pose. If you mix poses, the character turns into another person where the motions join.
4. Write the decision and the reason for each role in `characters/$ARGUMENTS/motions-review.json`.
5. For each custom role, read the height and the opening of both elbows and the distance of the hands from the gesture samples, and write them in `peak`. Follow [Peak pose](../../docs/motion.md#peak-pose). Do this before you make the motion, and do not fit the ranges to the motion afterwards.

## 3. Create

1. Start with the idle motion and settle the standing pose. Next, make the role that shows the character's personality the most.
2. Write the key poses. Where a hand touches the face, an arm or the neck, decide the contact point from the bones. Follow [Writing poses](../../docs/motion.md#writing-poses) and [Rules](../../docs/motion.md#rules). Where a hand stops while touching, write it in `touch` of `motions-review.json` (the limit for the gap is about 2 mm or less).
3. Export each motion with `ningyo run tools/motion/build.ts .tmp/<folder> <motion id>`, look at the values and fix it.
4. When all are ready, export them with `ningyo motions:build`, and write them in `characters/$ARGUMENTS/motions.json` with the expressions and strengths given in the table of the profile. Also check that the files of other motions have not changed.
5. For a model with a poke-through check, look at the values with `REPORT=1 ningyo test characters/$ARGUMENTS/`. Put a hand and the sleeve of the opposite arm in `pairs` too. The limits are in [Visible poke-through](../../docs/pipeline.md#visible-poke-through). If something pokes through at the peak, fix it in the order of [When the peak pokes through](../../docs/motion.md#when-the-peak-pokes-through).

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS motion` until it passes.
2. For each motion, capture a sequence of at least 8 frames from the front and from 45 degrees, put them side by side (`PARTS`, `TURNS`, `ORBIT`), and look at the rise, the peak and the return in order.
3. Compare the peak with the gesture samples, also when the values of `peak` pass. Look at the hands, fingers, sleeves, chin, back of the neck and accessories enlarged and from many directions. A hand that seems to touch from the front may still be apart. Look at the back of the neck from 135, 180 and 225 degrees, and at the chin from the front, diagonally and below. For a closed hand, also check that the background does not show between the fingers.
4. Put the sequence next to the sequences of other characters in the same role. **If they do not look like different people, make the motion again, even when the numbers pass.**
5. In `ningyo viewer`, play from the idle motion into the motion and back to the idle motion. Check that nothing looks frozen or mechanical.
6. Give the agent who checks the work the locations of the sequence images, the enlarged peaks and the side-by-side images.
