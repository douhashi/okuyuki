# Character design

The single source of truth for the procedure of deciding who to make and turning that into appearance and motions. This is "1. Design" of the [production process](pipeline.md).

In Claude Code, 2 skills help with this. `/ningyo:character-design` decides 1 to 4 and 6 with you by asking questions, and writes the profile. `/ningyo:character-art-brief <name>` writes the drawing instructions for 5, and checks the drawings that arrive. You may also do everything by hand.

## Approach

- **The person comes first, the design sheets come after.** If you start from the hair color or the clothes, you cannot answer "what would this person do?" in the steps that make the motions and expressions. When motions were made with only "feminine" as the standard, a calm character ended up with a motion that jumps for joy.
- **The source of truth for a character is `docs/business/<name>.md` in the project.** Read outside information, such as agent settings, past images and what the person who ordered the model said, once as material, and rewrite it here. Make it possible to make both the model and the motions from this document alone, without opening anything outside.
- If the outside material changes later, do not follow it automatically. Decide with the person who ordered the model whether to take the change in. If you do, change this document.
- **Translate the personality until it is in words you can build from.** If it stays "calm", everyone makes something different. Decide as far as "takes 1 second to start moving" and "does not raise the hands above the chest".

## Overview

| Procedure | What to decide | Where to write it, or the output |
|---|---|---|
| 1. Role | What the character is in charge of, and what tells them apart from the other characters | "Role" of the profile |
| 2. Persona | Personality, what they value, what they are bad at, distance from people | "Persona" of the profile |
| 3. Behavior | Translate the personality into stance, speed, hands, head and expressions. What they never do | "Behavior" of the profile |
| 4. Appearance | Hair, face, clothes, colors and accessories, and the reasons | "Appearance" of the profile |
| 5. Design sheets | The turnaround, the face close-up, the expression and gesture samples | `characters/<name>/design/` |
| 6. Motion design | How this person would move, for each role | "Motions" of the profile |

Ask the person who ordered the model for confirmation 3 times: **after 3** (when the character is decided), **at the front view of 5**, and **when all the design sheets of 5 are ready**. Do not start drawing the design sheets before 3. Record each approval and its date in "Production notes" of the profile.

## 1. Role

Write 1 to 3 sentences for each of these.

- What the character is in charge of. When does the user meet this character?
- Age and position.
- **What tells them apart from everyone who exists now.** Decide it in both appearance and motion. For the first character, write one feature of the appearance and one of the motion that will mark them apart from characters added later.

Write the materials you used and the date you read them in "Production notes".

## 2. Persona

Do not write items whose answers are never used. Blood type and birthday are not needed, because they show in neither the appearance nor the motions.

| Item | Question | Where it is used |
|---|---|---|
| Personality | What is it in 3 words? What happens when each one goes too far? | Everything |
| What they value | For what would they clearly say "that is wrong"? | Serious face, the motion of accepting a task |
| What they like | What are they doing when they relax? | Idle habits, accessories |
| What they are bad at | When are they troubled? What happens to them then? | Shy and troubled motions |
| How emotions show | When happy, troubled or angry, where does it show first: face, hands or voice? | Strength of expressions, order of movement |
| Distance from people | How do they treat the user and the other characters? | Greeting, direction of the body |
| Way of speaking and voice | How they refer to themselves, tone, pitch and speed of the voice | How the mouth opens, choice of the voice |

- Always include one weakness or one unexpected side. For a person with only good points, you cannot make shy or troubled motions, and they become similar to the others.
- After writing, replace the name with another character's name and read it. A sentence that still works does not describe this person, so rewrite it.

## 3. Behavior

Translate the persona into things that can be seen in the body. Check the visible range and the scenes where motions play in the requirements of the consuming app, which the project decides. Give priority to differences that show in the visible range.

| Aspect | What to decide | What it becomes when making motions ([`motion.md`](motion.md)) |
|---|---|---|
| Stance | Center of gravity, back, where the hands rest | The common standing pose (`hips`, `pelvis`, `chest`, both hands) |
| Speed | How fast movements start and settle, how long the pauses are | Times of the key poses. Length of the anticipation and the return |
| Size | How high the hands go, and how far from the body | Wrist position (`at`), how far the elbow sticks out (`elbow`) |
| Head | Which is the habit: nodding, tilting or turning away | The 3 directions of `head` |
| Hand habits | What the hands do when the person relaxes | 1 or 2 motions inserted into idle |
| Expressions | The usual face and the strongest face | The expressions to use and their strength |
| Never does | Motions and faces that would make them look like a different person | The standard for rejecting when choosing and fixing motions |

