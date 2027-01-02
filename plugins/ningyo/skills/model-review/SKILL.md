---
name: model-review
description: Checks a finished model as a whole, with different eyes from those who made it, and makes a list of what to fix. Does not fix shapes. Inspect the model, final check, look from many directions, check the quality
argument-hint: "<name>"
---

# Final check

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
**In this skill, fix neither the model nor the settings.** The only outputs are the recorded verdict and the list of what to fix.

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS final` until it passes. If it does not pass, report the missing steps and finish.
2. In the locations shown by the command above, read the 4 kinds of design sheets (turnaround, face, expressions, gestures) and Behavior, "Never does" and Appearance of the character profile. Look only at these, before any explanation by the one who made the model, and decide how the model should look.

## 2. Check the reference

1. Open `.tmp/$ARGUMENTS-check/fit.png`, `fit-around.png` and `fit-expressions.png` (if they do not exist, open them after item 1 of section 3 makes them), and check that the references themselves have no flaws. If a reference has a flaw, give `revise` even when the numbers pass.
2. If `limits` in `art.json` has exceptions, decide whether the reason (`why`) comes from the design or hides a badly made shape.

## 3. Create

Prepare the images for the review.

1. Run `ningyo model:pass $ARGUMENTS final`. It rebuilds the VRM, measures all the values and runs the automated tests. Even when it passes, the state is `needs visual review` until the verdict of the visual review is recorded.
2. With `ningyo model:look $ARGUMENTS`, capture the body from 16 directions, the face from 14 directions and all the expressions.
3. With `ningyo run tools/shoot-motions.ts .tmp/$ARGUMENTS-motions $ARGUMENTS`, capture the motions. For the motions this model uses, look also at sequences of at least 8 frames.
4. For places that worry you, start `ningyo viewer` in the background and enlarge them with `tools/shoot.ts`. Stop the viewer when you are done. How to enlarge is in [5. Visual review](../../docs/pipeline.md#5-visual-review).

## 4. Verify

1. **Open every image** captured in section 3 and every comparison image in `.tmp/$ARGUMENTS-check/`. If something is too small to see, open the original single images.
2. The things to look at are in the list in [5. Visual review](../../docs/pipeline.md#5-visual-review). For each item, write the directions you looked from and the result. Do not write "no problem" for an item you did not look at.
3. If there is an earlier version, put them side by side by the procedure in [Comparing before and after a change](../../docs/tools.md#comparing-before-and-after-a-change).
4. **Record the verdict.** `ningyo model:judge $ARGUMENTS <approve or revise> "<directions you looked from, and the most serious problem>"`. Do not use `waive`. That is for the person who ordered the model to decide.
5. Reply in this form.

   ```
   Verdict: approve / revise
   Values: the 3 closest to their limits (value, limit, direction)
   Looked at: for each item, the directions and the result
   To fix: (most serious first)
   - Where, in which direction, how it looks (image file name) | evidence (design sheet, reference, character profile or value) | step to go back to | idea for finding it with numbers
   Not looked at: with the reason
   ```

If there is even one serious flaw (a hole, a flipped surface, eyes that do not close, a face that looks like another person), give `revise`.

Give `revise` for a poke-through only when it is over the limits of [Visible poke-through](../../docs/pipeline.md#visible-poke-through), or when you notice it at the normal display size and `kept` does not have it. Compare the reason (`why`) of each entry in `kept` with the image of that motion, second and direction. If the reason does not fit what you see, give `revise`.
