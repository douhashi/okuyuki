---
name: model-produce
description: Makes the 3D model of a character whose character design is done, working on its own from making the references through modeling and checks to the finishing PR. Leads the skills and subagents for each stage. Make a 3D model, continue the model production, 3D production, pick up where we left off
argument-hint: "<name>"
---

# Leading the 3D production

The target is `characters/$ARGUMENTS/`. You are the **lead**. Do not make the shapes yourself. For each step, give the work to an agent that makes it, have a different agent check it, decide whether it passes, and move on.
The source of truth for the process is [`pipeline.md`](../../docs/pipeline.md). First read [What the project decides](../../docs/pipeline.md#what-the-project-decides), [Rules for the whole process](../../docs/pipeline.md#rules-for-the-whole-process) and [How a step runs](../../docs/pipeline.md#how-a-step-runs).
Answer the user in the language the user uses.

## What to decide yourself and what to ask

Make the decisions along the way yourself, record them in `characters/$ARGUMENTS/journal.md`, and go on. Stop and ask only in these cases.

| When to ask | What to give |
|---|---|
| A design sheet or the character profile is missing, they disagree, or there is no record of approval | Which part of which design sheet. A proposal for the fix |
| Something that costs money is needed, and the project's rules do not cover it | What it is for and how much it costs. **Do not use it without approval** |
| The references cannot be fitted to the body or the face | The values and the images. A proposal for a reference to add |
| You want to ship with a flaw you found left in | An image of the flaw, and why it is hard to fix. After approval, `ningyo model:judge $ARGUMENTS waive "<note>"` |
| The same step does not pass even after everything in "When a step does not pass" below | What you tried, how the values moved, the images, and the possible choices |
| Everything is finished | Images of the finished model and the PR. Get approval of the appearance |

**For preparing the design sheets, and for their cost and approval, follow the project's rules (`docs/development/pipeline.md`).** If there are no rules, show what is missing and the requirements, and ask.

Never do the following, even if nobody mentions it: loosen the shared limits (`limits.json`) or the shared references, reuse another character's VRM or `reference/`, deliver to the consuming app, merge before approval, or use `waive` by your own decision.

## 1. Check the materials and references

If the `ningyo` command is not found, or it stops and shows what is missing, open `ningyo:project-setup`, complete the prerequisites, and then continue. Do the same when an agent reports this.

1. Look at `ningyo model:status $ARGUMENTS`. If some steps are `passed`, continue from there. For steps that are `needs re-check`, start again from `reference`. Read the project's `docs/development/pipeline.md`, and check the requirements of the consuming app and the rules for preparing design sheets, storage and delivery.
2. Run `ningyo model:ready $ARGUMENTS reference` until it passes, and open every design sheet. Check that they meet [Before the next stage of work](../../docs/character-design.md#before-the-next-stage-of-work).
3. If `characters/$ARGUMENTS/build/` does not exist, start from the neutral template with `ningyo model:start $ARGUMENTS "<display name>"`. Do not copy another character's `build/`.
4. Check that you are working on a branch made for this job.

## 2. Go through the steps

Go through this table in order, one row at a time. The steps rewrite the same VRM and records, so **do not run them in parallel.**

| Order | Skill | Step |
|---|---|---|
| 1 | `ningyo:model-reference` | `reference` |
| 2 | `ningyo:model-body` | `skin` |
| 3 | `ningyo:model-hand` | `hand` |
| 4 | `ningyo:model-body` | `clothes` |
| 5 | `ningyo:model-face` | `head` |
| 6 | `ningyo:model-eye` | `eyes` |
| 7 | `ningyo:model-face` | `expressions` |
| 8 | `ningyo:model-hair` | `hair` |
| 9 | `ningyo:model-paint` | `texture` |
| 10 | `ningyo:model-rig` | `weights` |
| 11 | `ningyo:model-accessory` | `accessories` |
| 12 | `ningyo:model-motion` | `motion` |

For each row, do the following.

1. **Make.** Give the row to a newly started subagent `ningyo:model-sculptor` (for `motion`, `ningyo:motion-designer`), and wait until it finishes. Give only the character's name, the skill to use, the step, what was decided in the earlier rows, and, for a fix, the handoff below. Do not copy the procedure.
2. **Check.** Have a separately started `ningyo:model-inspector` check the same step. Do not pass on the explanation or the handoff of the agent that made it. If you do, the inspector will look at the work the same way the maker did.
3. **Decide.** Look at `ningyo model:status $ARGUMENTS` yourself too, and open 1 or 2 of the images the verdict is based on. If the step passes, commit and go to the next row. If the verdict is `revise`, or the agent that makes it `stopped`, go back to 1 with a new agent and a handoff. Count the `revise` of each step yourself, because a new agent does not know the earlier ones.
4. Tell the person who ordered the model, in 2 or 3 lines, which step passed, which values are close to their limits, and what the next step is. Do not wait for a reply.

If a problem concerns the shape of an earlier step, go back to that step, also with a new agent and a handoff. This includes a motion that pokes through at its peak: the clothes are fixed first, in the order of [When the peak pokes through](../../docs/motion.md#when-the-peak-pokes-through). After going back, pass the later steps again with `ningyo model:pass` too. When `final` has passed with the rebuilt VRM, the steps from `skin` to `motion` must pass again with it before shipping. `ningyo model:pass-all $ARGUMENTS` does this in one command (`ningyo:model-finalize`).

### Handoff

**Never give more work to an agent that has made something.** Start a new one every time, and give it these 4 lines. The rules are in [Handing work to a new agent](../../docs/pipeline.md#handing-work-to-a-new-agent).

```
To fix: the problems the inspector found (place, direction, how it looks, value and limit)
Tried: from the handoff of the agent before
Current values: from the handoff of the agent before
Images to look at: from the handoff of the agent before, and the images the inspector named (path and direction)
```

After `stopped`, first look for the cause as in [When a step does not pass](#when-a-step-does-not-pass). Then keep the `To fix` of the agent that stopped, and add what you decided. If there is no handoff from the step you go back to, write `none` in `Tried` and `Current values`.

### When a step does not pass

1. If the same step gets `revise` 3 times in a row, stop and look for the cause one step earlier. Suspect them in this order: measuring → references → the previous step → this step.
2. If the numbers are good but the images are bad, or the reverse, suspect the way of measuring. Before you fix the model, add a check that turns the flaw into a number.
3. If you decide to go outside a limit because of the design, write the reason in `limits` of `art.json`. Always include it in the last report.
4. If you start again from the earlier step and get stuck at the same place, ask.

## 3. Final check

1. Give `ningyo:model-review` to a newly started `ningyo:model-inspector`. Do not use an agent that looked at the earlier steps.
2. The agent records the verdict with `ningyo model:judge`. If it is `revise`, sort the things to fix by the step to go back to, and for each of those steps start a new agent with its own [handoff](#handoff), one after another in the order of the steps. After the fixes, start again from `ningyo:model-review`.
3. If a way to measure a problem can be added before fixing it, add the check or the automated test first.

## 4. Finish

1. Give `ningyo:model-finalize` to `ningyo:model-sculptor`. If the project's rules have a procedure for storage and registration, give that too.
2. Check the contents of the PR yourself: the records of the steps, the result of `ningyo check`, and that no large file was left out of storage.
3. Show the person who ordered the model the 3 images of `ningyo model:look $ARGUMENTS` and the comparison with the turnaround, tell them the following briefly, and finish.
   - Link to the PR
   - The values closest to their limits, and the reasons for any place outside a limit
   - The cost, and the reports the project's rules ask for (if any)
   - Flaws left in, things not tried, and the roles that use a shared motion as is, with the reasons
   - What that person needs to do (approve the appearance, deliver after the merge)
