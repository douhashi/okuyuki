# Model production process

The single source of truth for how a VRM is made from design sheets: the input, output, procedure and condition to continue of each stage.

No 3D generation service is used. **The shapes, textures, bones and expressions are all modeled in code.** Every character is made with this process. `<name>` is the name of the folder you make in `characters/`.
How to make each body part is in [`sculpting.md`](sculpting.md), and motions are in [`motion.md`](motion.md). The images shown here are of characters made with this process.

The documents of this process use these words.

- **Project**: the user's repository, which holds the character profiles, design sheets, models and motions. `characters/`, `motions/` and `docs/business/` are folders in it.
- **Consuming app**: an app that loads the finished VRM and motions and shows them.
- **First model, second model**: the first 2 characters made with this process. The values and failures described here are real examples from that work.

## Overview

| Stage | What to do | Output | Check |
|---|---|---|---|
| 1. Design | Decide who the character is, turn that into appearance and motions, and prepare the design sheets | Character profile, design sheets | Confirmation by the person who ordered the model |
| 2. Making the references | Fit the shared references to the design sheets, and make the body, hand, head and expression references | `reference/body.npz`, `reference/hand.npz`, `reference/head.npz` | `model:reference` compares them with the design sheets |
| 3. Modeling and motion | Make the surfaces, textures, weights, expressions, swinging parts (spring bones) and the character's own motions, divided into steps | `dist/<name>.vrm`, `motions.json` | `model:pass` compares each step with the references and the profile |
| 4. Final check | Compare every part with the design sheets and the references from many directions | Numbers and comparison images | `model:pass <name> final` |
| 5. Visual review | Capture and look at many directions, all expressions and all motions | A list of things to fix | A person's eyes |
| 6. Finishing | Pass the automated tests and deliver by the project's rules | An entry in `characters/characters.json` | `ningyo check` |

**Repeat stages 3 to 5 dozens of times.** Building and measuring takes about 1 minute, so choose one thing to fix, measure, and then go on. Do not try to match everything in one attempt.

```
Shared references (GNM Body, Vita)
        ↓
Design sheets ─→ 2. Making the references ─→ 3. Modeling and motion (checked at each step) ←─ fix ─┐
    │                  │                          ↓                                               │
    └──────────────────┴───→ 4. Final check ─→ 5. Visual review ──────────────────────────────────┴→ 6. Finishing
```

## What the project decides

The next 4 things differ for each product, so they are not decided here. Write them in `docs/development/pipeline.md` of the project, and read that file before you start.

| What to decide | Examples | If it is not decided |
|---|---|---|
| Requirements of the consuming app | Required expressions, visible range, background, who moves the gaze, scenes where motions play | Make all the expressions that the automated test (`tools/model/check-vrm.ts`) looks at. Assume the whole body is visible, and look from many directions |
| Preparing the design sheets | Who makes them, and with what. Cost and confirmation | Say what is missing and the requirements, stop, and ask the user. `ningyo:character-art-brief` writes the instructions for drawing them |
| Storing large files | Where to keep them, and when to save them | Ask the user |
| Registration and delivery | How to deliver to the consuming app | Do not do it |

## Rules for the whole process

