---
name: model-hair
description: Models a character's hair (outer shape, hair strands, parting), and checks it against the 4 views of the design sheet and captures from many directions. Make the hair, fix the bangs, hair strands, parting
argument-hint: "<name>"
---

# Hair modeling

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods is [Hair](../../docs/sculpting.md#hair-hairpy).

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS hair` until it passes.
2. Open all 4 views of `turnaround.png`. Write down the outer shape, the position of the parting, the height and direction of the hair tips, and how much hair covers the sides of the face. The design sheets do not show the diagonal shape, so decide it from the 4 views.
3. In `face.png`, read the number of strands in the bangs and the points they pass through.

## 2. Check the reference

There is no reference for hair. Check only the head reference, which is the base.

1. With the blue line in `.tmp/$ARGUMENTS-check/fit.png`, check that there is space between the head and the outer shape of the hair at every height. Where there is no space, the hair becomes thin.
2. Look at the values of the `head` step in `characters/$ARGUMENTS/progress.json` and note them. Do not change them in the `hair` step.

## 3. Create

1. Work in this order: the table of the hair surface → the side and back surface → the bangs and the strands beside the face.
2. Start every strand at the parting and let it flow to the tip. For long spiral curls and for braids, follow [Long curls](../../docs/sculpting.md#long-curls) and [Braids](../../docs/sculpting.md#braids).
3. After every `ningyo model:build $ARGUMENTS`, capture with `ningyo model:look $ARGUMENTS`. Because there is no reference, capture more often, and open only the single images that are `changed` or `new` and show the strands you are fixing.

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS hair` until it passes.
2. In `.tmp/$ARGUMENTS-check/art.png`, look at the outer shape in the 4 views and how much hair covers the profile.
3. Open `face.png` and `body.png` of `ningyo model:look $ARGUMENTS`, and look for the following in each direction.
   - Places where the scalp shows through (from above, behind and below)
   - Holes at the back of the head when you look into the hair from above the neck
   - Holes at the parting, steps where strands are cut, and black clumps at the hair tips
   - At 30 to 60 degrees, strands that cover the eyes and strands that stick into the cheeks