- **Always write 3 or more things they never do.** With this list, you can decide whether a finished motion passes without relying on taste.
- Put the table next to that of each existing character, one at a time, and check that at least 2 of stance, speed and size differ from every one of them. For the first character, go on without comparing.

Motions cannot contain the direction of the eyes. Make "looking down" with the direction of the head and an expression of the eyelids.

## 4. Appearance

- For each body part, write the design and the **reason**. The reason must be one of: role, persona, easy to tell apart, easy to make. Remove decorations that have no reason.
- Use at most 3 main colors, and repeat one of them as an accent in 2 or more places. The combination of hair, iris and clothes colors must not be the same as that of any existing character.
- Choose a hairstyle and a shoulder shape that can be told apart even when filled in black, side by side at the range and size visible in the consuming app.
- Choose clothes that do not get in the way of the behavior. Make the sleeves short for a person who uses their hands a lot. Avoid cloth with a wide hem or wide sleeves, because it easily sinks into the body when it moves.
- Limit the accessories to 1 or 2, and connect them to a hand habit or the role. Do not draw them on the turnaround. Make them as parts added later.

## 5. Design sheets

The design sheets are an input. They may be drawn by hand, commissioned or made with any tool. Only the conditions that the later stages need are written here. Who makes them and with what, the cost, and how to get confirmation follow the project's rules (see [What the project decides](pipeline.md#what-the-project-decides)).

