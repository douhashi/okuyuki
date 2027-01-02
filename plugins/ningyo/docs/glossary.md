# Glossary

The single source of truth for the terms used in the documents, the skills, the tool messages and the code comments. Always call one thing by one name.

## Process

| Term | Meaning |
|---|---|
| step | A unit of the production work. There are 13 steps, and commands take their ids (see [How a step runs](pipeline.md#how-a-step-runs)). Each step has 4 phases |
| bare-skin parts | What the `skin` step makes: the shapes of the visible skin of the neck, forearms and legs. No colors are painted in this step |
| final check | What the `final` step does: compare every part again, then look at images from many directions and give a verdict |
| passed | A state of a step. Its checks passed, and nothing they depend on has changed since |
| needs re-check | A state of a step. Its checks passed, but something they depend on has changed since |
| not done | A state of a step. Its checks have not passed yet |
| needs visual review | A state of the `final` step. Its checks passed, but no verdict has been recorded yet |
| needs revision | A state of the `final` step. The recorded verdict is `revise` |
| verdict | The result of the visual review: `approve`, `revise` or `waive` |
| approve | A verdict. There are no flaws |
| revise | A verdict. Fix the flaws, then check again |
| waive | A verdict. The person who ordered the model decided to ship it with a flaw left in |
| limit | The lowest or highest value a measurement may have to pass. The defaults are in `tools/sculpt/limits.json` |
| source hash | The hash of the files a check depends on. If it no longer matches the record, the step needs a re-check |
| handoff | The 4 lines an agent passes to the newly started agent that continues its work: `To fix`, `Tried`, `Current values` and `Images to look at` (see [Handing work to a new agent](pipeline.md#handing-work-to-a-new-agent)) |
| project | The user's repository, which holds the character profiles, design sheets, models and motions |
| consuming app | An app that loads the finished VRM and motions and shows them |
| template | The starting files copied into a new project or a new character |
| cache | Extracted files or computed results kept for the next run |

## Design and references

| Term | Meaning |
|---|---|
| character profile | The document that defines a character: role, persona, behavior, motions and appearance (`docs/business/<name>.md`) |
| design sheet | An image the modeling starts from: the turnaround, the face, the expressions, the gestures and the accessory samples |
| turnaround | The design sheet that shows the front, left, back and right views side by side (`turnaround.png`). Left and right are the character's own |
| sample | A design sheet that shows expressions, gestures or an accessory |
| measuring | Reading the scale, positions and joints from the pixels of the design sheets and writing them into the settings |
| landmark | A fixed point of the face, such as the eye corners, the nose tip, the mouth and the chin tip. Landmarks are used to fit the reference to the design sheets |
| reference | The standard of size and movement that the work is compared with. There are shared references for everyone, and character references made by fitting them to the design sheets |

## Modeling and motion

| Term | Meaning |
|---|---|
| modeling | Making surfaces and giving them shape. The shapes are made in code |
| area | A part of the model that a comparison looks at: `body`, `head`, `expressions` or the name of a body part |
| texture | An image applied to a surface |
| image | A picture that a check or a capture outputs, to be looked at |
| single image | An image of one direction, before the images are arranged in one |
| `changed`, `new`, `same` | What the capture tools say about an image, compared with the file that was there before |
| hair strand | One bundle of hair, made as its own surface |
| overlay copy | A copy of the eyebrows and other face lines, drawn over the hair so that the bangs do not hide them |
| outline | The line at the edge of a shape. The MToon outline |
| weight | How strongly each bone moves a vertex |
| spring bone | The VRM feature that makes hair and hems swing behind the movement of the body |
| bone chain | The bones of a swinging part, connected from the root to the tip |
| collider | A sphere or capsule attached to a bone so that swinging parts do not sink into the body |
| accessory | A separate part that can be put on and taken off, such as a hair ornament, a watch or glasses |
| motion set | The list of motions a model uses, one for each role (`characters/<name>/motions.json`) |
| shared motion | A motion that any character may use |
| custom motion | A motion made for one character |
| key pose | A pose at a turning point of a motion, together with its time |
| anticipation | A small move in the opposite direction before a motion starts |
| overshoot | Going slightly past a pose and coming back |
| poke-through | One surface showing through another, such as skin through cloth |
| visible length | How much of the line where two surfaces cross can be seen from outside (mm). It decides whether a poke-through passes |
