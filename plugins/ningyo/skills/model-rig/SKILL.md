---
name: model-rig
description: Makes a character's bone weights and the swinging parts of the hair and hems (spring bones), and checks with automated tests for flaws when the model moves. Set weights, swinging parts, spring bones, the armpit tears, poke-through
argument-hint: "<name>"
---

# Weights and swinging parts

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the methods is [Weights](../../docs/sculpting.md#weights-toolssculptmannequinpy), [Swinging parts](../../docs/sculpting.md#swinging-parts-spring-bones-swingpy) and [Export](../../docs/sculpting.md#export-toolssculptvrmpy). The surfaces of removable accessories are covered by `ningyo:model-accessory`.

## 1. Check the materials

1. Run `ningyo model:ready $ARGUMENTS weights` until it passes.
2. Read Behavior and Motions of the character profile (the command above shows where it is), and write down the poses the character often uses (such as bringing a hand to the face or raising an arm).
3. Decide what swings. Go through the candidates and the parts to keep still in [Swinging parts](../../docs/sculpting.md#swinging-parts-spring-bones-swingpy) with the design sheets and the accessory samples open, and write `characters/$ARGUMENTS/swing-review.json`. Write `absent` only after you looked for that candidate in every drawing.
4. If a removable accessory swings and has no sample, prepare it now by "2. Check the reference" of `ningyo:model-accessory`.

## 2. Check the reference

1. The reference for the weights is the human body weights in the body reference. For each part, decide which bones may be copied.
2. There is no reference for the swinging parts. Start from the initial values in the table of [Swinging parts](../../docs/sculpting.md#swinging-parts-spring-bones-swingpy).
3. Make the colliders slightly thinner than the body reference.

## 3. Create

1. Create `characters/$ARGUMENTS/$ARGUMENTS.test.ts`, and pass to `checkVrm` the names of the swinging parts and the checks that fit how the body is made. What you can pass is listed in [Which check covers what](../../docs/pipeline.md#which-check-covers-what). **Do not leave out `apart` and `palm` for a body with hands, `shut` for eyes that close, or `skirt` for clothes with a hem.** The springs of the hem need the name you pass as `skirt` and a number, in the order around the hem.
2. Set the weights before you split the surfaces for the textures.
3. Add the bone chains, colliders and weights of the parts that swing, also the chains and colliders of the accessories that swing. Their surfaces come in the `accessories` step. If you change your mind about a part, change the record with the reason.

## 4. Verify

1. Run `ningyo model:pass $ARGUMENTS weights` until it passes.
2. Apply motions and look. Capture all the motions from 3 directions with `ningyo run tools/shoot-motions.ts .tmp/$ARGUMENTS-motions $ARGUMENTS`, and look at the armpits, elbows, wrists, hem, back of the neck and every part that swings. **The automated tests do not show places where a hand sinks into the skirt or the body.** Look for them in the images from behind and diagonally.
3. With `ningyo model:look $ARGUMENTS`, check that the hair and the hem do not stick into the body, also from both sides and from above.
