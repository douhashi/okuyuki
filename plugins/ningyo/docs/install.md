# Installing, CI and updating

The single source of truth for installing the plugin for certain repositories only, running the commands yourself, using the tools in a terminal and in CI, and updating. The shortest way to install it is in the [README](../README.md#installation).

## Using it only in certain repositories

Run the following in the folder of the repository where you make characters (called the project below).

```sh
# Write the source of the plugin to .claude/settings.json
claude plugin marketplace add elfuse-jp/okuyuki --scope project
# Install it on this machine
claude plugin install ningyo@okuyuki --scope user
# For now, turn off loading it in every repository
claude plugin disable ningyo@okuyuki --scope user
# Write that this repository uses it
claude plugin enable ningyo@okuyuki --scope project
# Commit it, so that it reaches other worktrees and machines
git add .claude/settings.json
```

Restart Claude Code and run `/ningyo:project-setup`. It checks the requirements, guides you to install what is missing, and continues to the initialization of the project.

- Install it on the machine with `--scope user`. If you install it with `--scope project`, it is recorded only for the folder where you installed it. In another clone, or after you delete the worktree where you installed it, it is shown as enabled but is not loaded.
- Run `disable` before `enable`. While it is enabled for the machine, `enable` refuses with "already enabled" and writes nothing to `.claude/settings.json`.
- It is then loaded only in repositories that enable it in `.claude/settings.json`.
- When you clone the repository on another machine, run only `marketplace add`, `install` and `disable` above.

If `/ningyo:project-setup` does not appear, or `ningyo` is not found in Claude's Bash:

1. Check that you restarted Claude Code. The command becomes available at startup. If `claude --version` is older than 2.1.91, update Claude Code.
2. Check that `.claude/settings.json` has `"ningyo@okuyuki": true`. If not, bring in the commit with the setting, or run `disable` and `enable` above in this order.
3. Run `claude plugin install ningyo@okuyuki --scope user` and restart. Even if `claude plugin list` shows it as enabled, it may not be installed on this machine.

The documents are outside the project (where the plugin is installed), so with the default permissions you are asked for permission every time they are read. To let the agents work without this, add the following to `permissions.allow` in the Claude Code settings first.

```json
{ "permissions": { "allow": ["Read(~/.claude/plugins/cache/okuyuki/ningyo/**)"] } }
```

## Export a neutral VRM from an empty folder

Leave it to `/ningyo:project-setup`, or run the following in Claude's Bash. It is the same in your own terminal once the command is available there (see [Using it on your machine and in CI](#using-it-on-your-machine-and-in-ci)).

```sh
git init                            # if not done yet
ningyo init                         # adds the settings and folders
npm ci                              # installs the libraries that the tools import in this folder
# Replace the null values in characters/vrm-meta.json with the author and the terms of use
ningyo model:start mina Mina        # starts from the neutral template
ningyo model:build mina             # makes characters/mina/dist/mina.vrm
ningyo motions:build                # exports the shared motions to motions/. Without them, many of the next checks are skipped
ningyo check                        # checks that the model has no flaws when it moves
```

- `ningyo help` shows the list of commands, and `ningyo doctor` shows what is missing.
- The first `model:start` downloads the Python dependencies. Dependencies such as `triangle` (which makes the triangles of the surfaces) are not included in the plugin. uv installs the versions written at the top of each script. If the machine has no suitable version of Python, uv downloads that too.
- `licenseUrl` can only be `https://vrm.dev/licenses/1.0/`.
- From here, decide the character with `/ningyo:character-design mina`, get the design sheets drawn with `/ningyo:character-art-brief mina`, and leave the rest to `/ningyo:model-produce mina`. The procedure is in [`pipeline.md`](pipeline.md).

## Using it on your machine and in CI

Check out a version by its tag, and add `bin/` to `PATH`. Even without the skills, the same version of the tools runs with the same commands.

```sh
git clone --depth 1 --branch v0.10.10 https://github.com/elfuse-jp/okuyuki.git ~/ningyo-0.10.10
export PATH="$HOME/ningyo-0.10.10/plugins/ningyo/bin:$PATH"
```

In GitHub Actions, add the steps that check out the tools and install the libraries.

```yaml
env:
  NINGYO_REF: v0.10.10   # to move to a new version, change only this

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/checkout@v4
        with:
          repository: elfuse-jp/okuyuki
          ref: ${{ env.NINGYO_REF }}
          path: .tmp/ningyo
          persist-credentials: false
      - uses: actions/setup-node@v4
        with:
          node-version: 24
      - run: echo "$GITHUB_WORKSPACE/.tmp/ningyo/plugins/ningyo/bin" >> "$GITHUB_PATH"
      - run: npm ci
      - run: ningyo check
```

- To run the modeling in CI too, add uv as described in [the uv guide](https://docs.astral.sh/uv/guides/integration/github/). It is not needed for `ningyo check` alone.
- `ningyo check` checks the VRM and motions saved in the project. If they are not in Git, the VRM checks are skipped.
- No task runner such as mise is needed. In a repository that uses one, just write `ningyo check` as the content of a task.

## Updating

```sh
claude plugin marketplace update okuyuki
claude plugin update ningyo@okuyuki --scope user
```

1. Restart Claude Code. Until you restart, the versions of the skills and the tools may differ.
2. Run `ningyo init` again. It does not change files that already exist. It shows the files that differ from the template and the items that are missing, so look at the differences and copy them. If the versions of the dependencies changed, run `npm ci` again too.
3. For each character, run `ningyo model:recheck <name>` to check that the shape of the VRM does not change. If it changes, every step from `skin` to `final` must pass again (see [When the tools version changes](pipeline.md#when-the-tools-version-changes)).
