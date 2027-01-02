---
name: model-finalize
description: Completes the settings and documents of a model that has finished the final check, passes the automated tests and opens a PR. Does not publish. Finish, register, open a PR
argument-hint: "<name>"
---

# Finishing

The target is `characters/$ARGUMENTS/`. First read [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs), and follow them.
The source of truth for the procedure is [6. Finishing](../../docs/pipeline.md#6-finishing).

## 1. Check the materials

1. With `ningyo model:status $ARGUMENTS`, check that all 13 steps are `passed`. If even one is not, go back to that step. For `needs visual review` and `needs revision`, go back to `ningyo:model-review`.
2. In `journal.md`, check that every problem that got `revise` in the final check has been settled. For anything left in, check that the reason is written.
3. Check the rights to the design sheets and the terms of the references you used, in [Rights and terms of use](../../docs/pipeline.md#rights-and-terms-of-use) and [`reference/`](../../reference/vroid/README.md). Check that the redistribution permission in `meta` agrees with them.

## 2. Check the reference

1. Check that `reference/*.npz` are still the files that were there when the steps passed. If `reference` is `passed` in `ningyo model:status $ARGUMENTS`, they are the same.
2. Check the files that `build.py` reads, to confirm that the finished model contains no surface or texture of the reference head.

## 3. Create

1. Check that `characters/$ARGUMENTS/motions.json` has every role in Motions of the character profile. If one is missing, go back to the `motion` step (`ningyo:model-motion`).
2. Complete `characters/characters.json` (which character this is a variant of; the format is in [Motion set](../../docs/motion.md#motion-set)) and `docs/business/$ARGUMENTS.md`. If the appearance changed while you worked, write the change back into the character profile.
3. In `journal.md`, record the values at completion, and what you found and fixed in the images from many directions.
4. Store the VRM, the references, the design sheets and the motions in use, and register the model in the consuming app, by the rules in the project's `docs/development/pipeline.md`. If there are no rules, ask in your report where to keep them.

## 4. Verify

1. Run `ningyo model:pass-all $ARGUMENTS`. It rebuilds every part of the VRM once and passes every step in order with it (if the VRM is the same, the verdict of the visual review stays). If it stops at a step, fix the cause, run `ningyo model:pass $ARGUMENTS <step>` for that step until it passes, and then run `ningyo model:pass-all $ARGUMENTS` again from the start. Checks whose inputs have not changed are reused, so this does not measure everything twice. Then check with `ningyo model:status $ARGUMENTS` that all 13 steps are `passed` and that no step is listed as checked with an older VRM. Also check that the stored VRM is the same file. Do not replace it with a VRM from a later `model:build`.
2. Run `ningyo check` until it passes.
3. Commit and open a PR. In the body, write the values, what you saw in the images from many directions, what is left, and what the project's rules ask for.
4. **Stop here.** Merge only after the person who ordered the model approves the appearance. Delivery to the consuming app is done by that person, by the project's rules.
