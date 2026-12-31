---
name: model-paint
description: Makes the textures of a character's skin, irises, clothes and hair and the materials for shading and outlines, and compares them with the colors of the design sheets. Paint colors, fix textures, eye color, shading, outline, materials
argument-hint: "<name>"
---

# Textures and materials

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods is [Textures](../../docs/sculpting.md#textures-face_artpy-dress_artpy-hairpy) and [Materials](../../docs/sculpting.md#materials-mtoon).
The shapes in the textures of the iris, highlights, lashes and eyelid crease were finished in the `eyes` step (`ningyo:model-eye`). Here, match their colors with the other parts and add shading and outlines.

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS texture` until it passes.
2. Put the colors in Appearance of the character profile (the command above shows where it is) next to the colors sampled from the design sheets. If they disagree, follow the colors of the design sheets and write the difference in your report.
3. For each part, sample 3 colors (base, shade, line) as the median around fixed points of the design sheets.

## 2. Check the reference

There is no reference for colors. Check only that the shapes have already been matched to the references.

1. With `ningyo model:status $ARGUMENTS`, check that every step up to `hair` is `passed`. If a shape changes, the textures must be drawn again.
2. Do not put reference textures into the finished model. Only dimensions may be copied from the references.

## 3. Create

1. Work in this order: large surfaces (skin, clothes, hair) → lines (seams, knit) → color matching of the eyes and mouth → shading and outlines.
2. Draw the lines that follow a shape by calculating from the 3D positions.
3. For each outline, use a darker version of the color of the part.

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS texture` until it passes. Besides the colors, it also measures whether the shapes of the body and head have changed.
2. In `.tmp/$ARGUMENTS-check/art.png`, compare the colors in the 4 views, and the iris, lashes and mouth of the face design sheet. If you want to fix the shape of the eyes, go back to the `eyes` step.
3. In the 3 images of `ningyo model:look $ARGUMENTS`, look at the sides and the back. Look for lines at texture seams, smearing on surfaces that face sideways, black dots or triangles on the outside of the clothes, and shading that splits at the bridge of the nose.
4. Look at the model on a dark background too, with `BG=#101014 ningyo model:look $ARGUMENTS`. Look for places where the background shows through the hair, and white lines at the edges.
