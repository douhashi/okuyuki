---
name: character-art-brief
description: Makes the list of design sheets a character needs and a separate drawing instruction for each one, ready to hand to someone who draws by hand, a commissioned artist or an image generation tool, with base images for the pose and size. Also checks the drawings that arrive, and writes what to fix in words that can be sent as they are. It does not make drawings. Design sheets, turnaround, commission an artist, drawing instructions, prompts, check a drawing
argument-hint: "<name>"
---

# Getting the design sheets drawn

The target is `characters/$ARGUMENTS/design/`. The source of truth for the requirements is [5. Design sheets](../../docs/character-design.md#5-design-sheets). First read all of it. This skill has only the order and the decisions.
Answer the user in the language the user uses. **Do not make or retouch drawings, and do not choose a tool or a service for the user.** Anything that costs money follows the project's rules (`docs/development/pipeline.md`). If there are none, the user decides.

If drawings have already arrived, go to 4.

## 1. Check the materials

1. Read the character profile (`docs/business/$ARGUMENTS.md`). If it is missing, or the appearance is not decided, settle that first with `ningyo:character-design`. If there is no record that the user approved the person, ask now.
2. Ask who draws, or with what, if you do not know yet, and in which language to write the instructions. If the user has not decided, write them so that anyone can use them.
3. If the skin is dark, tell the user before anything is drawn that the measuring needs extra work (the end of [2-1. Measuring](../../docs/pipeline.md#2-1-measuring)).

## 2. Capture the base images

If `characters/$ARGUMENTS/build/` does not exist, start the character from the neutral template first. Then capture the 4 images by [Base images](../../docs/character-design.md#base-images), and open them. If something is missing for this, open `ningyo:project-setup`. Without Chrome the images cannot be captured, so go on without them, and say so in the instructions.
If the model has already been shaped into the character, do not capture again over the neutral images.

## 3. Write the instructions

1. Write `characters/$ARGUMENTS/design/brief.md`. At the top, put a table of every design sheet the character needs, in the order of drawing: file name, contents, size, images to attach, and state (not drawn, to fix, approved). Include one sample for each removable accessory in the profile.
2. Below it, write one instruction for each image by [Writing the drawing instructions](../../docs/character-design.md#writing-the-drawing-instructions). Put each one in its own code block, so that it can be copied whole.
3. Read each instruction again as someone who has nothing but that text and the attached images. If a word needs the profile, another instruction or this plugin to be understood, write out what it means.
4. Hand over **only the front view first**, with the images to attach. The others are drawn to match it, so tell the user that they come after the front view is approved.

## 4. Check the drawings that arrive

1. Put the drawing in `characters/$ARGUMENTS/design/` under its file name. If it is not a PNG, convert only the format. Do not enlarge it, fill in the background or fix the lines to make it pass. Keep separate views in `design/views/`, and make the turnaround from them as described in [Turnaround](../../docs/character-design.md#turnaround).
2. Run `ningyo model:ready $ARGUMENTS reference`, and read the lines about the drawings that arrived. Until everything is there and measured, it always ends with "cannot start yet": lines about sheets that have not been drawn, and "not measured yet", are not faults of the drawing.
   For a single view, which the command does not look at, check the size and the background color yourself against the same requirements.
3. Open the drawing, and enlarge the face, the hands, the feet and the edges. Go through the rules of its section in the source of truth one by one, and compare it with the profile and with the approved front view. For the heights of the 4 views, read the rows with `ningyo run tools/sculpt/grid.py`.
4. Separate what must be fixed (a requirement fails, or the shape cannot be decided from the sheets) from what may stay. If sheets or frames disagree but one of them settles the shape, do not ask for a fix: write in `brief.md` which one to follow. Do not ask to fix small mismatches either.
5. If something must be fixed, write a message that can be sent to the person who drew it as it is, in one code block. For each point, write where it is in the picture, how it is now, and how it should be, with the value if there is one. Say what is good and must not change. Do not use file names, commands or words of this plugin. For an image generation tool, also give the corrected full instruction.
6. Where the drawing differs from the profile but works well, ask the user which one to follow. If it is the drawing, change the profile.
7. Update the state in the table of `brief.md`.

## 5. Ask for approval

Ask twice. Show the images themselves, what you checked, and what you left as it is and why. Record each approval and its date in "Production notes" of the profile.

1. **When the front view meets the requirements.** After the approval, correct the other instructions to match the drawing where it differs from what you wrote (such as the side of the parting), and hand them over.
2. **When all the design sheets are ready.** Before you ask, check them against each other: the same person, style, hair, clothes and colors, and the conditions of [Before the next stage of work](../../docs/character-design.md#before-the-next-stage-of-work).
