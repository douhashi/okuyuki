---
name: project-setup
description: Checks that the prerequisites of ningyo (Node.js, uv, git, Google Chrome) are in place, explains how to install what is missing, installs it after approval, and continues to project initialization. Use it also when the `ningyo` command stopped and showed what is missing. Prepare, initialize, setup, install the prerequisites, `ningyo` does not work, new project
---

# Preparing the prerequisites

Guide the user to the point where they can start production. **Install things on this machine, and change settings, only when the user has approved each of them.** If you only look things up, you may go ahead without asking.
Answer the user in the language the user uses.

## 1. Look

Run `"${CLAUDE_PLUGIN_ROOT}/bin/ningyo" doctor` (written this way, it runs even where `ningyo` is not found).

- `✗` marks what you cannot go on without. `△` marks what is needed only for capturing.
- Without Node.js, the other items cannot be checked in one go. Install Node.js first, and run it again.
- If the only item is `✗ project`, go to 3. If nothing is missing, say so and go to 4.

## 2. Install the missing tools

1. Look up the OS and the ways to install that are available (`brew`, `winget`, the OS package manager, a version manager already in use). Do not install the same thing in two ways.
2. For each missing item, show the following and **ask which ones to install.** Let the user also choose what not to install and what to install on their own.
   - What it is used for. Without Chrome, modeling and checks still work
   - The command to run and where it installs
   - Whether it needs administrator rights, and whether it changes the shell settings (`PATH`)
3. Install only what was approved, with exactly the commands you showed. For anything that needs the administrator password, give the user the command and ask them to run it in their own terminal.
4. Run `doctor` again. If something you installed is not found, the new `PATH` has not arrived yet. Ask the user to restart Claude Code. If it is still not found, show the one line to add to `PATH`, and ask whether you may add it.

| Item | Requirement | Example of how to install |
|---|---|---|
| Node.js | 22.18 or a later 22.x version, or 24 or later. npm comes with it | The LTS from <https://nodejs.org/>. On macOS, `brew install node`. Linux packages can be old, so check the version first |
| uv | Any version | On macOS, `brew install uv`. On Linux, `curl -LsSf https://astral.sh/uv/install.sh \| sh` (it adds `PATH` to the shell settings. To prevent that, put `env UV_NO_MODIFY_PATH=1` before `sh`) |
| git | Any version | <https://git-scm.com/downloads>, or the OS package |
| Google Chrome | The stable release, installed in the standard location | <https://www.google.com/chrome/>. Chromium cannot capture |

Python does not need to be installed. When a modeling tool runs for the first time, uv downloads the right version and the libraries into the user's folder.

## 3. Make it a project

1. Ask whether the current folder may become the project. If it is not empty, show what is in it. If it is not a Git repository, also ask whether you may run `git init`.
2. Run `ningyo init` (if `ningyo` is not found, call it as written in 1). It does not overwrite files that already exist. For the items it lists under "add these" or "already there and different from the template", show the difference, and copy them only after approval.
3. With `npm ci`, install the libraries into `node_modules/` of this folder. In a repository without `package-lock.json`, follow the rules of that repository.
4. Check that `ningyo doctor` shows no `✗` and that `ningyo check` passes.

## 4. Continue to production

Go through the following while asking the user. Do not fill in values by guessing.

1. Replace the `null` values in `characters/vrm-meta.json` with the authors and the terms of use. The possible values are in [Export](../../docs/sculpting.md#export-toolssculptvrmpy).
2. Decide the `TBD` items in `docs/development/pipeline.md`. Anything that is not urgent can stay as it is.
3. Decide the character's name (lowercase letters, digits and hyphens) and display name. With `ningyo model:start <name> <display name>` and `ningyo model:build <name>`, show that a neutral VRM can be exported.
4. Tell the user how to go on, and finish. `/ningyo:character-design <name>` decides the character with them and writes the profile, `/ningyo:character-art-brief <name>` writes the instructions for drawing the design sheets and checks the drawings, and once both are ready, they can leave the rest to `/ningyo:model-produce <name>`. If they already have a profile or design sheets, they can skip that part. Also list what you installed, what you changed, and what you did not install.
