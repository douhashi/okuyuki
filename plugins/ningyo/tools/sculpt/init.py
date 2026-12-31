# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = []
# ///
"""Turns an empty folder into a project for making models. Puts in place the dependencies, the settings, the entry point of the automated tests, and the folders for characters and settings. Runs on standard Python only.

Usage: ningyo init (run it in the folder that will become the project)
The files it places are the ones in project/, as they are. It does not rewrite files that already exist. It shows the files it skipped, and what package.json and .gitignore lack.
It does not write the location of the tools in any file (docs/tools.md#how-locations-are-passed).
"""

import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from places import PROJECT, REINSTALL, ROOT, pull
from step import COMMON

FILES = Path(__file__).parent / "project"
# Files kept under another name, so that they do not get mixed into the automated tests of the tools
RENAMED = {"characters/records.ts": "characters/records.test.ts"}
# The file that pins the dependencies. If a package.json already exists and differs from the template, this file does not match it
LOCK, PACKAGE = "package-lock.json", "package.json"


def place():
    """Place the missing files and return (placed, same as the template, different from the template)."""
    made, same, other = [], [], []
    own = (PROJECT / PACKAGE).exists() and (PROJECT / PACKAGE).read_bytes() != (FILES / PACKAGE).read_bytes()
    for source in sorted(p for p in FILES.rglob("*") if p.is_file()):
        name = source.relative_to(FILES).as_posix()
        name = RENAMED.get(name, name)
        at = PROJECT / name
        if at.exists() or at.is_symlink():
            (same if at.is_file() and at.read_bytes() == source.read_bytes() else other).append(name)
            continue
        if name == LOCK and own:
            continue
        at.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, at)
        made.append(name)
    return made, same, other


def lacking():
    """What to add to the package.json, .gitignore and document index that already exist. Empty if there is nothing to add."""
    out = []
    read = lambda at: at.read_text(encoding="utf-8") if at.is_file() else ""
    rules = lambda text: [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    kept = rules(read(PROJECT / ".gitignore"))
    if lost := [line for line in rules(read(FILES / ".gitignore")) if line not in kept]:
        out.append(f".gitignore lacks these lines: {', '.join(lost)}")
    try:
        mine, want = (json.loads(read(at / PACKAGE)) for at in (PROJECT, FILES))
    except ValueError as e:
        out.append(f"cannot read {PACKAGE} ({e}). Fix it, then run this again")
    else:
        have = mine.get("dependencies", {}) | mine.get("devDependencies", {})
        for part in ("dependencies", "devDependencies"):
            if lost := [f"{k}@{v}" for k, v in want[part].items() if k not in have]:
                out.append(f"{PACKAGE} lacks these {part}: {', '.join(lost)}")
            if other := [f"{k}@{v}" for k, v in want[part].items() if have.get(k, v) != v]:
                out.append(f"{PACKAGE} has these {part} in a version that differs from the template (the template's versions): {', '.join(other)}")
        if mine.get("type") != want["type"]:
            out.append(f'{PACKAGE} lacks this item: "type": "{want["type"]}"')
    index = PROJECT / "docs/development/INDEX.md"
    if index.is_file() and "pipeline.md" not in read(index):
        out.append("docs/development/INDEX.md (the document index) lacks this entry: pipeline.md (what this repository decides for model production)")
    return out


def main():
    if PROJECT == ROOT:
        sys.exit("✗ this is the tools folder. Run this in the folder that will become the project")
    made, same, other = place()
    for title, names in (("placed", made), ("already there, skipped", same), ("already there and different from the template, skipped", other)):
        if names:
            print("\n  ".join([f"{title}:", *names]))
    if other:
        print(f"copy the missing items from the files with the same names in {FILES}")
    if lost := lacking():
        print("\n  ".join(["add these:", *lost]))
    if lost := [p for p in COMMON if not (ROOT / p).exists()]:
        print(f"missing shared references: {', '.join(lost)} ({pull(ROOT / lost[0], REINSTALL)}). Get them before model:start")
    print(f"""
Next steps:
1. Install the libraries the tools use: {"npm ci" if (PROJECT / LOCK).exists() else "install what package.json lists, in the way this repository does it (with npm: npm install)"}
2. In characters/vrm-meta.json, replace each null with the authors and the terms of use. To see the allowed values, run model:build while items are still missing (licenseUrl must be https://vrm.dev/licenses/1.0/; any other URL stops the build)
3. Decide each "TBD" in docs/development/pipeline.md
4. Add a character: ningyo model:start <name> <display name>
Run ningyo doctor to see whether the requirements are in place""")


if __name__ == "__main__":
    main()
