# Viewer

The single source of truth for the purpose and features of the viewer, which is used to check finished VRM and VRMA files.

## Purpose

The main place to check models and motions during production is **this viewer, not the consuming app**.

- It is a development page opened in the browser on your machine. It is not published.
- Trial files in `.tmp/models/` and `.tmp/motions/` are also listed. A trial file with the same name as a production file has `@tmp` after its name. A name without this mark always opens the production file.
- It only reads the output files, and does not change them.
- If loading fails, it shows on the screen which file has what problem.

## Features

| What to check | What you can do |
|---|---|
| Appearance of the model | Choose and switch models (put trial files and versions from before a fix in `.tmp/models/` to list them for comparison). Look from any direction. Look with a framing from the waist up. Look in the same pose and the same 4 directions as the design sheets |
| Bones | Show the bones over the model. List the bones the model does not have |
| Swinging parts (spring bones) | Move the body and watch the swinging. Show the colliders over the model |
| Accessories | If the model has removable parts, put them on and take them off one by one |
| Expressions | List the expressions of the model, change their strength, and combine several |
| Motions | Choose a VRMA, and play, pause, step by frame or loop it. Watch it combined with expressions |

## What it does not include

- **Editing models and motions**: that is the work of the production tools.
- **Adjusting transitions and interruptions by speech**: what these need is not a setting but the global defaults of the consuming app, so the viewer does not handle them (see [Where each setting is defined](motion.md#where-each-setting-is-defined)).
