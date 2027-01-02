---
name: model-reference
description: Measures the design sheets and makes the references (body, hand, head) that the modeling is compared with. Fits the shared body (GNM Body) and head (Vita) to the design sheets, and prepares the expression references too. The first step of the 3D production. Measure the design sheets, make the references, rebuild the references
argument-hint: "<name>"
---

# Making the references

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the procedure is [2. Making the references](../../docs/pipeline.md#2-making-the-references). This skill has only the order of the checks and the decisions.

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS reference` until it passes. For anything missing, follow the fix it shows.
2. Open every design sheet in `design/` and check the following by eye. If even one fails, do not start. Report which part of which design sheet fails, and finish. Do not fix the design sheets yourself.

   | Design sheet | What to check |
   |---|---|
   | `turnaround.png` | The 4 figures are in the order front, left, back, right (the character's own left and right). The arms are away from the body and the fingers are spread. The shape and color of the hair and clothes agree between the front and the back. In every view, the heights of the eyes, chin, collar and hem are within 6 mm of the front (`model:ready` measures only the total height and the feet) |
   | `face.png` | The same face as the turnaround, with readable lines for the eyes, eyebrows and mouth |
   | `expressions.png` | The 6 expressions all look different from each other |

3. Read Role and Appearance of the character profile (the command above shows where it is), and write down the height, clothes, accessories and hairstyle.

## 2. Check the reference

1. Read the READMEs of [`reference/gnm/`](../../reference/gnm/README.md) and [`reference/vroid/`](../../reference/vroid/README.md).
2. Decide whether the body shape and face of this character are within the range the references can be fitted to. The range is defined in [2. Making the references](../../docs/pipeline.md#2-making-the-references). If they are outside it, report that without starting.
3. Look at the outfit, separate the places where the body line is visible from the places where it is hidden, and decide the ranges and the cloth thickness to write in `body.fit`.

## 3. Create

1. If `build/` does not exist, follow [Starting a new character](../../docs/pipeline.md#starting-a-new-character) and start from the neutral template with `ningyo model:start $ARGUMENTS "<display name>"`.
2. In the order of [2-1. Measuring](../../docs/pipeline.md#2-1-measuring), write all the values of `art.json` and `MEASURED` in `skeleton.py`. The values in the template are neutral placeholders, so do not leave any of them. For the scale, the center columns and the landmarks, record in `journal.md` the design sheet you read and the values.
3. Run `ningyo model:ready $ARGUMENTS reference` again until it passes. It now shows, in numbers, how far the height and feet of the 4 figures are off.
4. Run `ningyo model:reference $ARGUMENTS`, and fix the values that are out of range.
5. If it prints `no left-right width to fit`, fix it even when the check passes: for `torso`, measure the width by hand and write `widths`, and for `legs`, correct the `range` ([2-2. Body](../../docs/pipeline.md#2-2-body-toolssculptfitpy)). Then run it again.

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS reference` until it passes.
2. Open the 4 images it lists, and check the points in [2-6. Checking the references](../../docs/pipeline.md#2-6-checking-the-references) from 8 directions and for all expressions.
3. Keep `body.npz`, `hand.npz` and `head.npz` in `characters/$ARGUMENTS/reference/` by the project's rules ([What the project decides](../../docs/pipeline.md#what-the-project-decides)).
