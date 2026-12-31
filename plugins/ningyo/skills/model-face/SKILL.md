---
name: model-face
description: Models a character's head shape, nose, mouth, eyebrows and expressions (emotions, blink, mouth shapes), and compares them with the head and expression references from many directions. Make the face, make expressions, blink, mouth shapes
argument-hint: "<name>"
---

# Face and expression modeling

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods is [Face](../../docs/sculpting.md#face-facepy) and [Expressions](../../docs/sculpting.md#expressions-lines-in-faces-of-linespy-movement-in-facepy). The steps are `head` and `expressions`, and `eyes` (`ningyo:model-eye`) comes between them. Do not make expressions until the `eyes` step has passed.

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS head` until it passes (in the `expressions` step, use `expressions`).
2. Open `face.png`. Enlarge it with `tools/sculpt/grid.py` and read the lines of the eyebrows, mouth and nose, and the edge of the eye opening.
3. In the `expressions` step, describe in words how the eyebrows, eyelids and mouth change in each frame of `expressions.png`.
4. In the character profile (the command above shows where it is), read how the character shows emotions, and "Never does".

## 2. Check the reference

1. In the lower row of `.tmp/$ARGUMENTS-check/fit-around.png`, look at the head reference from 8 directions. Note where the cheeks are flat and where the surface turns at the temples.
2. In the `expressions` step, open `fit-expressions.png`. For each expression, look at how far the cheeks and jaw move and how the eyelids close.
3. For each part, decide whether to follow the design sheets or the reference. How to divide them is defined in [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process). **Do not copy the shapes of the mouth and eyebrows from the reference.**

## 3. Create

1. **`head` step**: Make the table of the head shape from the draft of `ningyo run tools/sculpt/face_table.py characters/$ARGUMENTS/build/art.json characters/$ARGUMENTS/reference/head.npz`. Cut the eyes and the mouth open along the lines. The sclera, iris and lashes may be placeholder shapes that show their positions. Leave their refinement to the `eyes` step.
2. **`expressions` step**: Make the 5 emotions, the blink and the 5 mouth shapes. Measure with `ningyo model:check $ARGUMENTS expressions` after each one.
3. Decide what happens when a blink overlaps another expression (`overrideBlink`). Also decide how emotions that move the mouth a lot overlap with the mouth shapes (`overrideMouth`).

## 4. Verify

1. For the `head` step, run `ningyo model:pass $ARGUMENTS head` until it passes. For the `expressions` step, run `ningyo model:pass $ARGUMENTS expressions` until it passes.
2. Head: compare the top and bottom of `.tmp/$ARGUMENTS-check/reference-head.png` for each direction. The check looks only at the area from slightly above the eyebrows down, and in front of the ears. **Look in the images for holes at the top and back of the head and for tears under the chin.** Look especially from behind and below, and from 15 to 40 degrees below.
3. Expressions: in `reference-expressions.png`, look at the cheeks, jaw and closed eyes from diagonal and side views. Look for vertical creases beside the mouth, breaks in the line of the open mouth, fragments at the outer corners of the eyes, and a mouth that floats in a way you cannot see from the front. Also check that the smile with closed eyes and the blink look different at a glance, and that with `blinkLeft` and `blinkRight` only one eye closes and nothing breaks between the eyes.
4. Look at **overlaps between moving parts** in enlarged images. Even when each expression is good alone, combining them can cause flaws. Look at the gaze limits (up, down, left, right and diagonal) × emotions × blink (also partly closed), and at emotions × mouth shapes, from the front, diagonally, the side, above and below. Look for a cut-off iris, eyelids that poke through, a crushed mouth, and the inside of the head seen through the mouth. The check measures only some of the combinations and directions.
5. Finally, put `expressions.png` of `ningyo model:look $ARGUMENTS` next to `design/expressions.png`, and check that you can tell each expression at a glance.
