---
name: model-body
description: Models a character's bare-skin parts (neck, forearms, legs) and the shapes of the clothes and shoes, and compares them with the body reference from many directions. Make the body, make the clothes, skirt, shoes
argument-hint: "<name>"
---

# Body and clothes modeling

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods is [Choosing how to make a surface](../../docs/sculpting.md#choosing-how-to-make-a-surface), [Bones](../../docs/sculpting.md#bones-skeletonpy) and [Body and clothes](../../docs/sculpting.md#body-and-clothes-bodypy). Pass the steps one at a time, in the order `skin` → `clothes`. The `hand` step ([`ningyo:model-hand`](../model-hand/SKILL.md)) comes between them.

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS skin` until it passes (in the `clothes` step, use `clothes`).
2. Open `turnaround.png`. For each part, write down where skin is visible, how the cloth overlaps, the thickness, the shape of the hem, the wrinkles and the pleats.
3. Read the width and depth at each height with `ningyo run tools/sculpt/measure.py characters/$ARGUMENTS/build/art.json 25`. Read the collar, cuffs, hem and ankles again every 5 mm.

## 2. Check the reference

1. Open `.tmp/$ARGUMENTS-check/fit.png` and `fit-around.png`, and look at the difference between the lines of the body reference and the lines of the clothes. If they do not exist, make them with `ningyo model:reference $ARGUMENTS`.
2. Note where the body pushes out the most under the clothes (chest, hips, shoulder tips, knees). Place the clothes outside these places.
3. In `body.parts` of `art.json`, add each part you will make as `skin` or `clothes`. A part that is not listed there is not checked.

## 3. Create

1. **`skin` step**: Make the neck and upper chest, the forearms and the legs. The most reliable shape comes from starting at the surface of the body reference.
2. **`clothes` step**: Start with the innermost garment and work outward, without patterns. Copy the cross-section tables from the measured tables. Where a cape or another upper garment hides the cloth below, draw that cloth in ([Lower cloth hidden by upper cloth](../../docs/sculpting.md#lower-cloth-hidden-by-upper-cloth)).
3. In `body.apart` of `art.json`, write the pairs of parts that must not touch (such as a lining and the leg inside it, or a jacket and the garment under it), by material name. For the pairs you write, poke-through is measured in the checks from the clothes step on. Pairs you do not write are not measured, so check them in the images.
4. Build with `ningyo model:build $ARGUMENTS`, and measure only the part you fixed with `ningyo model:check $ARGUMENTS <part>`.

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS skin` until it passes. When the `hand` step has passed too, make the clothes and run `ningyo model:pass $ARGUMENTS clothes`.
2. Look at all 16 directions in `.tmp/$ARGUMENTS-check/reference.png`. In the diagonal views and the views from above and below, look for places where the line cuts into the body reference, places that suddenly become angular, and places that differ between left and right.
3. In the difference images of `art.png`, check at which heights the red and blue bands appear, in all 4 views.
