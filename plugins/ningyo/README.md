# ningyo

Turns the design sheets of your character into a VRM 1.0 model that is ready to move, with motions that suit the character (VRMA). Claude Code models everything in code, and in each step one agent makes the part and another agent checks it. No 3D software to operate, and no 3D generation service.

![A fox-eared character made with this plugin. From the left: front, dancing with one hand raised, back, close-up of the face](docs/images/model.webp)

## Installation

```sh
claude plugin marketplace add elfuse-jp/okuyuki
claude plugin install ningyo@okuyuki
```

Restart Claude Code. Installing it for certain repositories only, CI, updating, and what to do when it does not appear are in [Installing, CI and updating](docs/install.md).

## First use

1. In an empty folder, run `/ningyo:project-setup`. It checks what is missing, asks for your approval before it installs anything, and makes the folder a project.
2. `/ningyo:character-design mina` decides who the character is with you, and writes the character profile.
3. `/ningyo:character-art-brief mina` writes an instruction for each design sheet, for you, an artist or any drawing tool, and checks the drawings that arrive.
4. `/ningyo:model-produce mina` makes the model and the motions from them, and checks each step.

If you already have a profile and design sheets, skip 2 and 3. The requirements are in [Character design](docs/character-design.md).
To see a model first, without any drawing, [export a neutral VRM](docs/install.md#export-a-neutral-vrm-from-an-empty-folder).

## Requirements

| Item | Condition |
|---|---|
| Claude Code | 2.1.91 or later (a version that can use plugin commands in Bash) |
| git | Any version |
| [Node.js](https://nodejs.org/) | 22.18 or a later 22.x version, or 24 or later. npm comes with it |
| [uv](https://docs.astral.sh/uv/) | Any version. uv downloads the Python used for modeling |
| [Google Chrome](https://www.google.com/chrome/) | Needed only for capturing. Modeling and checks work without it |

You can install Node.js, uv and Chrome later. After you install the plugin, `/ningyo:project-setup` checks what is missing, asks for your approval, and then installs it.

## Contents

| Folder | Contents |
|---|---|
| `skills/` | The skills. What each one does is in [the list of skills](https://github.com/elfuse-jp/okuyuki#skills) |
| `agents/` | 2 agents that make parts and 1 agent that checks them |
| `docs/` | The documents. Start from [`docs/INDEX.md`](docs/INDEX.md) |
| `tools/`, `viewer/` | Tools for modeling, motions and checks, the templates, and the viewer |
| `reference/` | The shared references. Their sources and terms are in [Asset sources and terms](#asset-sources-and-terms) |
| `bin/` | `ningyo`, the command of the tools. Claude Code makes it available in Claude's Bash |

## Code license

The tools, skills and documents are under the MIT License. The full text is in `LICENSE` at the top of the repository that distributes this plugin. The assets below follow their own terms.

## Asset sources and terms

| Asset | Source | License | Redistribution |
|---|---|---|---|
| [`reference/gnm/`](reference/gnm/) | Processed from Google's GNM Body ([details](reference/gnm/README.md)) | Apache 2.0 ([full text](reference/gnm/LICENSE)) | Allowed. Include the license text and a description of the changes |
| [`reference/vroid/`](reference/vroid/) | The head and left hand cut out of Vita by pixiv Inc. and coati ([details](reference/vroid/README.md)) | VRM 1.0 terms (<https://vrm.dev/licenses/1.0/>) | Allowed. Modified versions are allowed too, and no credit is required |
| [`reference/human/`](reference/human/) | Values measured from Blender's Human Base Meshes (Dan Ulrich, Paul Kotelevets) ([details](reference/human/README.md)) | CC0 | Allowed |
| [`reference/anime/`](reference/anime/) | The human body values above, moved toward the sizes of a pixiv sample ([details](reference/anime/README.md)) | The original values are CC0. The sample is under the VRM 1.0 terms, and only its sizes were used | Allowed. Both may be modified and redistributed |
| [`docs/images/`](docs/images/) | Captures of models made with the tools of this plugin, and images from the checks. The original design sheets were made with kie.ai, an image generation service. The images that compare with the references also show the shapes of GNM and Vita above | MIT (same as the code) | Allowed |

The person who makes a model with this plugin decides its terms of use (see [Rights and terms of use](docs/pipeline.md#rights-and-terms-of-use)).
