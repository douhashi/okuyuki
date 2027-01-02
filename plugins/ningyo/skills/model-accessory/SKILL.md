---
name: model-accessory
description: Makes the shape and color of a character's removable accessories (watch, glasses, hair ornament and so on) to match samples drawn in the art style of the design sheets, and compares them with the samples view by view. Make an accessory, fix an accessory, small ornament, watch, glasses, ribbon, hairpin
argument-hint: "<name>"
---

# Accessory modeling

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods is [Accessories](../../docs/sculpting.md#accessories-accessoriespy). The source of truth for the sample requirements is [Accessory samples](../../docs/character-design.md#accessory-samples).

There is no shared reference for accessories. **The sample takes the place of the reference.** Do not decide a shape from the words of the character profile alone when there is no sample.

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS accessories` until it passes.
2. Use the removable accessories in the character profile (the command above shows where it is) and the gesture sample `gestures.png`. Write down what the accessory is, where on the body it is attached, and which habit of the character touches it. If the character has no accessories, pass the `accessories` step to record it, and finish.
3. Check that there is one `design/accessory-<accessory>.png` for each accessory. If one is missing or differs from the profile, prepare it in "Check the reference" below.

## 2. Check the reference

1. If a sample is missing, check whether the project's `docs/development/pipeline.md` has a procedure for preparing design sheets. If it does, prepare the sample by that procedure.
2. If there is no procedure, report the missing samples and the requirements they must meet, and finish. Also report that `ningyo:character-art-brief` can write the instructions for drawing them.
3. Open the sample. Check that its art style (line color, number of shading levels, saturation) does not look out of place next to `face.png`. Check that you can read how the parts connect, the thickness, and the back side.
4. Write down where the frames disagree (such as a part that is flipped left to right), and decide which frame to follow. If the sample disagrees with the profile, prepare it again to follow the profile.

## 3. Create

1. Before you start, write a list of the parts from the sample in `journal.md`: name, size in mm, color, and where it touches the body. **Do not add parts that are not in the list, and do not leave out parts that are in it.**
2. In `accessories` of `art.json`, write the frames, scale and directions of the sample. Besides the front, always include a direction that shows the thickness and one that shows the back or the clasp. Leave out of the frame any place that changes to fit the body (such as the length of a band around the wrist). Write the reason for leaving it out in `journal.md`. Put the edge of the frame where both the sample and the model are cut off. If only one of them has its end inside the frame, the outline error jumps up.
   - Use `only` when the sample frame shows nothing but that material. Other materials are not removed from the sample side.
3. Work in this order: outer shape → thickness → joints between parts → color → fine patterns. Measure the colors from the sample. Do not choose them by eye.
4. If `swing-review.json` says that the accessory swings, attach its surface to the bone chain made in the `weights` step. If it should swing but has no chain, go back to `weights`: the record and the VRM must match.
5. After each fix, build with `ningyo model:build $ARGUMENTS` and measure with `ningyo run tools/sculpt/accessory_check.py`.

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS accessories` until it passes.
2. In `.tmp/$ARGUMENTS-check/accessory.png`, compare the sample, the model and the color difference for each direction. Even when the numbers pass, look for missing parts, gaps at the joints, and boards without thickness.
3. Use `tools/shoot-around.ts` or `tools/shoot.ts` to capture close-ups of the attached accessory from many directions. Look for places that stick into the body or hair, places that float, and places where the back side shows.
4. Apply the motions that touch the accessory and the motions that bend the place where it is attached, and capture them. Check whether it sinks in when the body bends.
5. Capture it also from far enough away to show the whole body. Check that the accessory does not look out of place in the art style of the body, and that you can tell what it is.
