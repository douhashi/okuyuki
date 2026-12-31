---
name: model-eye
description: Refines the shapes and textures of a character's eyes (edge of the eye opening, sclera, iris, highlights, eyelashes, eyelid crease), and compares them with the head reference and the face design sheet from many directions. Make the eyes, fix the eyes, iris, eyelashes, double eyelid, cross-eyed, gaze looks off
argument-hint: "<name>"
---

# Eye modeling

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods is [Eyes](../../docs/sculpting.md#eyes-facepy-face_artpy).

This skill covers the shape of the open eye and the shapes in its textures, and nothing more. How the eye closes and the eye lines for each emotion belong to `expressions` (`ningyo:model-face`). Matching the colors with the other parts, and the materials, belong to `texture` (`ningyo:model-paint`).

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS eyes` until it passes.
2. Open `face.png` and enlarge the eye that is not hidden by hair with `tools/sculpt/grid.py`. Read the edge of the eye opening, the lash band, the lash tips, the eyelid crease, the edge of the iris, the pupil and the highlights.
3. Describe in words the corner at the outer end of the eye, and the number, direction and thickness of the lash tips. These are easily rounded off when you copy the lines.
4. Check the impression of the eyes in Appearance and Behavior of the character profile (the command above shows where it is).

## 2. Check the reference

1. In the lower row of `.tmp/$ARGUMENTS-check/fit-around.png`, look at the eyes of the head reference from 8 directions. Note which way the iris surface faces, the depth of the inner and outer corners, and how far the lashes stand away from the skin.
2. Copy only the depth and the facing direction from the reference. For the eye lines, the size of the iris and the shape of the lashes, follow the design sheets.

## 3. Create

1. Work in this order: edge of the eye opening → the sphere that carries the sclera and iris → lashes and eyelid crease → textures of the iris and highlights. Do not fix the iris texture before the position of the sphere is settled.
2. After each fix, build with `ningyo model:build $ARGUMENTS` and measure with `tools/sculpt/eye_check.py`.
3. After you fix the eyes, rebuild the expressions and look at them too. The edge of the eye, the lashes and the sclera are the base shapes of the closing movement.

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS eyes` until it passes. If you fixed a model that had already passed up to `expressions`, also run `ningyo model:check $ARGUMENTS expressions` until it passes.
2. Enlarge `.tmp/$ARGUMENTS-check/eye.png`. From the top, compare "model with textures, model in part colors, reference" for each direction. At the bottom, compare them side by side at the same size as the design sheet. Look for the following.
   - In diagonal and side views, places where the iris sinks into the eye, and white gaps between the iris and the lashes
   - Places where the lashes float off the skin, places where they bend at the temple, and lash tips that became thick corners
   - Places where the bottom of the iris is cut flat by the eyelid
3. With `tools/shoot.ts`, capture the eyes with the gaze turned to its limits, from the front, diagonally, above and below (`gaze=1`). Check that the eyes do not become cross-eyed, turn outward, or show only the sclera.
4. Capture the model also from far enough away to show the whole body. Check that you can tell where it is looking and what the eyes express. If the eyes look cold or sleepy, judge by comparing with the impression in the profile.
