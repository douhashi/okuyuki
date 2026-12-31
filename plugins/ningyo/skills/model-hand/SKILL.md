---
name: model-hand
description: Models a character's hands (palm, fingers, nails) at a size that fits the body, and compares them with the hand reference from many directions, including the closed fist. Make the hands, fix the hands, fingers, nails, hands are too big, hands are distorted, fist
argument-hint: "<name>"
---

# Hand modeling

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods is [Hands](../../docs/sculpting.md#hands). The step is `hand`. Pass it after `skin` and before `clothes`.

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS hand` until it passes.
2. Enlarge the hands in `turnaround.png`. Write down how thick the fingers look, the shape and color of the nails, and anything worn on the wrist.
3. Do not copy the size of the hand from the design sheets. Decide `hand.length` in `art.json` (from the wrist to the tip of the middle finger) by the ratio that fits the body.

## 2. Check the reference

1. Open `.tmp/$ARGUMENTS-check/fit-hand.png`. If it does not exist, make it with `ningyo model:reference $ARGUMENTS`.
2. Note how the fingers taper, how round the spaces between the finger bases are, how the base of the thumb bulges, and how the fingers line up in a fist.
3. Check that the wrist continues straight into the forearm without a step. If it bends, first fix the wrist position in `skeleton.py`.

## 3. Create

1. Make the palm from the distance to the surface of the reference. Make the fingers as tubes from smoothed cross sections of the reference (`BareHand` in `mannequin.py`). Include the forearm in the same solid.
2. Set the weights with `BareHand.weights`. Place the nails along the back of the finger tubes, in a separate node (`Nails`).
3. Draw the shading between the fingers, the joint creases and the lines of the palm. If the proportions of the hand change, place the lines again.
4. Build with `ningyo model:build $ARGUMENTS`, and measure only the hand with `ningyo run tools/sculpt/hand_check.py`.

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS hand` until it passes.
2. Open `.tmp/$ARGUMENTS-check/hand.png` enlarged. The top is the hand you made and the bottom is the reference. In each direction, look for steps, corners, bulges, twists and uneven thickness, and for crushed shapes in the fist, pinch and count poses.
3. In the viewer, capture the hand with its shading and lines in at least 3 ways: the back of the hand, the palm and the fist. The images of the check do not show the drawn lines or the outline.
4. Capture the front of the whole body, and check that the hands are not too big for the face and body.
5. Check that things worn on the wrist and the cuffs do not cut in when the wrist bends.