- **Do not start modeling until the references are made.** The design sheets show only 4 directions, so they do not decide the shape in the directions between. The references fill those gaps.
- **Choose the reference for each body part.** The body follows the [human body](../reference/gnm/README.md). The hands, head, eyes and expressions follow the [anime reference](../reference/vroid/README.md). If the face and hands also follow the human body, the model no longer looks like anime.
- **Make the eyes and the hands carefully, each in its own step.** They are small, but viewers look at them the most. If they are made as a side task of the face or the body, their flaws are hidden in the overall values and missed.
- **Make the motions as a part of the character too.** If a shared motion feels wrong for the character, make a custom motion.
- **Follow the design sheets where they decide the shape, and the references where the sheets show nothing.** The design sheets decide the outline, the profile, the positions of the eyes, nose and mouth, and the shapes of the eyebrows and mouth. The references decide the depth of the eyes, the roundness of the cheeks, the body under the clothes, and how the eyelids and cheeks move.
- **Check every step, and do not go to the next step until it passes.** If you build on top of an error in the base, nothing matches any more, whichever part you fix.
- **A match from the front does not mean the 3D shape is correct.** Check every step from many directions, with both numbers and images (see [Viewing directions](#viewing-directions)). On the first model, we noticed only after comparing with the reference that the outer eye corners were more than 10mm too deep and the cheeks were flat.
- **When you find a flaw by eye, make a way to measure it before you fix it.** Then the numbers show that it is fixed, and you notice if it breaks again later.
- The same input must always make the same file, byte for byte. Fix the random seeds, and pin the versions of the Python dependencies at the top of each script.
- Keep one cycle within 1 minute. The number of tries directly decides the quality. `model:build` makes only the parts that changed ([Reusing the parts that did not change](#reusing-the-parts-that-did-not-change)).
- For each stage, write what you tried, what failed and how you solved it in `characters/<name>/journal.md`.
- Follow the project's rules for the requirements of the consuming app, preparing the design sheets, storing large files, and registration and delivery (see [What the project decides](#what-the-project-decides)).

### How a step runs

The work from making the references to the final check is divided into 13 **steps**. Every step goes through the next 4 phases in order. No step can be skipped.

Commands take these step ids: `reference`, `skin`, `hand`, `clothes`, `head`, `eyes`, `expressions`, `hair`, `texture`, `weights`, `accessories`, `motion`, `final`. The `skin` step makes the shapes of the bare-skin parts: the neck, forearms and legs. It does not paint colors. Colors are painted in `texture`.

| Phase | What to do | Command to check it |
|---|---|---|
| 1. Check the materials | Open the design sheets and settings used in the step, and write down what to make | `ningyo model:ready <name> <step>` |
| 2. Check the reference | Look at the reference from many directions, and decide whether to follow the design sheets or the reference | Same as above (it also checks that the references do not need a re-check and that the earlier steps have passed) |
| 3. Create | Make the part, and fix it while measuring with `model:build` and `model:check` | — |
| 4. Verify | Check with both the numbers and the images from many directions | `ningyo model:pass <name> <step>` |

- `model:ready` shows where the profile and the design sheets are. For another model of the same character, they may belong to a different character folder.
- If the images for checking the references (`fit*.png`) are not on your machine, make them with `ningyo model:reference <name>`. The same input makes the same references.
- Do not start the work until `model:ready` passes. Do not go to the next step until `model:pass` passes and you have seen that the listed images have no flaws.
- The record of a passed step is kept in `characters/<name>/progress.json`, and `ningyo model:status <name>` shows it. If you change the design sheets, the measurements or the references, the records of the later steps go back to "needs re-check". If you change the motion set or a motion in use, `motion` and `final` go back to "needs re-check". Do not write this file by hand.
- When `model:pass` fails, it deletes the record of the step. Only if a value could not be measured does the record stay, with `null` as that value. Such a step is not passed: it shows as "needs re-check" with the names of the values, and you cannot go to the next step. Fix the cause and run `model:pass` again.
- **`final` is not finished when only the numbers pass.** Look at the images from many directions and record the verdict with `ningyo model:judge <name> <approve|revise> "<note>"`. Only then does it become "passed". `waive` ships the model with a flaw left in. Only the person who ordered the model decides that.
- The records of all steps except `final` stay "passed" even if you change the VRM later, because the VRM changes with every step. Before you ship, run `ningyo model:pass-all <name>`. It rebuilds every part of the VRM once and passes every step in order with it, and stops at the first step that fails. If a fix broke an earlier step, you find it here. Once `final` is "passed", `ningyo model:status <name>` lists the steps that were last checked with an older VRM. Ship only when it lists none.
- The VRM you ship must be the exact file that went through `final` and the visual review. To confirm this, check that `ningyo model:status <name>` shows `final` as "passed".
- A check whose inputs are all the same as the last time it passed is not run again. Its last result is used, and the output says `reused` instead of `measured` (see [Reused checks](#reused-checks)).
- Fix one thing at a time. If 5 tries in a row do not improve it, look for the cause in the step before, then the references, then the measurements.

### Reused checks

Several steps use the same checks, for example the comparison with the design sheets and the automated tests. `model:pass` and `model:pass-all` keep the last result of each check in `.tmp/cache/checks/<name>/`, and use it again only if everything that could change the result is the same.

- The checks that compare the VRM run again when the VRM, `art.json`, the images it points to, the references, the tools or their libraries, or the environment variables change. The automated tests, the motion check and `model:reference` can run any code of the project, so they also run again when any file of the project or of `node_modules` changes.
- A check that failed, was stopped, or had an input that changed while it ran is never reused. Whether the values of the design sheet comparison pass is decided again every time. The verdict of the visual review is not part of this: it stays only for the same VRM, as before.
- The full output of every check, also of a reused one, is in `.tmp/<name>-check/<check>.txt`.
- Do not make an automated test depend on the network, the time, random numbers, `.tmp/`, or files outside the project. Nobody can see that these changed, so an old result would be used. Tests in `characters/<name>/` that read `progress.json` always run.
- To measure everything again, delete `.tmp/cache/checks/<name>/`.

### Running the tools

`ningyo …` is the command of this plugin. Run it in the top folder of the project. The list is in [Commands](tools.md#commands). `ningyo check` runs all the automated tests of the project. If the command is not found, or if it stops and says that something is missing, set up the requirements with `ningyo:project-setup`.
`tools/…` is a path inside the tools folder. It does not exist in the project, so run it as `ningyo run tools/… <args>`. Your own scripts that use parts of the tools also run in the same environment with `ningyo run .tmp/….py`.

### Reusing the parts that did not change

`ningyo model:build <name>` keeps the result of each part (shapes, textures and weights) in `.tmp/cache/build/` and makes only the parts that changed, and the parts that rely on them. The VRM is the same file as when everything is rebuilt. It prints `reused` or `rebuilt` for each part.

- A part is made again when any of these changes: the code it reaches in `build/` and its values, its arguments, any file in `design/` or `reference/`, any file in `build/` other than `.py` (such as `art.json`), any other file it reads, the tools, the shared references, the versions of Python and the libraries, or the computer.
- If the result may depend on something else, such as the time, a random number without a seed or `globals()`, the part is made every time, and the reason is printed after `not kept for the next build`. Fix the reason, or the build stays slow.
- `ningyo model:build <name> --fresh` rebuilds everything. Use it when you doubt a result. If a part comes out different although nothing changed, it prints the name of the part after `✗`.
- `model:pass <name> final`, `model:pass-all` and `model:recheck` always rebuild everything.

The parts are the functions that `build/build.py` passes to `make` of `tools/sculpt/reuse.py`. To split them, or to use it in a `build.py` that was made before it existed:

1. Replace `import places` with `import reuse`, before the modules of the character.
2. Make each part a function at the top level of `build.py`. Each part runs in a new process, so pass everything that is decided after the import as an argument, and return everything the part makes.
3. Replace the parallel processing with `made = reuse.make({"Face": (head, still), "BodyMesh": (dressed, still, tips)})`. Hair that lies on the clothes comes in a second call, with the clothes as an argument: `made |= reuse.make({"Hair": (locks, sk, made["BodyMesh"])})`. When the clothes change, the hair is made again too.
4. Pass the face and the body a copy of the skeleton from before the bones of the hair were added (`still = copy.deepcopy(sk)`). Otherwise moving one strand makes them again. The export fills in the missing bones.
5. Do not split too finely. Every part starts a new process and repeats its own preparation, so parts that share a slow preparation, such as textures shaded by the same scene, are faster as one part with threads inside. Time a build before and after the split, and go back if it is not faster.
6. Check that the VRM has not changed. If `final` has passed, run `ningyo model:recheck <name>`. Otherwise compare the hash of the file with the one from before.

A `build.py` without `make` works as before. Only its distances from the body and the hand are reused.

### When the tools version changes

The rules for versions are in [Tools version](tools.md#tools-version). A different version alone does not set a step back to "needs re-check". `ningyo model:status <name>` shows both versions. Rebuild the VRM with `ningyo model:recheck <name>` and compare it with the record.

- If it is the same: the verdict of the visual review stays, and only the recorded version is updated. On a computer with a different kind of CPU, the hash changes because of rounding errors in the calculation and differences in image compression. In that case the numbers are compared. If the differences are within the tolerances (0.001mm for vertices, see `tools/sculpt/same.py`), the VRM counts as the same, and the kept VRM is not replaced.
- If it is different: the VRM in `dist/` is replaced, and `final` goes back to "needs re-check". The old one is kept in `.tmp/models/<name>-before.vrm`. Run `ningyo model:pass-all <name>` until it passes, because the records of all the steps still belong to the old VRM. Then compare the model with the old one, and record the verdict with `ningyo model:judge`.

### Viewing directions

Look at the model from diagonal directions, above and below too, not only from the front, left, right and back. The checks measure all the directions below, and **the value of the worst view** decides whether they pass.

| What | Directions | Compared with |
|---|---|---|
| Whole body | Front, left, back, right (left and right are the character's own) | Design sheets |
| Body and clothes | 36 directions: every 30 degrees all around × level and 30 degrees up and down | Body reference |
| Head | 21 directions: every 30 degrees up to 90 degrees left and right × level and 30 degrees up and down | Head reference |
| Hands | Back of the hand, palm, thumb side, little finger side, fingertip side, diagonal, and shapes with bent fingers | Hand reference |
| Eyes | Up to 75 degrees left and right × level and up and down | Head reference, face design sheet |
| Expressions | 4 directions for each one: front, 45 degrees diagonal, straight from the side, 30 degrees from below | Expression reference |
| Closed eyes | 5 directions: front, left and right diagonal, above, below | Expression reference |
| Accessories | Front, a direction that shows the thickness, and the back or the clasp (the directions written in `accessories` of `art.json`) | Accessory samples |
| Hole inside the mouth | 21 directions for each expression: front and 30, 45 and 60 degrees left and right × level and 30 degrees up and down | Nothing. Measures the area where the back side of the skin is visible |
| Combined mouth shapes | No direction. Combines 5 emotions (50%, 100%) × 5 mouth shapes by the rules of `overrideMouth` | Nothing. Measures the flipped area and the mouth width |
| Gaze limits | With neutral, the 5 emotions and blink, turns the eye bones to the limits of `lookAt` (up, down, left, right and diagonal), and looks from the front and 45 degrees left and right | Nothing. Measures the iris area in front of the eyelid, and the iris ratio hidden by the sclera. The hole inside the eye is also measured, from the same directions as the hole inside the mouth |

The left and right blinks are compared with the expression reference like the other expressions. Closed eyes and gaze limits are measured with `blink` only, because each half moves its eye exactly as `blink` does. The automated tests check that this is true, that the open eye does not change, and that neither half is missing.

Accessories have no shared reference, so samples prepared to match the drawing style are used as the reference. Hair and skirts have no reference either. Check them with the 4 directions of the design sheets and the captures of `ningyo model:look <name>` (body from 16 directions, face from 14 directions, all expressions from the front and diagonally).

### Which images to open

Every opened image stays in the conversation, and is read again with every message after it. The capture tools name the images that are `changed`, `new` or the `same` as the files that were there (see [Capturing and comparing](tools.md#capturing-and-comparing)), so choose by name.

- **While fixing (phase 3)**: open only the single images that are `changed` or `new` and show the place you are fixing. Do not open the arranged images or the other directions yet.
- **At the end of the step (phase 4), in the check by another agent and in the final check**: open every direction, also the images that are the `same`.
- `same` means the same as the file that was there. It does not mean that you have seen it, or that it has no flaw. A newly started agent opens every image in `Images to look at` once, even if it is the `same`.

## Skills and subagents

This process can run by itself with the skills of the `ningyo` plugin, which is installed together with the tools. `/ningyo:model-produce <name>` leads the work. For each step it uses one agent to make the part and another agent to check it. To fix only one step, use the skill of that step directly.

| Skill | Steps |
|---|---|
| `ningyo:project-setup` | None. Prepares the requirements and the project |
| `ningyo:character-design` | None. The profile of 1. Design, decided with the user |
| `ningyo:character-art-brief` | None. The design sheets of 1. Design: writes the drawing instructions, and checks the drawings |
| `ningyo:model-produce` | Leads the whole work. Takes a character with a finished design as far as a PR |
| `ningyo:model-reference` | `reference` |
| `ningyo:model-body` | `skin`, `clothes` |
| `ningyo:model-hand` | `hand` |
| `ningyo:model-face` | `head`, `expressions` |
| `ningyo:model-eye` | `eyes` |
| `ningyo:model-hair` | `hair` |
| `ningyo:model-paint` | `texture` |
| `ningyo:model-rig` | `weights` |
| `ningyo:model-accessory` | `accessories` |
| `ningyo:model-motion` | `motion` |
| `ningyo:model-review` | `final`. Does not fix anything, and outputs a list of things to fix |
| `ningyo:model-finalize` | 6. Finishing |

| Subagent | What it does |
|---|---|
| `ningyo:model-sculptor` | Makes the step it is given, and fixes it until the checks pass |
| `ningyo:motion-designer` | Does the `motion` step. Designs the motions from the design sheets and the personality, makes them and checks them |
| `ningyo:model-inspector` | Does not receive an explanation from the maker. Runs the checks again itself and gives a verdict. Does not change files |

- The source of truth for the procedures and limits is this document and [`sculpting.md`](sculpting.md). Skills contain only the order of checks and the decisions. Do not copy procedures into them.
- Every skill that covers a step has these 4 headings: "1. Check the materials", "2. Check the reference", "3. Create" and "4. Verify". Under "4. Verify", write the `model:pass` of the steps that the skill covers.
- When you add a step, change `STEPS` in `tools/sculpt/step.py` and the skill for the step together.

### Handing work to a new agent

Every message in a long conversation reads the whole conversation again. So the lead never gives a second piece of work to an agent that has made something: after a `revise`, after `stopped`, and when going back to an earlier step, a newly started agent does the work. It gets these 4 lines, the **handoff**, and not the earlier conversation.

```
To fix: each place, the direction it is seen from, how it looks, and the value and limit if there is one
Tried: each thing that was tried, and how the values or the look changed
Current values: the settings that matter for the fix (file, name, value), and the measured values now
Images to look at: for each image, its path and the direction or the row and column to look at
```

- The maker returns the handoff at the end of its work. It keeps in `Tried` what it received there and still matters. The lead replaces `To fix` with the problems the inspector found, and adds the images the inspector named to `Images to look at`.
- Keep each line to what the next agent needs for the fix. Write `none` if there is nothing. The whole history stays in `journal.md`.
- The inspector never receives a handoff.

## Starting a new character

Start from the neutral template (`tools/sculpt/template/` in the tools folder). Do not copy the `build/` of another character. The scale of the original design sheets and shapes that belong only to that character would remain.

If there is no project yet, make one first. See [Project initialization](tools.md#project-initialization).

1. Prepare the author and the terms of use that go into the VRM in `characters/vrm-meta.json` (the format is in [Export](sculpting.md#export-toolssculptvrmpy)). In the file made by the initialization every item is `null`, so replace them. If the file is already filled in, write only the items that differ in `characters/<name>/vrm-meta.json`.
2. Copy the template. This makes, in `characters/<name>/`, `build/`, `vrm-meta.json`, `<name>.test.ts`, a neutral `reference/` made only from the shared references, and `design/` for the design sheets. `design/` may already exist.

   ```sh
   ningyo model:start <name> <display name>
   ningyo model:build <name>   # a neutral VRM can be exported even without design sheets
   ```

3. In stage 1, prepare the character profile (`docs/business/<name>.md`, with `ningyo:character-design`) and the design sheets (`characters/<name>/design/`, with `ningyo:character-art-brief`). `ningyo model:ready <name> reference` shows what is missing, and which design sheets do not meet the requirements for size, aspect ratio and background color.
4. In stage 2, measure every value of `art.json` and `MEASURED` of `skeleton.py` from the design sheets, replace them, and make the references again with `ningyo model:reference <name>`. The neutral references are not in the records, so you cannot go to the later steps until the `reference` step passes.
5. Make the shapes and textures in the order of the table below. The top of each file says what to rebuild and where to change only the values.

| File | Contents | For the next character |
|---|---|---|
| `art.json` | Location, scale, centers and landmarks of the design sheets, and the body parts and materials to compare | Change only the values. The values of the design sheets are only here, and the other files read them |
| `skeleton.py` | Bone positions | Change only the values. Write the measured joints in `MEASURED`. Joints you do not write are decided from the shared body |
| `lines.py` | Lines of the eyes, eyebrows and mouth, and the lines of each expression | Rebuild it. The first lines are derived from the shared head, so replace them with pixels read from the face design sheet |
| `face.py` | Surfaces of the head shape, eyes, nose, mouth and expressions | Change only the thickness and the ear table. Add the eyelash tips. The calculations can be used as they are |
| `body.py` | Skin, hands and legs, and clothes and shoes | Rebuild the clothes and shoes. For the skin, hands and legs, change only the heights of the cuts |
| `hair.py` | Hair shapes and textures | Rebuild it. At first it has only a surface that covers the head and one strand at the back |
| `swing.py` | Bone chains, weights and colliders of the swinging parts | Rebuild it to match the parts that swing ([Swinging parts](sculpting.md#swinging-parts-spring-bones-swingpy)). Write the names of the bone chains in `<name>.test.ts` too |
| `face_art.py` | Textures of the skin, irises, sclera and eyebrows | Change the colors, and redraw the lines of the irises and skin |
| `dress_art.py` | Textures of the clothes and skin | Rebuild it. Draw in the pixel coordinates of the turnaround |
| `build.py` | Display name, assembly of the parts, materials | Match the colors and add parts |

The template has no removable accessories, custom motions or `accessories` (the accessory samples). Add them when you need them.
If you change the name of a material, also change `body.parts` and `body.apart` in `art.json`.
The shared code is in `tools/sculpt/`, and it contains no body names or sizes. When copied code has the same calculation in 3 characters, move it to `tools/sculpt/`.

## 1. Design

- Input: the request for the character, and materials to refer to
- Output: the character profile (`docs/business/<name>.md`), and the design sheets in `characters/<name>/design/` (the turnaround, face, expressions, gestures and accessory samples)

Decide who the character is before you prepare the design sheets. The design sheets are an input. They may be drawn by hand or made with any tool. If they meet the requirements, the later stages are the same. The procedure is in [`character-design.md`](character-design.md). `/ningyo:character-design` and `/ningyo:character-art-brief <name>` help with it.
The later stages use `turnaround.png` (the turnaround), `face.png` (the face close-up), `expressions.png` (the expression samples) and `gestures.png` (the gesture samples).

- Condition to continue: [Before the next stage of work](character-design.md#before-the-next-stage-of-work) is satisfied.

## 2. Making the references

- Input: the design sheets, and the shared references (`reference/` in the tools folder)
- Output: `art.json` and `skeleton.py`, and the character references in `characters/<name>/reference/`

The shared references are the starting point for every character. The ones fitted to the design sheets of one character are called the **character references**. Where a document says only "reference", it means the character reference.

| Part | Shared reference | Character reference |
|---|---|---|
| Body | Google's GNM Body (`reference/gnm/gnm.npz`) | `reference/body.npz`. A human body fitted to the body shape of the turnaround |
| Head | The head cut out of Vita (VRM 1.0) (`reference/vroid/head.glb`) | `reference/head.npz`. A head fitted to the face design sheet |
| Hand | The left hand cut out of the same Vita (`reference/vroid/hand.glb`) | `reference/hand.npz`. A hand set to the direction of the arm and to a size that suits the body |
| Expressions | The expression movements of Vita, included in the same head | The same file. The movement of each expression, fitted together with the head |

- The references are **for comparing and matching**. Do not put the surfaces or textures of the references into the finished model. The exception is legs that are hidden under clothes or covered only with thin cloth. For those you may use surfaces made from GNM Body.
- The neck is in the body reference. The head reference goes only as far as the chin and the back of the head.
- Do not change the shared references. What you change is the `art.json` and `skeleton.py` of each character.
- Only bodies and faces that are not far from the shared references can be fitted. Children, men, and faces with a very different eye structure have not been tried yet. If the values do not come within the limits, first decide whether to add another reference.

### 2-1. Measuring

The coordinates are the same in all files: **the unit is m, the character's left is +x, up is +y, the front is +z, and the feet are at 0**.

1. **Decide the scale.** On the turnaround, read the row of the feet (`ground`) and the row of the top of the head. The body height divided by the difference is the length of 1 pixel (`metres_per_pixel`). `ground` may be a whole number or a fraction such as 1987.5, when the feet are between two rows.
2. **Decide the center columns.** Write the center column of each of the 4 figures in `middle` of `views`, counted in pixels from the left edge of the image. It may be a whole number or a fraction such as 766.5, when the center is between two pixels. For the front and back, use the middle of the neck and crotch. For the sides, use a vertical line that passes slightly in front of the ankle. If the line passes through the same place in the left and right views, their front-to-back values agree.
3. **Measure at each height.** The table from these commands is the basis for the bone positions and for the cross-section tables used in modeling.

   ```sh
   ningyo run tools/sculpt/measure.py characters/<name>/build/art.json 25          # every 25mm
   ningyo run tools/sculpt/measure.py characters/<name>/build/art.json 5 1.30 1.45 # only the neck, every 5mm
   ```

   If a section runs across a gap where the background shows, such as between the body and an arm on the hip, write a point inside the gap in `open` of `views` (see [Settings](#settings-in-artjson)) and measure again.

4. **Decide the scale of the face.** `face.png` is an enlargement of the head in the turnaround. Measure the chin tip, the eyes and the head width in both images, and get the length of 1 pixel from the size ratio. Also write the row and height of the chin tip and the center column of the face in `face`.
5. **Read the landmarks.** On an image with a grid over it, read the values in the table below, convert them to m, and write them in `body.face.marks`. The last 4 numbers of `grid.py` are the range to look at (in pixels).

   ```sh
   ningyo run tools/sculpt/grid.py characters/<name>/design/face.png .tmp/eye.png 1080,800,1480,1160
   ```

   | Item of `marks` | What to read |
   |---|---|
   | `eye` | The positions `[x, height]` of the character's left eye, in this order: inner corner, outer corner, top, bottom |
   | `nose`, `mouth`, `chin` | The heights of the nose tip, the line where the lips meet, and the chin tip |
   | `tip` | The front-to-back position of the nose tip, read from the side view |
   | `low` | The height of the lower end of the range where the profile line is fitted. 7mm above the chin tip, even where the side views show the neck there, because those heights are left out of the profile line. The head width is fitted from 20mm above here |
   | `ear` | The height where the cheek outline starts to be hidden by the ear or hair in the front view. The head width is fitted to the outline up to 12mm above here. It must be more than 24mm above `low`. A line of hair that ends inside the cheek does not matter, because the skin beyond it is included. Where hair comes from outside the face and crosses the outline, only the skin inside the hair is read, so put `ear` more than 12mm below the lowest place where it crosses. If `ear` then comes too close to `low`, lower `low` too, but keep it above the chin tip |
   | `brow` | The height of the upper end of the range where the profile line is fitted. **It is not the height of the eyebrows.** Choose the highest place above the upper edge of the eye where the side view shows the skin of the forehead not hidden by the bangs |

   Write the frames that the checks look at on the face design sheet in `face`, as left, top, right, bottom in pixels.

   | Item of `face` | What to enclose |
   |---|---|
   | `box` | From both eyes and the mouth down to the chin tip. Must contain `eyes` and `mouth` |
   | `eyes` | The iris and eyelashes of the character's left eye (on the right of the image). Leave out the eyebrow and bangs, because they are counted as dark lines |
   | `mouth` | From the center column of the face to slightly outside the character's left mouth corner. Only the left half of the mouth line is compared |

6. **Take the iris color.** From the irises on the face design sheet, choose a color of medium brightness and write it in `face.iris` as `#rrggbb`. The checks use it to recognize the iris. Pairs with a similar hue, such as brown irises and chestnut hair, cannot be separated by color alone. Look at `eye.png` to see whether hair over the eyes or shadows are counted as the iris.
7. **Place the bones.** Write the joints of the left half of the body in `MEASURED` of `skeleton.py`. The right half is mirrored.

   - Place the joints that are visible on the design sheets (elbow, wrist, knee, ankle) in the middle of the outline width. Decide the depth from the side views.
   - Decide the joints hidden by clothes (shoulder, hip, spine) by the proportions of the human body. If you place them by eye, the result is distorted however you fix the cloth. Shoulders only 2 to 3cm too far inside and arms only 3 to 5cm too short made the body look like a different build.
   - For the fingers, shrink the reference hand to a size that suits the body (the size is `hand` in `art.json`).
   - The eye bones are decided from the landmarks in `art.json`. They are not used for making the references, so leave them as copied.
   - Write the measured joints in `MEASURED`. Always measure the neck, shoulders, elbows, wrists, hips, knees and ankles, because the values of the shared body do not match the design sheets.

The tools tell the figure and the skin apart by color. They assume that the background is a plain light gray and that the skin is a light color. To make a character with dark skin, first change the skin detection in `tools/sculpt/drawing.py` and `quality.py` so that it is decided by a color in `art.json`, in the same way as the iris.

- Condition to continue: in the table of `measure.py`, the left and right widths are almost symmetrical, and the front-to-back values of the 2 side views agree within a few mm.

When all this is ready, run `ningyo model:reference <name>`. It does 2-2 to 2-5 below and makes the images for checking.

### 2-2. Body (`tools/sculpt/fit.py`)

GNM Body is a human body whose shape can be changed by values (169 are used here, for the body shape, the hands and the skeleton). These values are solved so that the body matches the turnaround.

1. Turn the bones of the current body shape to the bone directions in `skeleton.py`.
2. Collect the points to compare with the design sheets. The bone positions, and the outlines with only skin or thin cloth (legs, forearms, neck), must match the lines exactly. Places hidden by clothes must stay inside by the thickness of the cloth.
3. Solve the body shape values, the overall size and the position at the same time by least squares. Repeat 1 to 3 until nothing changes (at most 30 times). The edge points compared with the outline are chosen again only in the first 11 rounds.

Follow these 2 rules when choosing the edge points. An earlier version broke both of them, and used an unfinished shape from when the round limit stopped it.

- **Do not keep choosing the edge points again.** Each new choice pulls the body toward different edge points, so it moves back and forth between several shapes and does not converge. Even after 60 rounds, 14 to 16 edge points kept changing in a cycle of 4 rounds on the first model, and 7 to 39 in a cycle of 12 rounds on the second. When the choice was stopped, both models converged in 1 or 2 rounds.
- **Measure the edge points on the cross section where the plane at that height cuts the surface.** If you choose from the vertices within 8mm on either side of the plane, the edge position jumps when the body shape moves only slightly. Even after the choice was stopped, moving the end of a range by only 1mm moved the shape of the first model by up to 25mm. With cross sections this became at most 10mm, and within 1mm on average.

Fixed edge points can become outdated, so the error after fitting is measured with edge points chosen again from the finished shape. Convergence has been confirmed with the settings of both models, and with those settings after moving the ends of the ranges by 1mm.

To find where the body does not match, look at the mean and maximum error printed for each body part. If `did not converge` appears, the shape is unfinished because the round limit stopped it. Do not use it as a reference. Check the ranges and bones that you changed last.

A part without points to compare has one of these lines instead of the errors. The other parts decide whether the check passes.

- `it is inside the clothes`: the body does not stick out of the clothes. This is normal for loose clothes.
- `no outline could be read from the turnaround to compare`: the drawing shows no line of that part in the range. Check the `range` in `body.fit`. For the neck, which is always fitted where its skin is visible, this is normal if hair or a collar hides it.

`no left-right width to fit: torso` (or `legs`) after the table means that the left-right line of that part could not be read at any height, for example because hair or a large bow joins the torso. The check can still pass, but the width of the body there is only a guess. For the torso, write `widths` (below). For the legs, correct the `range`.

If no part has a point, the outline error `could not be measured`, and the check fails with the names of the parts. Add to `body.fit` a part whose line is visible in the turnaround, or correct its `range`. If a part has more `cloth` than the drawing shows, lower it.

A penalty keeps the body shape values from going too far from human variation. Without it, the shape matches the lines but is not a human body.
**Where to fit depends on the outfit, so write it in `body.fit` of `art.json`.** There are 6 body parts: `legs`, `torso`, `chest`, `upper_arms`, `forearms` and `shoulders`. For each one, decide the range to fit (m) and the thickness of the cloth that covers it.

```json
"fit": { "legs": { "range": [0.24, 0.55] }, "torso": { "range": [1.02, 1.3], "cloth": 0.006 } }
```

- `range` is the height from the feet for `legs`, `torso` and `chest`, and the distance from the center of the body for `upper_arms`, `forearms` and `shoulders`.
- Without `cloth`, the body is fitted exactly to the outline. With `cloth`, it stays inside by that thickness. Do not write it for skin and thin tights. Use about 6mm for thin clothes. For loose clothes that hang straight down from the chest, use 30 to 35mm at the belly. If the value is too small, the belly swells out to the line of the clothes.
- `widths` is only for `torso`, for when hair or a bow hides its left and right lines. Write the width of the body at a few heights inside the `range`, as `[height, width]` in m: `"widths": [[1.04, 0.19], [1.12, 0.151]]`. Measure the width of the clothes in the front view on an image with a grid over it (`tools/sculpt/grid.py`), and subtract the thickness of the cloth on both sides, because `cloth` is not subtracted from it. The body is fitted exactly to it, half to each side of the center. With `widths`, no width of the torso is read from the drawing, so include the narrowest and the widest heights. The front-to-back lines are still read.
- Where skin or thin cloth is visible, include everything down to the ankles in the range. The error of places left out is not in the mean that decides whether the check passes.
- The value for the places left out is printed under "error where skin or thin cloth is visible but not in the ranges of body.fit". If it is large, widen the range or record why you left the place out. It is measured within `height` of the `skin` parts of `body.parts`. For the legs, the hem and shoes are excluded. For the forearms, places that are not skin color are excluded.
- Do not include places where the line of the body cannot be seen, such as a wide hem or loose trousers. They are decided from the bone positions and the range of human variation.

### 2-3. Head (`tools/sculpt/face_fit.py`)

This brings the head of Vita close to the face design sheet. It repeats the following 6 times.

1. Match the size by the distance between the eyes and the chin (first time only).
2. Match the width at each height to the cheek outline of the front view. The outline is followed upward from `low`, each side by itself. Where a line of hair cuts the cheek, the skin beyond the line is included if it ends where the outline below leads. Hands and ears beside the outline are not included. Heights where the middle of the face is not skin are left out.
3. Move the 4 eye corners, the nose tip, the mouth and the chin tip to their positions on the design sheet. The places between are filled in smoothly.
4. Match the depth to the profile line of the side view. Gradual differences are spread over the whole face, and fine differences such as the nose only over the middle. Just above the chin tip (less than 12mm), a side view may show the neck instead of the chin: its line is more than 15mm behind the profile 12 to 20mm above the chin tip. If either side view shows the neck, that height and everything below it are left out, and the tool prints the height where the fitting starts.

The depth of the eyes, the roundness of the cheeks and the curve of the eyelids stay as in the reference.

If there are too few heights to fit, it stops before it writes the reference, and shows the 2 landmarks to change (`low` and `ear`, or `low` and `brow`), their values and the reason. If the neck was left out and too little remains, only `brow` can be changed, and it shows the value to raise it above.

**Only the part in front of the ears is used as the reference.** The back of the head and the nape are not fitted to the design sheets, and they are not used in modeling or in the checks. For a character whose hair is tied up so that the nape is visible, make them to match the side and back views (the reference may stick out at the back in the check images).

### 2-4. Expressions

The expressions of Vita (joy, anger, blink, mouth shapes and so on) go through the same deformation as the head and into `reference/head.npz`. Nothing is made by hand.
What is used as the reference is **how far and over what area the cheeks and jaw move, and how the eyelids close**. The shapes of the eyebrows and mouth do not follow the reference. Match them to the `expressions.png` of the character.

### 2-5. Hand (`tools/sculpt/hand_fit.py`)

This sets the hand of Vita to the direction of the arm and to a size that suits the body. The length from the wrist to the tip of the middle finger is 0.092 to 0.101 times the height of the head bone.
The hands on the turnaround are drawn open, so they tend to be large. If you copy them as they are, only the hands stand out when the model moves. For the size, this ratio has priority over the design sheets.

### 2-6. Checking the references

`model:reference` fails when a value is outside these limits.

| Value | Limit |
|---|---|
| Body: mean bone offset, mean outline error | 5mm, 3mm or less |
| Body: size of the shape components (multiple of human variation) | 3 times or less |
| Head: error of the 4 eye corners | 0.1mm or less |
| Head: mean error of the outline and of the profile | 1mm or less |
| Head: how far the chin tip is ahead of the profile 12 to 20mm above it | 5mm or less |
| Head: how far the chin tip is behind the profile 12 to 20mm above it | 20mm or less |

Besides the numbers, look at the 4 images in `.tmp/<name>-check/`.

| Image | What to look at |
|---|---|
| `fit.png`: the outlines of the body (red) and head (blue) drawn over the turnaround | Are they on the lines where skin is visible, and inside the lines where there are clothes? |
| `fit-around.png`: the body and the head from 8 directions each | Seen diagonally and from behind, do they look natural as a human body and an anime head? Is anything crushed or twisted? |
| `fit-hand.png`: the hand from many directions | Does it continue straight from the arm, and is it not too large for the body? Are any fingers joined or twisted? |
| `fit-expressions.png`: the expressions side by side | Do the eyes close completely, and are the mouth and cheeks free of flaws? |

![Body and head references drawn over the turnaround](images/reference-fit.webp)

- If only the body bones are far off, suspect the positions in `skeleton.py`. If only the outline is off, use `measure.py` to see whether clothes or hair are mixed into the ranges read from the design sheets.
- If the shape of the face is crushed, suspect the range of heights read from the design sheets. In a past case, the skin of the neck and the lines of the nose and mouth were taken for the outline.
- If the chin tip is too far ahead, look at the side views from `low` up. Something other than the face, such as a collar or a hand, may be mixed into the profile line.
- If the chin tip is too far behind, look at the side views from `low` to 20mm above the chin tip. Something in front of the face may be mixed into the profile line, or the neck may show higher than the 12mm that are looked at. Correct `chin` if it is not the height of the chin tip, or raise `low` above the heights that do not show the chin.
- Condition to continue: `ningyo model:pass <name> reference` passes, and the 4 images have no flaws. After it passes, save `reference/*.npz` by the project's rules. If you change the design sheets, `art.json` or `skeleton.py`, start again from making the references.

## 3. Modeling

- Input: the table of measurements, the character references, the design sheets
- Output: a VRM 1.0 file

Work from the base up, in the order of the steps below. Each step is done as described in [How a step runs](#how-a-step-runs).

| Step | What to make | Reference | Condition to continue (decided by `ningyo model:pass <name> <step>`) |
|---|---|---|---|
| `skin` | Neck and upper chest, forearms, legs | Body reference | The distance from the reference and the dents are within the limits |
| `hand` | Palms, fingers, nails | Hand reference | The size ratios, the surface error and the shape of the finger joints are within the limits. The fingers do not collapse when bent |
| `clothes` | Torso, sleeves, hem, collar and shoes, in plain colors | Body reference, turnaround | The reference does not poke through, and does not stick out in any direction. The outline below the chin matches the turnaround |
| `head` | The head shape, and a face with openings for the eyes and mouth | Head reference, face design sheet | The errors of the surface, the 4 eye corners, the outline and the depth are within the limits. The mouth line matches the face design sheet |
| `eyes` | Edges of the eye openings, sclera, irises, highlights, eyelashes, eyelid creases | Head reference, face design sheet | The look of the irises and sclera from diagonal views, the depth and the thickness are within the limits. The lines and irises match the face design sheet |
| `expressions` | 5 emotions, blink, 5 mouth shapes. The export splits the blink into `blinkLeft` and `blinkRight` | Expression reference, expression samples | The cheek and jaw motion, the dents and the unclosed eye area are within the limits. No surface is flipped |
| `hair` | Hair surface and hair strands | Turnaround, face design sheet | The outline of the whole body, the skin of the profile and the visible iris area are within the limits. The head values also stay within the limits |
| `texture` | Textures of the skin, irises and clothes, shading, outlines | Design sheets | The color difference is within the limits. The shapes of the body and head also stay within the limits |
| `weights` | Bone weights, the decision of what swings, swinging parts | Weights of the body reference, design sheets | The automated tests pass (no stretching or poke-through when the model moves). Every candidate for swinging is decided with a reason, and the VRM matches the record |
| `accessories` | Removable parts | Accessory samples (`design/accessory-<accessory>.png`) | The errors of the shape, color and pattern are within the limits. Each accessory is a separate part, and the automated tests pass |
| `motion` | A motion for each role, and the motion set | "Behavior" and "Motions" of the character profile, gesture samples | The roles and expressions of the profile are all there, and the motions stay within the range of the character's behavior. The decision between shared and custom, and its reason, are recorded. At the peak of each custom motion, the pose is within the ranges decided from the drawing |

- To see only the values of unfinished work, use `ningyo model:check <name> <area>`. An area is `body`, `head`, `expressions`, or the name of a body part defined in `body.parts` of `art.json` (for example `legs forearms`). The comparison with the design sheets prints all the values, so you may ignore a `✗` for places you have not made yet.
- `hair`, `texture` and `weights` have no reference, or their flaws are hard to see in numbers. Also look at the captures of `ningyo model:look <name>` in those steps.

How to make each body part is in [`sculpting.md`](sculpting.md). The required expressions follow the requirements of the consuming app, which the project decides.

- Condition to continue: the records of all 11 steps other than `reference` and `final` are "passed", and all the expressions that the consuming app needs are there.

## 4. Final check

- Input: the VRM, the design sheets, the character references
- Output: the numbers (`art.json`, `reference.json`) and images in `.tmp/<name>-check/`

`ningyo model:pass <name> final` rebuilds the VRM, compares every part in 2 ways, and runs the automated tests (to only compare, use `ningyo model:check <name>`). This is where you confirm that a later step has not broken an earlier one. The vertices of the VRM are stored in the pose of the design sheets, so they can be compared without a browser.

### Limits

The limits are the same for all characters. `tools/sculpt/limits.json` is the source of truth. When a value is outside its limit, it is marked with `✗` and the command fails.

- Do not make the shape worse to satisfy a limit. If the design needs an exception, write it with the reason in the `art.json` of that character.

  ```json
  "limits": { "reference": [{ "for": ["head /", "outline error"], "max": 18, "why": "there is an ornament joined to the hair beside the cheek" }] }
  ```

- A value that could not be measured (infinity or NaN) always fails, even if an exception leaves out the limit on that side. It is shown as `could not be measured`. A body part that has no surface to compare within its `height` also fails, and its name, the reason and the heights are shown.
- The current values were set from the result of the first model plus some margin. When new characters are finished and stay below a limit, make that limit stricter.

### Comparison with the design sheets (`tools/sculpt/quality.py`)

![Comparison with the turnaround](images/check-art.webp)

From left to right: design sheet, model, difference (`art.png`). Red is only in the design sheet, and blue is only in the model.

- See-through parts are laid over what is behind them, as on the screen. A part with an opacity of 0, such as a blush that only an expression shows, does not change the colors.
- White clothes and hair can have the same color as the background, so what is enclosed by the outline counts as the body. A gap that is open to the background in the opposite view does not count as the body (when it is larger than 400 pixels). Write a gap that is closed in both views in `open` of the settings. The references are fitted to the same outline.
- The mouth line is looked for by how much darker it is than the skin, so its position and width are also measured when it is only 1 or 2 pixels wide.

| What is measured | Limit | Where to look when it is outside |
|---|---|---|
| Outline overlap | 0.9 or more | The cross-section table of the body part that is colored in the difference image. If a gap where the background shows is red, see `open` in [Settings](#settings-in-artjson) |
| Outline error, mean and worst 5% | 6mm, 20mm or less | Same as above. The worst 5% shows differences in the shape of hems and hair tips |
| Color difference (median ΔE) | 8 or less | The material color and the base color of the texture |
| Profile skin overlap | 0.7 or more | The hair that covers the side of the face |
| Visible iris area in the profile (ratio to the design sheet) | 0.6 to 2.0 | The depth of the outer eye corner, and the hair at the side of the face |
| Overlap of the iris, lashes and mouth line | 0.6 or more | The coordinates of the lines, and the scale of the face |
| The same, center offset and size difference | 1.5mm or less | Same as above |
| Triangle count, file size | 300,000, 20MB or less | The fineness of the modeling (`h`), the size of the textures |
| Area flipped by an expression | 12mm² or less | The movement of the edges of the eyelids and mouth |
| Folded hair strand area | 100mm² or less | The code that moved the strand edges (the height where it switches) |
| Scalp visible through hair gaps, back side of hair strands | 1mm² or less | The hairline and the roots of the strands. Measured only for characters with `face.scalp` in the settings |
| Skin around the ears from rear views | 60mm² or less | The sideburns, and the hairline behind the ears. Measured from 100 to 150 degrees left and right, for the skin that is above and behind `face.temple` (height and depth) in the settings. A thin line of 30mm² remains right at the base of the ears, so the limit is twice that |
| Degenerate triangles, weight sum, non-finite values, UV outside the texture | Almost 0 | The calculation you changed last |

### Comparison with the references (`tools/sculpt/compare.py`)

The worst view and the coordinates of the place are printed next to the value. The values of all views are under `by_view` in `reference.json`.

![Comparison with the body reference](images/check-body.webp)

`reference.png`: gray is the model, and the red line is the outline of the body reference. The top row is level, and the bottom rows are seen from 30 degrees above and below.

![Comparison with the head reference](images/check-head.webp)

`reference-head.png`: the model is on top, and the head reference is below. They are seen up to 90 degrees left and right, from above and below, and diagonally from above and below.

![Comparison with the expression reference](images/check-expressions.webp)

`reference-expressions.png`: the left 3 columns are the model, and the right 3 columns are the reference. Each row is one expression, seen from the front, diagonally and straight from the side (the image shows only a part). The shapes of the mouth and eyebrows differ because they were matched to the expression samples. This is not a mistake.

| What is measured | Limit | What it tells you |
|---|---|---|
| Skin: distance from the reference, mean and 95% | 8mm, 18mm or less | The thickness of the neck, the shape of the legs and forearms |
| Clothes: reference poke-through ratio | 3% or less | Poke-through of the body under the clothes |
| Clothes: intersections of the pairs in `body.apart` | 0 | Poke-through between cloth and cloth, and between cloth and skin |
| Skin and clothes: dents | 1mm or less | Dents at the seams |
| Body outline: reference overhang | 12mm or less in every view | Places thinner than the body when seen diagonally or from above and below |
| Head: distance from the reference, mean and 95% | 2mm, 6mm or less | Wrong depth of the cheeks, forehead and temples |
| Head: how far the chin tip is ahead of the profile 12 to 20mm above it | 5mm or less | Whether the chin sticks out. It is measured on the model alone, below `low` of `body.face` too |
| Head: depth of the 4 eye corners | 3mm or less | Whether the outer eye corners are too deep |
| Head: outline error, depth error | 15mm, 8mm or less in every view | Whether the shape of the face changes when seen diagonally, from below or from above |
| Head and expressions: dents | 0.35mm or less | Whether the cheeks dent, for example when the mouth opens |
| Expressions: cheek and jaw motion error | 8mm or less | Whether the amount and area of the skin movement are far from the reference |
| Expressions: outline error | 15mm or less in every view | The profile and the jaw line when the mouth is open |
| Expressions: unclosed eye area | 1mm² or less in every view | Whether the sclera or iris is visible through a gap in the closed eyes |

A dent is measured at a point of the surface as how far the surroundings within 12mm rise above it on average. The value of the reference at the same place is subtracted.

Regular pleats are not dents. Where a body part has valleys beside each other with ridges between them, and at least one is over 1mm by the measure above, a point is compared only with the surface before and behind it along the pleat. So a dent in a valley or on a ridge still counts, and so does a valley that is deeper than the ones beside it, or a groove across the pleats. A single groove, such as a bad seam, is not a pleat. So do not raise the limit of a part only because it has pleats.

- The head outline is compared without the chin tip and the area behind the ears. The chin tip has its own value in the table above. The excluded places are not filled in as holes, so a neck or ears on the reference do not change the outline.
- On the head, the checks look only at the area from slightly above the eyebrows down, and in front of the ears. Check from the forehead up and the back of the head by looking at the images.
- Condition to continue: all the limits are satisfied, and the comparison images have no flaws that the numbers do not show.

## 5. Visual review

- Input: a VRM that passed the checks
- Output: a list of things to fix

Look for flaws that the numbers do not show. **Do not stop after looking only from the front.**

```sh
# Put the body from 16 directions, the face from 14 directions and all expressions (front and diagonal) into 3 images in .tmp/<name>-look/
ningyo model:look <name>

# All shared motions, at 3 times and from 3 directions
ningyo run tools/shoot-motions.ts .tmp/<name>-motions <name>

# Close-up of a place you want to check (only this one needs ningyo viewer started first)
# orbit is: direction, angle looking down (negative looks up), height of the center, height of the captured range, left-right position of the center (m)
ningyo run tools/shoot.ts .tmp/face "model=<name>;motion=;orbit=40,0,1.5,0.15;happy=1"
```

Captures with `orbit` are in the T-pose. To look in the same pose as the turnaround, use `view=art-front` and similar values instead (they cannot be used together).

Seen straight from the side, the face is in front of the center of the body, so move the center left or right for a close-up. If the range is less than 0.1m, the camera may go inside the head.

Where to look:

- **Face**: the eyes and cheeks at 30 to 60 degrees; the skin of the temples that sticks out over the edge of the hair; the eyelashes and inner eye corners straight from the side (is there a hole at 75 to 90 degrees?); the hair parting from above; the chin tip from below; the back of the head from behind and below (is there a hole?).
- **Expressions**: Can you tell each emotion at a glance, and is it as good as the sample? Do fragments appear at the outer corners of the closed eyes? Does the face stay free of flaws in every emotion when it is combined with blinking, talking and so on?
- **Hair**: steps where hair strands are cut, black lumps at the hair tips, sharp bends when the head shakes.
- **Eyes**: Do the eyes look crossed, turned outward or all white from any direction? Can you tell where the character is looking, even from far away?
- **Character**: Do the idle pose, the expressions and the motions match "Behavior" in the character profile, and avoid everything in "Never does"? Next to a motion with the same role from another character, can you tell them apart?
- **Clothes**: the armpits when the arms are raised; deeply bent elbows and the cuffs (from the side and diagonally below); under the collar; legs coming out of the hem.
- **Hands**: Are they too large for the body or face? Do the fingers have steps, bulges or kinks? Does the fist collapse? In motions that touch the face, do the fingers stab into it or float above it?
- **Outlines**: black dots or triangles on the outside of the clothes. They are a sign of flipped surfaces.

For a black dot or line, add `pick=<x>,<y>` to the capture. It shows which surfaces and materials overlap at that point. The tool list is in [`tools.md`](tools.md).

- Condition to continue: there are no flaws. If you find one, **add a way to measure it to stage 4 or the automated tests before you fix it**, and go back to the matching step of stage 3.

## 6. Finishing

1. Put `characters/<name>/<name>.test.ts` in place, and pass to `checkVrm` the names of the swinging parts and the checks that suit the build of the body (see [Which check covers what](#which-check-covers-what)). The `weights` step uses this file, so put it in place before that step.
2. Save the motions in use (`motions/*.vrma`), and the shared `motions/graceful-idle.vrma` that the automated tests use, by the project's rules. Choosing and making motions is already done in the `motion` step ([`motion.md`](motion.md)).
3. Add to `characters/characters.json` which character this model is a variation of, and the name to show on screen (the format is in [Motion set](motion.md#motion-set)).
4. Write what you changed during the work back into `docs/business/<name>.md`.
5. Pass `ningyo check`.
6. Pass `ningyo model:pass-all <name>`, and check that `ningyo model:status <name>` shows all 13 steps as "passed". Save this VRM, the character references and the design sheets by the project's rules, and then open a PR.
7. Register with the consuming app and deliver by the project's rules. If there are no rules, do not do it.

- Condition to continue: `ningyo check` passes completely, and the person who ordered the model has approved the appearance.

## Rights and terms of use

- GNM Body, the body reference, is under Apache 2.0. Vita, the reference for the head, expressions and hands, may be modified and redistributed. The sources and the records of what was confirmed are in [`reference/gnm/`](../reference/gnm/README.md) and [`reference/vroid/`](../reference/vroid/README.md).
- Do not put the surfaces or textures of the references into the finished VRM. The only exception is the legs described in [2. Making the references](#2-making-the-references).
- The owner of the project confirms the rights to their own design sheets and the terms of the tools used to make them. Decide terms of use that fit, and write them in `vrm-meta.json` (the format is in [Export](sculpting.md#export-toolssculptvrmpy)).

## Settings in `art.json`

| Item | Meaning |
|---|---|
| `image`, `metres_per_pixel`, `ground` | The turnaround, the length of 1 pixel, the row of the feet (a whole number or a fraction; see [2-1](#2-1-measuring)) |
| `views` | For each view: the center column (`middle`, a whole number or a fraction; see [2-1](#2-1-measuring)), the direction that is the right of the image (`across`), the direction toward the viewer (`toward`), and the heights where the profile is compared (`face`). `open` is needed only for a gap between body parts, such as an arm on the hip, that is closed all around in both opposite views: one point inside each gap, as `[column, row]` in pixels of the image. The measurements for the references and the comparison with the design sheets both use it |
| `hands` | Nothing farther from the center than this is compared, because the direction of the hands differs from the design sheets |
| `skip` | Parts to leave out of the comparison (accessories) |
| `face` | The scale, center and chin tip of the face design sheet, and the ranges to compare (`box`, `eyes`, `mouth`; see [2-1](#2-1-measuring)). `iris` is the iris color. `eye_shift` is the amount that puts back a correction made to a left-right eye offset in the design sheet |
| `hand` | Settings for fitting the hand reference (size and so on) |
| `body.fit` | The ranges where the body reference is fitted to the design sheets, the thickness of the cloth, and the torso widths measured by hand (see [2-2](#2-2-body-toolssculptfitpy)) |
| `body.parts` | The body parts to compare with the reference. You choose the names. `skin` measures the distance from the reference, and `clothes` measures poke-through |
| `body.face` | The face landmarks (`marks`; see [2-1](#2-1-measuring)), the lower end for comparing the head shape with the reference (`low`, 14mm above the chin tip), and the ellipses that are not compared (`skip`: for the eyes, nose and mouth, the left-right position and height of the center, half the width, half the height) |
| `accessories` | The sample for each accessory node. `image` is the sample image. `views` has, for each named direction to compare, the frame in the image (`box`: left, top, right, bottom in pixels), the length of 1 pixel (`metres_per_pixel`), the directions that are right and up on the screen when looking at the model (`across`, `up`: in the same coordinates as the bones, at right angles to each other), and the materials to compare (`only`: all of them if not written) |
| `limits` | Exceptions to the common limits. Write them only when needed, together with `why` (the reason) |

## Which check covers what

| Check | What it covers | When it runs |
|---|---|---|
| `model:reference` | The error between the character references and the design sheets | By hand, every time you make the references |
| `model:ready`, `model:pass` | The materials and references before a step, and the result and record of each step | By hand, at the start and end of a step |
| `model:pass-all` | Every step in order, with one VRM | By hand, before finishing and after the tools version changed the shape |
| `model:judge` | The record of the verdict after looking at the images from many directions | By hand, after the final check |
| `model:check` | The error from the design sheets and references, defects in the mesh and weights, the movement of the expressions | By hand, every time you rebuild |
| Automated test (`tools/model/check-vrm.ts`) | What a VRM needs to work, and flaws when it moves | `ningyo check` |
| Automated test (`tools/motion/clips.test.ts`) | Broken poses in the shared motions | The checks of the tool developer |
| `tools/motion/review.ts` | Whether the roles and expressions of the profile are all there, whether there is a decision between shared and custom, whether the motions stay within the range of the character's behavior, and whether the pose at the peak of each custom motion is within the ranges decided from the drawing | The `motion` and `final` steps |
| `tools/model/swing.ts` | Whether every candidate for swinging is decided with a reason, and whether the springs and colliders of the VRM match the [record](sculpting.md#record-of-the-swinging-parts) | The `weights` and `final` steps |
| Visual review | Appearance that none of the above shows | Before finishing |

`check-vrm.ts` looks at: whether the required bones and expressions exist, the T-pose, the VRM version, the triangle count, how much the surfaces stretch when the shared motions are applied, that there are swinging parts, and that the hair does not sink into the colliders.
Depending on the build of the body, you can add the following.

| What to pass | What it checks |
|---|---|
| `accessories` | Each accessory is a separate part that can be put on and taken off |
| `skirt` | At the height of the hem, the legs do not go outside the ring of skirt bones. Pass the name of the springs without their numbers: with `"Hem"`, the ring is `Hem0`, `Hem1` and so on. It needs at least 3 springs, in the order around the hem. A spring with another name, such as `HemFront`, is not part of the ring |
| `apart` | Neighboring fingers are not joined |
| `palm` | The palm has no folds or holes |
| `shut` | The eyes close completely in the expressions you pass, and more than half of the iris vertices of each eye are visible from the front in the neutral face. The surface of the iris itself does not count as hiding them. With `blink`, also that `blinkLeft` and `blinkRight` each close one eye and leave the other as it is |
| `wink` | The left and right blinks are there, each moves only its own side, and together they equal the blink. Checked unless you pass `false`. Do that only for a VRM that was made without them and cannot be rebuilt with these tools |
| `body` | The bone lengths and the shoulder line do not go far from the body standard ([`reference/anime/`](../reference/anime/README.md)). If a size differs for a reason, write the allowed difference in the test. For a body with hair tied high, pass the head material to `top`, so that the top of the head is not measured at the hair |

Poke-through, folded cloth, and holes that show the background during motions are checked by `checkStrain` in `tools/model/check-strain.ts`. Poke-through is judged only in the motions of the model's motion set (the next section). Folds, holes, sinking and separated pieces are also measured in extreme poses; write the highest allowed value of each in `limits` in the character's test. When a motion pokes through at its peak, fix it in the order of [When the peak pokes through](motion.md#when-the-peak-pokes-through).

After you rebuild, pass `ningyo check` on your machine before you commit. With `REPORT=1`, the measured values are printed too ([`tools.md`](tools.md)).

### Visible poke-through

Where one surface comes through another, they cross in a line. The check measures how much of that line can be seen from outside, from 8 directions around the body, every 0.1 seconds. Crossings that other surfaces hide do not count. The number of crossing triangles is only printed.

```ts
checkStrain(name, {
  pairs: ["Hand:left/Coat:right", "Leg/Skirt+SkirtLining", "Hair/Coat"],
  skin: ["Face", "Neck", "Hand", "Leg"],
  close: ["Face", "Hand@Hand|Index|Middle|Ring|Little|Thumb"],
  limits: { "fold/Coat": 30 },
  own: { "deep-bow": { "fold/Coat": 90 } },
  kept: [{ motion: "wave", pair: "Hair/Coat", mm: 70, seconds: 1.2, why: "A lock rests on the collar. At the normal size it looks like it lies on top" }],
});
```

| Item | What to write |
|---|---|
| `pairs` | The pairs of parts that must not show through each other. Join several materials of one side with `+`. Parts that are joined on purpose, such as the root of a tail and the slit it comes out of, do not belong here |
| `skin` | The materials of the skin and the body |
| `close` | The surfaces of the face and the hands. If the material of the hand also covers the arm inside the sleeve, choose the bones with `@`, or every place on the sleeve counts as near a hand |
| `limits`, `own` | The limits for `fold`, `hole`, `sink` and `loose`, and the values that differ in one motion or extreme pose |
| `kept` | The poke-through that stays on purpose: the motion id, the pair exactly as in `pairs`, the longest visible length (`mm`), how long it may stay longer than the length that may stay in the table below (`seconds`), and the reason (`why`). An entry without a reason fails, also where the VRM is missing. Its values cover the whole pair, so keep them close to what is measured |

The limits are the same for every character (`LIMITS` in `tools/model/visible.ts`). A pair fails when it stays over the first value for too long in one direction, or goes over the last value even once.

| Kind | Visible length that may stay | How long it may stay longer | Never over |
|---|---|---|---|
| `strict`: one side is `skin`, or the place is within 30 mm of `close` | 10 mm | 0.2 s | 30 mm |
| `cloth`: cloth and hair, elsewhere | 40 mm | 0.5 s | 150 mm |

They were decided on two finished models and one earlier version with a known flaw, by looking at the places near the values at the normal display size (1080p, about 0.6 px/mm, whole body and waist up) and enlarged.

| Kind | Value | How it looked at the normal size |
|---|---|---|
| `strict` | 24 mm for 0.2 s (a wrist at its own cuff) | Not noticed |
| `strict` | 15 mm for 3.3 s (fingers that pinch a cuff), 18 mm the whole time (a hand on its own frill) | Not noticed, because the hand is meant to touch there. 10 mm is only 6 px, so the limit stays there, and a touch like this goes to `kept` |
| `strict` | 61 mm at the start of a motion (fingertips in the trousers) | Hard to notice. Enlarged, the fingers look short |
| `strict` | 102 mm at the start of a motion (the same) | Three fingers look cut short. The limit for a moment is between 24 and 102 mm, and stays near the lower end because people look at hands |
| `strict` | 70 to 119 mm the whole time (dark tights against the dark layers behind them) | Not noticed, because both have the same color. Skin in another color would be, so the limit does not follow it. It goes to `kept` |
| `cloth` | 45 to 48 mm for 1 to 4 s (a ruffle at the cuff, the root of a tail) | Not noticed |
| `cloth` | 61 mm for 0.2 s, 105 mm for 0.3 s (a sash in a sleeve that swings past) | Not noticed while it moves |
| `cloth` | 104 to 123 mm for 3.5 s (the same sash in a pose that stops) | Hard to notice, because both are dark. Enlarged, a piece of the sash comes out of the outside of the sleeve. The final review sent the model back for this sash, so it has to fail |
| `cloth` | 146 mm in one moment (a frill that swings back) | Not noticed. Nothing longer than 150 mm that passes in a moment was seen, so it is the end of what was checked |

To decide them again, print the values with `REPORT=1`, capture the second and the direction of the values just under and just over a limit with `tools/shoot.ts` (`SIZE=1920x1080`, `view=full` with `turn`, and `view=upper`), and look at the images without enlarging them. Change `LIMITS` only for a reason that holds for every character. Do not raise it so that a model passes. What should stay in one motion goes to `kept`.

The check does not find:

- Skin that shows where no surfaces cross, such as an open seam or a gap between two parts. Look for it in the images.
- The first 0.3 seconds of a motion, when the swinging parts are still falling from the T-pose.
- Anything behind a surface with a cutout texture (`MASK`), such as lace. It counts as solid. See-through surfaces (`BLEND`) hide nothing.
- Poke-through in extreme poses. It is only printed with `REPORT=1`, because these poses are not delivered.
