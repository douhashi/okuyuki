# Production rules of this repository

The production procedure is in `pipeline.md` of the documents that come with the tools. This file contains the 4 things that it leaves to the project under "What the project decides".
Replace each "TBD" before you start.

## Requirements of the consuming app

What the app that loads the finished VRM and motions needs (required expressions, visible range, background, who moves the gaze, scenes where motions play).

TBD. Until this is decided, make all the expressions that the automated tests look at, and assume that the whole body is visible.

## Preparing the design sheets

Who makes them, and with what. The highest cost allowed, and how to get confirmation.

TBD. If design sheets are missing, say what is missing and the requirements, stop, and ask the user. `/ningyo:character-art-brief <name>` writes the instructions for whoever draws them.

## Storing large files

Where to keep the design sheets, references (`reference/`), VRM (`dist/`) and motions (`motions/`), and when to save them.

TBD. If nothing is decided, they go into Git as they are, like the other files.

## Registration and delivery

How to deliver the finished VRM and motions to the consuming app.

TBD. Do not do it until this is decided.