- Put them in `characters/<name>/design/`, as PNG.
- Draw the same person in the same style on every design sheet.
- Make the background a plain light gray, with no shadows, text or frame lines. The figure is cut out by its difference from the background color. On the turnaround, the background color is taken from the top left corner, so do not let a figure overlap it.
- The skin is recognized on the assumption that it is a light color. For dark skin, first read the end of [2-1. Measuring](pipeline.md#2-1-measuring).
- `ningyo model:ready` checks the size, the aspect ratio and the background color (see [Requirements checked by the tools](#requirements-checked-by-the-tools)).
- The sizes of 1 pixel are measured from the first 2 characters. They are not confirmed lower limits. Use them as a guide.
- Do not chase small mismatches. They are averaged out in the modeling, so fix only drawing mistakes that stand out.

### Requirements checked by the tools

`ningyo model:ready <name> <step>` checks each design sheet that is there. If one is outside the requirements, it shows the sheet and the requirement, and stops. The values are the range that contains all the design sheets of the first 2 characters, plus some margin.

| Design sheet | Size | Aspect ratio (width ÷ height) |
|---|---|---|
| `turnaround.png` | Height of 1,900 pixels or more | 1.7 to 2.3 |
| `face.png` | Height of 1,900 pixels or more | 0.9 to 1.1 |
| `expressions.png`, `gestures.png`, `accessory-<accessory>.png` | Width of 1,900 pixels or more | 1.4 to 1.6 |

- The format is an 8-bit RGB or RGBA PNG without interlacing.
- The background color is checked in the top left and top right corners. The colors at 1.5% to 4% from the edges must satisfy both of these.
  - All of R, G and B are between 215 and 250, and the difference between the largest and the smallest is 16 or less (do not use pure white or a tinted background).
  - 95% or more of the pixels are within 8 of the median color (no pattern, unevenness or figure there).
- For accessory samples, it looks at `design/accessory-*.png` and the images that `accessories` in `art.json` points to.

The tools look at nothing other than what is listed here. Open the images to check the order of the figures, the style, and whether there is text or a shadow.

### Turnaround

Put 4 directions side by side in the one image `turnaround.png`. The other 3 directions are matched to the front view, so changing the front later means making all of them again. Get approval once for the front view, and then draw the back, left and right.

| Rule | Reason |
|---|---|
| From the left, the order is **front, left, back, right** (left and right are the character's own), and neighboring figures do not overlap | The image is cut and measured for each direction |
| The whole body is visible, and the arms are away from the body, about 50 degrees from straight down. 65 to 70 degrees for clothes with wide sleeves | The outlines of the armpits, sleeves and torso are measured separately |
| The palms face the front, with the 5 fingers spread apart. The direction is the same in all 4 views | The length and thickness of the fingers are read |
| The shoulders, hem and shoes are at the same height in all 4 views | Cross sections are measured at each height, so any offset goes straight into the shape |
| The height difference and the offset of the feet are within 12mm | `ningyo model:ready` measures them, and you cannot go on if they exceed it |
| The heights of the eyes, chin, collar and hem are within 6mm of the front view | Even when the body height is the same, the face alone easily shifts up or down in the side views. The tools do not measure this, so read the rows to check |
| Removable accessories are not drawn | They are made as separate parts. Keep their samples separately |
| 1 pixel is about 0.9mm (for a height of 1.65m, the figure is about 1,800 pixels tall) | Outline errors are compared in mm |

If the views are drawn as separate images, line them up into one turnaround. The images are a front view, a back view, and one image with both side views (the character's left side on the left).

```sh
ningyo run tools/model/line_up.py <front.png> <back.png> <sides.png> characters/<name>/design/turnaround.png
```

It matches the total height and the background color to the front view. Then read the rows of the eyes, chin, collar and hem in the output. If they are off, pass them to `--back` and `--sides` (the usage is at the top of the script). If the printed size ratio is far from 1, have the view drawn again.

### Base images

Images of the neutral template in the pose of the turnaround, to draw over or to attach to the instructions. They show the arm angle, the size of the figure and the height of each body part. Capture them before you change the shape of the model.

```sh
ningyo model:start <name> <display name>   # only if characters/<name>/build/ does not exist
ningyo model:build <name>
ningyo run tools/shoot-base.ts characters/<name>/design/base <name>
```

This makes `front.png`, `left.png`, `back.png` and `right.png` in `design/base/`. They need Google Chrome, and they are not design sheets, so the checks do not look at them. Tell the person who draws what differs from the design sheets.

- **The body is a placeholder.** Follow the pose, the scale and the heights, not the face, hair, clothes or thickness of the limbs. If the character has another height or build, change the proportions.
- **The palms face down.** On the design sheets they face the front, with the fingers spread.
- **The head looks small.** The template has thin hair, so it looks about 7 heads tall. The "6.5 heads" in the documents includes the thickness of the hair. Add the thickness of the hair on top of the head.
- **The soles touch the bottom edge.** Leave a margin on all 4 sides in the drawing.

### Face close-up

The face on the turnaround is small, and the lines of the eyes cannot be read. In `face.png`, draw the head of the front view large and sharp, with everything in the same position and the same shape. All the lines of the eyes, eyebrows and mouth are read from this design sheet. Make 1 pixel about 0.17mm.

### Expression samples

**Draw the samples first, and match the 3D to them.** If you decide by numbers alone, the changes are small, and the expression cannot be read even at full strength.

- In `expressions.png`, put 6 expressions (happy, relaxed, sad, angry, surprised, blink) in this order, 3 across and 2 down. Keep the position of the face and the thickness of the lines the same, so that only the difference in expression can be read.
- Change only the eyebrows, eyelids, mouth and cheeks, and draw every one at its strongest.
- Show "How emotions show" of the persona in each frame. Even for the same "happy", one person laughs with closed eyes, and another smiles only with the corners of the mouth.
- The samples show the strongest version. How much of it is actually used is decided in the "Motions" table.

### Accessory samples

Prepare a sample for each removable accessory in `design/accessory-<accessory>.png`. If you make it in 3D from the written profile alone, the connections between parts, the thickness and the back are not decided, and the shape becomes vague.

- Use the same lines, shading and number of colors as `face.png`. Do not draw a person, hands or arms.
- For each accessory, use 6 frames, 3 across and 2 down: front, side, back, top, diagonal, and a close-up of the finest part. Use an orthographic view without perspective, the same size in every frame, a plain light gray background, and no text or shadows.
- Make it thick enough that it does not disappear when shown small.
- In the back frame, the left and right are often drawn without being swapped (a part on the right in the front view is also on the right in the back view). Do not chase this. In the modeling, follow the front frame.
- Make 1 pixel about 0.06 to 0.11mm, and about 0.22 to 0.26mm for wide things such as glasses.

### Gesture samples

`gestures.png` is for deciding the poses that are typical of the character in an image first. It is the reference for the key poses of the motions. No sizes are measured from it.

- Draw 6 poses in one image, 3 across and 2 down, from the waist up. Put them in this order: idle, greeting, happy, thinking, bashful, hand habit.
- Turn the words of the "Behavior" table into the pose of each frame. Even with the same 6 roles, the place of the hands and the angle of the head make them look like different people.
- Change only the hand positions, the tilt of the head and the expression. Keep the size and direction of the body the same.
- Do not chase poses that cannot be drawn or frames where the fingers are distorted. It is enough if the direction and height can be read.
- If the colors or the expression differ from the profile, add a note to the profile that the image is a reference only for the poses.

### Writing the drawing instructions

One instruction makes one image. Write it so that a person who draws by hand, a commissioned artist and an image generation tool can all follow it, without the profile, this document or the other instructions. The points below are the ones that decided whether a drawing met the requirements.

Write these parts, in this order.

| Part | What to write |
|---|---|
| Purpose | What the image is, and that it is used to build a 3D model. "The front view of a character sheet for 3D modeling" |
| Attached images | For each one, what to take from it and what not to copy. "Image 1 is only a guide for the pose and the proportions. Do not copy its face, hair or clothes" |
| Character | Age, build, how many heads tall including the hair, impression. Then hair, face, top, bottom and shoes, one at a time. Repeat this in every instruction |
| Pose or layout | The direction of the body, the arms, the hands and the feet. For an image with frames, the contents of each frame |
| Style | Line, number of shading levels, how many folds. The same words in every instruction |
| Finish | Size, aspect ratio, format, background, and what must not appear |

For every image:

- **Say where a shape ends, not how big it is.** "The hair ends at the height of the chin, and nothing hangs below it", not "short hair". "The cuff ends just above the wrist bone, so that the wrist is visible".
- **Give left and right twice**: the character's own side, and the side of the picture. "The parting is on the character's left (the right side of the picture)".
- List the only colors that may be used, and what must not be there (ornaments, loose hairs, pockets, bags, logos). What is not mentioned tends to be added.
- Write the background as "plain, uniform light gray, about RGB 230 230 230, no gradient, no floor shadow, no guide lines, no text, no signature or watermark". On the turnaround, the face, the expressions and the gestures, also exclude the removable accessories.
- Leave a margin around the figure. Nothing is cut off, except where the framing says so.
- Do not name an artist or an existing work as the style. Describe the lines and the shading.

For each image:

| Image | What to state |
|---|---|
| Front view | Exactly one figure, perfectly frontal and upright, with both arms straight at the angle in [Turnaround](#turnaround). "Both hands open with the palms towards the viewer, 5 separate straight fingers with the background visible between all of them, 4 fingers and 1 thumb on each hand, wrists straight". A gap of background between the legs, if the clothes allow it |
| Back view | Attach the approved front view. Same pose, scale and position. The outline is the mirror image of the front view, and no face is visible. Describe the back of the hair, the collar, the hem and the shoes, because the front view does not show them |
| Side views | Attach the approved front view. 2 exact 90-degree views with a wide gap between them, on the same ground line: the character's left side on the left with the face towards the left edge, and the right side on the right with the face towards the right edge. "The arms are raised sideways in the plane of the body, so the near arm points towards the viewer and covers the middle of the torso, and the far arm is hidden. The palm faces the front of the body, so the near hand is seen edge-on from the thumb side, and no palm is visible" |
| Back and side views | List the places that must be at the same height as in the front view: hair tips, chin, collar, cuffs, hem, soles |
| Face | Attach the head cut out of the approved front view, enlarged. "Redraw this picture at full sharpness. Every outline stays at exactly the same position, size and shape". The head is exactly upright, and both eyes are at the same height |
| Expressions, gestures | "3 columns and 2 rows of equal frames that fill the whole picture, with one continuous background and no lines between the frames". The same head or body, the same size, at the same position in every frame. Say what may change, and that everything else is identical. Number the frames, and write the row and the place of each one |
| Expressions | Attach the face. For each frame, write the eyebrows, the eyelids and the mouth separately, at full strength. "Clear at a glance". No tears, sweat drops or symbols |
| Gestures | Attach the front view and the face. For each frame, write the place and height of each hand, the shape of the fingers, the tilt of the head and the eyes. A hand that does nothing also needs a line. No motion lines or props |
| Accessory | Attach the face, only for the drawing style. Split the object into parts, and give each one its size in mm, shape and color, and how it is joined to the others. Say in which direction the object lies in each frame. No person, no hands |

An instruction is finished when nobody has to ask a question before starting to draw.

## 6. Motion design

Make a table of how this person would move for each role. The role names are the same for all characters, and each character responds to the same cue in their own way. Use these names as they are for the keys of the motion set ([`motion.md`](motion.md)) too.

| Role | When it plays |
|---|---|
| `idle` | Always |
| `Greeting` | Cue for a greeting |
| `Happy` | Cue for when something went well |
| `Thinking` | Cue for thinking or waiting |
| `Talking` | Gesture of explaining |
| `Bashful` | Cue for being praised or feeling shy |

Even without a cue, they may be inserted during idle. Make every motion one that does not look strange without the conversation before and after it. For motions that belong only to this character (hand habits, motions of their role), decide names and add 1 to 3.
Before you add one, check the existing names: `Wave` (waves a hand), `Tuck` (tucks hair behind the ear), `CheckTime` (looks at a watch), `Promise` (accepts a task). If the meaning is the same, use that name.

- The table in the profile has 3 columns: the role, the motion with the pose at the peak, and the expression with its strength. The tools read it, so write each row in this form, with the role in the first column. The expression is `happy`, `relaxed`, `sad`, `angry` or `surprised`, and `none` if there is none. The words in the middle column may be in any language.

  ```markdown
  | Role | Motion and pose at the peak | Expression (strength) |
  |---|---|---|
  | `idle` | Stands with both hands folded in front. Now and then looks down at them | none |
  | `Greeting` | Raises the right hand to the chest and nods once | `happy` (50%) |
  ```

- The length is 4 to 9 seconds, and only idle is 10 seconds or more.
- Do not write motions that touch on "Never does".
- You may use a shared motion only when it fits the behavior. If it does not fit, make a separate motion.

## Character profile format

In `docs/business/<name>.md`, put the following headings in this order. Keep the headings as they are, including `### Never does`, even when the contents are in another language.

| Heading | What to write |
|---|---|
| `## Role` | The answers of 1 |
| `## Persona` | The table of 2. Fill in every item |
| `## Behavior` | The table of 3, and `### Never does` |
| `## Motions` | The table of 6. It has all 6 roles above |
| `## Appearance` | The table of 4, and the accessories |
| `## Production notes` | The materials used, the approvals with their dates, the body height and the body shape standard, how the cloth and accessory parts are made, the tools used |

In the 4 sections "Role", "Persona", "Behavior" and "Appearance", write only facts about the person and their looks. Put how to make things, how sizes are measured and file locations in "Production notes". Put the motions and the explanation of the gesture samples in "Motions".

For another model of the same character, do not copy the profile. Write `` Character, behavior, motions and appearance are defined in [`<original name>.md`](<original name>.md). `` to point to the document that defines the character.
When only the appearance differs, write `` Character, behavior and motions are defined in [`<original name>.md`](<original name>.md). `` and put `## Appearance` in the model's own document.

## Before the next stage of work

Next is [making the references](pipeline.md#2-making-the-references), where the body and head references are fitted to the design sheets decided here. Any offset in height or direction on the turnaround goes straight into the shape of the references.

- The first 5 headings of the profile are filled in.
- Compared with everyone who exists now (no comparison for the first character), at least 2 aspects of the behavior differ, and the combination of hair, iris and clothes colors is not the same.
- The person who ordered the model has approved the front view, the turnaround, the expressions and the gestures.
- The shapes and colors of the hair and clothes agree between the front and the back.
- The rights to the design sheets, and the terms of the tools used to make them, allow the way they will be used (see [Rights and terms of use](pipeline.md#rights-and-terms-of-use)).
