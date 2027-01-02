# Tool list

The single source of truth for the scripts used to capture, compare, inspect and check, for how locations are passed, for the tools version, and for the rules for adding a tool.
The details of the arguments are in the comment at the top of each script.

## Commands

Run the things you use every day as `ningyo <command>`. It is written the same way in Claude's Bash, in your own terminal and in CI (how to make it available in a terminal and in CI is in [Using it on your machine and in CI](install.md#using-it-on-your-machine-and-in-ci)).

- Run it in the top folder of the project. The command itself decides where the tools are and how to find the libraries, so you need no environment variables.
- If something is missing, it stops and shows how to get it. In Claude Code, `ningyo:project-setup` guides you.
- In a repository that uses another task runner, just call `ningyo <command>` from it.

| Command | What it does |
|---|---|
| `ningyo help` | Shows the list of commands and arguments |
| `ningyo doctor` | Checks whether everything needed is there, and shows how to install what is missing |
| `ningyo init` | Makes the current folder a project (see [Project initialization](#project-initialization)) |
| `ningyo run <script> [args...]` | Runs a tool from the lists below by its `tools/…` name. Any other path runs as a script of the project, in the same environment |
| `ningyo root` | Prints the location of the folder that contains the tools and the shared references |
| `ningyo test [vitest args...]`, `ningyo typecheck` | Automated tests, type check |
| `ningyo check` | Runs the type check and the automated tests together |
| `ningyo viewer` | Opens the viewer (http://127.0.0.1:5181/ ) |
| `ningyo model:start <name> <display name>` | Starts a new character from the neutral template |
| `ningyo model:reference <name>` | Makes the character references (body, head, expressions) from the shared references and the design sheets, writes them to reference/, and measures the result |
| `ningyo model:build <name> [--fresh]` | Builds the VRM of the character in code. Parts that did not change since the last build are reused, and each part is listed as `reused` or `rebuilt`. `--fresh` rebuilds everything ([how it decides](pipeline.md#reusing-the-parts-that-did-not-change)) |
| `ningyo model:check <name> [area...]` | Compares the VRM with the references and design sheets from many directions, and writes numbers and images to `.tmp/<name>-check/` |
| `ningyo model:ready <name> <step>` | Before a step, checks that the materials, the references and the earlier steps are ready |
| `ningyo model:pass <name> <step>` | Runs the checks of a step, and records it if they pass |
| `ningyo model:pass-all <name>` | Passes every step in order with one rebuilt VRM, and stops at the first one that fails |
| `ningyo model:judge <name> <verdict> <note>` | Records the verdict of the visual review from many directions, for a VRM that went through the final check |
| `ningyo model:status <name>` | Lists for each step whether it is passed, needs a re-check, or is not done. Once `final` has passed, also lists the steps that were last checked with an older VRM |
| `ningyo model:recheck <name>` | When the tools version has changed, rebuilds the VRM. If it is the same, only records the version |
| `ningyo model:look <name>` | Captures the body, the face and all expressions from many directions, and arranges them in `.tmp/<name>-look/` |
| `ningyo motions:build` | Exports the motions as VRMA, and prints the measured values |
| `tools/cli.ts` | The code of the commands in this table. Edit it to add or change a command |

## Capturing and comparing

These need the viewer. `shoot-around.ts`, `shoot-base.ts` and `shoot-motions.ts` start and stop it themselves. For the others, start `ningyo viewer` first.

`ningyo model:look` and the `tools/shoot*.ts` tools print one line for each folder, and name the images in it compared with the files that were there before:

```
.tmp/<name>-look/face/1: changed 02.png; new 06.png; same 00.png, 01.png
```

- `changed` and `new` images are written. `same` means that every byte is the same, so the file is left as it is. Which images to open is in [Which images to open](pipeline.md#which-images-to-open).
- The single images of `ningyo model:look` are in `<body, face or expressions>/<row>/<column from 00>.png`. The rows and columns are those of the arranged image.
- If a capture stops with an error, some folders may already have been written without being named. Do not trust `same` in the next capture, and open every image you need.
- When captures run side by side, give each one its own output folder. In a shared folder, one overwrites the images that the other compares with.
- The comparison images (`ningyo model:check` and similar) are not named this way. You see whether they changed only by opening them.

| Tool | When to use it |
|---|---|
| `tools/shoot.ts` | Captures with a chosen pose, time, direction, expression and framing. `name=` gives an image a file name instead of a number. With `pick`, it writes out the surfaces and materials that overlap at one point of the image. The environment variable `BG=#101014` changes the background color |
| `tools/shoot-around.ts` | Captures the body, the face and all expressions from many directions, and arranges them in 3 images (called by `ningyo model:look`). `BG` changes the background color |
| `tools/shoot-base.ts` | Captures the neutral model in the pose of the turnaround from 4 directions, as [base images](character-design.md#base-images) for drawing the design sheets |
| `tools/shoot-motions.ts` | Captures 3 images of every motion in `motions/`, to see whether the shape breaks during a motion. Choose the times, directions and zoom with `PARTS`, `TURNS` and `ORBIT`. Capture trial motions with `MOTIONS=.tmp/motions` (no other location can be captured) |
| `tools/contact_sheet.py` | Arranges captured images from before and after a fix, one above the other. Can enlarge a part such as a hand |
| `tools/model/beside_art.py` | Puts a part of the turnaround side by side with the same place of the model, captured from the same direction, at the same scale. Compares the textures of clothes, hair and shoes up close |
| `tools/model/line_up.py` | Cuts out the front, back, left and right images, matches the body height and background color, and arranges them as one turnaround. Images whose eyes, chin or hem are at a different height from the front are matched by vertical stretching. Does not need the viewer |
| `tools/model/outline_width.py` | Measures widths such as the shoulders, and the bulge of the outer line of the sleeves, on a front image, with the hair width as 1. Compares the shoulder width and height of the design sheet and the finished model |

## Inspecting a model

| Tool | When to use it |
|---|---|
| `tools/model/without.py` | Makes a copy of a VRM without the surfaces of the body parts you name. Use it to see places hidden by hair or clothes |
| `tools/model/strain.ts` | On a VRM with a motion applied, prints numbers for: crossing triangles (also the hidden ones) and sinking depth for each pair of materials, sharp folds in the cloth, holes that show the background at the crotch and similar places, and pieces that look separated because hair hides the middle (the temples of glasses). Use it to find which motion breaks, and at what second |
| `tools/model/check-strain.ts` | A check that measures the visible poke-through in the motions of the model's motion set, and folds, holes and sinking in those motions and in extreme poses. Call it from the character's test, and pass what [Visible poke-through](pipeline.md#visible-poke-through) lists |
| `tools/model/visible.ts` | On a VRM with a motion applied, prints how much of a poke-through can be seen from outside (mm), every 0.1 seconds, with the direction and the place. The check above uses it. Use it to find the second and the direction to capture |
| `tools/model/strain-worker.ts` | The part that the check above runs in a separate thread for each motion. Not used by hand |
| `tools/model/diff-vrm.ts` | Checks that what the consuming app relies on, such as the names of bones and expressions, is the same as in the previous version. When you change shared code, checks that the surfaces of other bodies do not change |
| `tools/model/swing.ts` | Compares the record of which parts swing with the springs and colliders of the VRM. `model:pass` of `weights` and `final` runs it |

The check (`tools/model/check-vrm.ts`) is called by `ningyo test`. With `REPORT=1 ningyo test characters --disable-console-intercept`, the measured values are printed too, not only pass or fail.
If the values of checks that passed are not printed, add `--reporter=default`.

## Modeling in code

Make new models with these. The process is in [`pipeline.md`](pipeline.md), and the method for each body part is in [`sculpting.md`](sculpting.md). `ningyo model:*` and `ningyo motions:build` call them in order, except for the measuring.

| Tool | When to use it |
|---|---|
| `tools/sculpt/init.py` | Makes an empty folder a project. Adds only what is missing: dependencies, settings, the entry point of the automated tests and folders (called by `ningyo init`) |
| `tools/sculpt/start.py` | Starts a new character: copies the neutral template (`tools/sculpt/template/`) and makes neutral references from only the shared references. A VRM can be exported even without design sheets |
| `tools/sculpt/measure.py` | Measures the turnaround at each height, and prints the ranges of the outline and skin as a table. Use it to decide the cross-section tables and bone positions |
| `tools/sculpt/grid.py` | Enlarges an image and draws a pixel grid over it. Use it to read the lines of the eyes, eyebrows and mouth. Also places the expression samples on the coordinates of the face design sheet |
| `tools/sculpt/gnm_reference.py` | Makes the human body reference (`reference/gnm/`) again from the published GNM Body |
| `tools/sculpt/step.py` | Before a step, checks the materials, the references and the earlier steps, and whether the design sheets meet the requirements. After the work, decides whether the step passes and records it. When the tools version has changed, rebuilds the VRM and compares the numbers with the kept one (the comparison and the tolerances are in `tools/sculpt/same.py`). `tools/sculpt/checks.py` runs its checks and decides which results can be [used again](pipeline.md#reused-checks) |
| `tools/sculpt/head.py` | Cuts the shared head and expression reference (`reference/vroid/head.glb`) out of Vita again |
| `tools/sculpt/hand.py` | Cuts the shared hand reference (`reference/vroid/hand.glb`) out of Vita again |
| `tools/sculpt/hand_fit.py` | Makes the hand reference of the character: sets the shared hand reference to the direction of the arm and a size that suits the body |
| `tools/sculpt/hand_check.py` | Compares the hands of the VRM with the hand reference. Measures the size, finger shapes, nails and collapse when bent, and makes images from many directions |
| `tools/sculpt/bend_check.py` | Bends the elbow to 90 and 130 degrees, and measures how much the cloth texture stretches and how jagged the drawn lines become |
| `tools/sculpt/fit.py` | Makes the body reference of the character: fits the body shape of the human body reference to the turnaround |
| `tools/sculpt/outline_test.py` | When you change how the points for fitting the body reference are chosen, checks that they are collected from the given ranges. Runs on standard Python only, in the checks of the tool developer |
| `tools/sculpt/face_fit.py` | Makes the head reference of the character: fits the shared head and expression reference to the face design sheet |
| `tools/sculpt/reference_view.py` | Makes images of the finished character references: drawn over the turnaround, and from many directions with all expressions |
| `tools/sculpt/face_table.py` | Prints a draft of the face shape table (width and depth) from the cross sections of the head reference. `face.py` in the template gets the table, closed at the top of the head and the chin tip, directly from `closed` in this file |
| `tools/sculpt/quality.py` | Places the VRM over the design sheets without a browser. Measures the errors of the outline, the color and the eyes, nose and mouth, defects in the mesh and weights, and the scalp visible through hair gaps and around the ears |
| `tools/sculpt/compare.py` | Compares the VRM with the character references from many directions. Measures the errors of the body, head and expressions, dents, and poke-through from the clothes. Can also measure only the parts being worked on |
| `tools/sculpt/eye_check.py` | Compares the eyes of the VRM with the head reference and the face design sheet. Measures how the irises and sclera look from diagonal views, the depth and the lifting of the eyelashes, and makes a side-by-side image |
| `tools/sculpt/accessory_check.py` | Compares the accessories of the VRM with the samples in each direction. Measures the errors of the shape, outline, color and pattern, and makes an image with the sample, the model and the color difference side by side |
| `tools/sculpt/pierce.py` | For each pair of materials of the VRM, prints the number and places of surface intersections, in the build pose and the T-pose. Write the pairs in `body.apart` of the settings |
| `tools/motion/build.ts` | Exports the motions (shared ones from `tools/motion/clips.ts`, custom ones from `characters/<name>/clips.ts`) as VRMA, with the bone lengths of the body chosen for each motion, and prints the measured values. Reports motions where the wrist does not reach the written position. If you pass motion ids, exports only those |
| `tools/motion/extremes.ts` | Exports as VRMA extreme poses that the shared motions do not have, such as raised arms, crossed arms and squatting. Capture them with `MOTIONS` to see flaws in the weights |
| `tools/motion/inspect.ts` | Inspects a VRMA motion with numbers: the loop joint, speed, foot sliding, joint bending, and sinking into the body |
| `tools/motion/review.ts` | Checks the motions that a model uses and decides whether they pass. Looks at the table in the profile, the record of the shared or custom decision, gaps and sinking where the hands touch, the range of the character's behavior, the pose at the peak of custom motions, and the difference from the motions of other characters |

## Automated tests

The project's `ningyo check` runs the type check and the 2 kinds of automated tests below.

| Tool | When to use it |
|---|---|
| `tools/typecheck.ts` | Checks the types of the character tests and custom motions. Makes a configuration with the location of the tools added in `.tmp/tsconfig.json`, and passes it to `tsc` |

- `characters/<name>/<name>.test.ts`: does the VRM stay free of flaws when it moves? It runs only where the VRM exists.
- `characters/records.test.ts`: do the production records match the kept VRM and motions? The comparison is in `tools/records.ts`. It looks at the models listed in `characters/characters.json`, and does not fail unfinished models. Motions are exported again from the current code, and compared for being the same except for rounding errors (the tolerances are in `tools/motion/same.ts`).
- The checks of the tools that these tests call have their own time limit (`tools/timeout.ts`), so `testTimeout` in the project's `vitest.config.ts` does not change it.

## Comparing before and after a change

After you rebuild a model, check it in this order. Set `name` to the name of the folder in `characters/`.

```sh
# 1. Copy the version from before the fix to the trial folder (the viewer lists it as <name>-before)
name=<name>
mkdir -p .tmp/models && cp characters/$name/dist/$name.vrm .tmp/models/$name-before.vrm

# 2. Rebuild, and compare with the references and design sheets
ningyo model:build $name && ningyo model:check $name

# 3. Check that what the consuming app relies on has not changed
ningyo run tools/model/diff-vrm.ts .tmp/models/$name-before.vrm characters/$name/dist/$name.vrm

# 4. Capture all motions, and arrange them one above the other
ningyo run tools/shoot-motions.ts .tmp/shots $name-before $name
ningyo run tools/contact_sheet.py .tmp/shots/happy.png .tmp/shots/$name-before .tmp/shots/$name --frames 'happy-clasp/*'

# 5. Enlarge the places you want to check
for m in $name-before $name; do
  SCALE=2 ningyo run tools/shoot.ts .tmp/hand/$m "model=$m;motion=greeting-wave;sim=1.1;orbit=0,0,1.35,0.9" "sim=1.9;orbit=0,0,1.35,0.9"
done
ningyo run tools/contact_sheet.py .tmp/hand.png .tmp/hand/$name-before .tmp/hand/$name --crop 0.22,0.42,0.3

# 6. Pass the automated tests
ningyo check
```

To find the surface that causes a black dot or line, add `pick=<x>,<y>` (ratios from the top left to the bottom right of the image) to the capture in 5. It shows the material of the surface and the positions of its vertices before they are moved.

## How locations are passed

The tools and the shared references are outside the project, in a read-only place that changes with each version. The locations are passed in the 2 environment variables below. **The `ningyo` command decides them from the location of its own file and the current folder, so the user does not set them.** The names and rules are the same in Python, TypeScript and the viewer.

| Environment variable | What it points to | How it is decided |
|---|---|---|
| `NINGYO_ROOT` | The folder that contains the tools and shared references (`tools/`, `viewer/`, `reference/`) | Always the one of the command you ran. Any other value is ignored |
| `NINGYO_PROJECT` | The project (`characters/`, `motions/`, `docs/business/`, `.tmp/`) | The value if there is one, otherwise the current folder |

- The project side (`build/build.py`, `vitest.config.ts`) reads `NINGYO_ROOT` to find the tools. So do not run these files directly with `uv run` or similar. Run them through the `ningyo` command. A running tool knows its own location from the location of its file.
- Inside the tools, read the locations from `tools/places.ts` and `tools/sculpt/places.py`. Do not decide the project from the location of your own file.
- Paths passed as arguments are relative to the current folder.
- Do not write into the tools folder. Caches (numba, vite, the [parts of a model](pipeline.md#reusing-the-parts-that-did-not-change), the [reused checks](pipeline.md#reused-checks)) go in `.tmp/cache/` of the project. You can delete that folder at any time. Python tools set `sys.dont_write_bytecode` at the top. For scripts that import the tools, the `ningyo` command also passes `PYTHONDONTWRITEBYTECODE`.
- Character tests and custom motions (`clips.ts`) import the tools like `@ningyo/model/check-vrm.ts`. `@ningyo/` points to `tools/` in the tools folder. The type check configuration cannot read environment variables, so `tools/typecheck.ts` makes a configuration with the location of the tools on the spot.
- The tools folder needs no `node_modules`. The libraries that the tools import are found in the `node_modules` of the project. In node, `tools/resolve.ts`, which the `ningyo` command passes in `NODE_OPTIONS`, resolves them. In the viewer, `viewer/vite.config.ts` does.
- In a character started from the template, `build/skeleton.py` reads the shared references from `ROOT` of `places.py`. Only in bodies made before the template existed does `build/skeleton.py` point to the hand reference as `reference/` of its own repository. This is because the content of that file is included in the record of the `reference` step, so changing it would mean making the references again. The reading side (`common` in `tools/sculpt/places.py`) replaces it with the same file in the tools folder.

## Project initialization

```sh
cd <empty folder>
ningyo init
npm ci
```

The user prepares only the following. In Claude Code, `ningyo:project-setup` guides you from checking them to the initialization.

| Item | Condition | Used for |
|---|---|---|
| Node.js (npm comes with it) | 22.18 or a later 22.x version, or 24 or later | Commands, motions, automated tests, viewer |
| uv | Any version. uv downloads a suitable version of Python | The tools that model and measure the result |
| git | Any version | Downloading the plugin, and the production records |
| Google Chrome | The stable version | Only capturing (`tools/shoot*.ts`). Modeling and checks work without it |

- The lowest Node.js version is decided by being able to run TypeScript directly. The version just before it, 22.17.1, does not work. The 23 series is not supported by vitest, which runs the automated tests.
- The libraries that the tools import are installed in the project with npm. `package-lock.json` pins the versions. The command only looks at whether they are installed as `package.json` says, so you may install them with something else.
- You may run it any number of times. It does not change files that already exist. It shows which files it skipped, which ones differ from the template, and what to add to `package.json`, `.gitignore` and the document index.
- The location of the tools is not written in any file.
- Large files are not excluded, so they go into Git. If you keep them somewhere else, the project decides that together with the location.

## Tools version

- The version is in `tools/version.txt` (x.y.z). The plugin version (`.claude-plugin/plugin.json`) must have the same value. If they differ, the checks of the tool developer fail. When `final` passes, the version is saved in `progress.json`.
- If you change a tool (`tools/`) or a shared reference (`reference/`) in a way that can change the VRM or the result of the checks, raise the version in the same PR, and check every character again with `ningyo model:recheck <name>` (see [When the tools version changes](pipeline.md#when-the-tools-version-changes)).

## Rules for changing the templates

- The character template is in `tools/sculpt/template/`, and the project template is in `tools/sculpt/project/`. They are meant to be edited after copying, so they are not in the lists above.
- Keep the dependencies (`package.json`, `package-lock.json`) and the type settings (`tsconfig.json`) of `project/` at the same values as the matching parts that the tool developer uses for the checks. If you change only one side, the developer's checks fail.
- Put the values of the design sheets (scale, centers, chin row, landmarks) only in `art.json`, and read them from the other files. `template_test.py` checks this.
- If you change the dependencies, copy only `package.json` to an empty folder, run `npm install --package-lock-only` there, and make `package-lock.json` again.
- Do not refer to the names, images or references of existing characters. The checks of the tool developer confirm this.
- `tools/sculpt/template.test.ts` checks the path from initializing an empty folder to exporting a VRM, and that the tools called by the step check (`model:pass`) run to the end. It runs in the checks of the tool developer and in CI.

## Rules for adding a tool

- Look at this list before you write one. If there is a similar tool, extend it by adding an argument.
- Keep only what will be used for the next model or the next work. Put a throwaway script that only looks up one coordinate in `.tmp/`, and do not keep it.
- Do not hard-code model names, coordinates or paths of your own machine. Take them as arguments. The values of each body are in `characters/<name>/`.
- Decide locations from the 2 variables in [How locations are passed](#how-locations-are-passed), and do not write into the tools folder.
- Put tools that handle models in `tools/model/`, tools that only model in code in `tools/sculpt/`, tools that handle motions in `tools/motion/`, and tools that belong to none of these in `tools/`. Put scripts used only to rebuild one body in `characters/<name>/build/`, and do not list them here.
- The production tools (`tools/sculpt/`, `tools/motion/`, `tools/model/`, `tools/shoot*.ts`) and the viewer do not import tools for delivering to the consuming app. Put code used by both on the production side, and import it from the delivery tools.
- In the comment at the top, write what the tool is for and `Usage: `. Write the Python dependencies at the top of the script. Write the usage in the form `ningyo run tools/…`.
- Do not add more required programs. If you must, add how to check for it and how to install it to `tools/needs.ts`.
- Add one row to the tables of this list. If you forget, the next person makes the same thing again.
- If something can decide pass or fail, make it an automated test instead of leaving it as a tool.
