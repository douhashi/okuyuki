"""Where the tools and the project are. The rules are in docs/tools.md#how-locations-are-passed, and tools/places.ts does the same in TypeScript.

Importing this also points the numba cache to .tmp/ of the project. Otherwise the cache is written to __pycache__/ next to the tools.
"""

import os
import sys
from pathlib import Path

# The folder that contains the tools and the shared references (tools/, viewer/, reference/). Do not write into it
ROOT = Path(__file__).resolve().parents[2]
# The tools version. The rules for raising it are in docs/tools.md#tools-version
VERSION = (ROOT / "tools/version.txt").read_text().strip()
# The project (characters/, motions/, docs/business/, .tmp/)
PROJECT = Path(os.environ.get("NINGYO_PROJECT") or ".").resolve()
if not PROJECT.is_dir():
    sys.exit(f"✗ the folder that NINGYO_PROJECT points to does not exist: {PROJECT}")
# Environment variables for the tools that are called. They make the tools use the same places, whatever the current folder and the original settings are
ENV = os.environ | {"NINGYO_ROOT": str(ROOT), "NINGYO_PROJECT": str(PROJECT)}
# Calls the tool commands without relying on PATH
NINGYO = ["node", str(ROOT / "tools/ningyo.mjs")]
os.environ.setdefault("NUMBA_CACHE_DIR", str(PROJECT / ".tmp/cache/numba"))


def pull(path, otherwise):
    """How to get a missing file. Only in a repository with a pointer file (.dvc) next to it, tell the user to get the actual file."""
    return "get the actual file that the pointer file (.dvc) refers to. The project's docs/development/pipeline.md describes how" if Path(f"{path}.dvc").exists() else otherwise


# What to say when a shared reference is missing. The shared references are distributed with the tools, so the project does not make them
REINSTALL = "included with the tools, so reinstall the tools"


def common(path):
    """The location of a shared reference. A path that points into reference/ of the project is read as the same file on the tools side.

    skeleton.py points to the references as reference/ of its own repository. The hash of its content is in the record of the reference step,
    and rewriting it would mean making the references again. So the path is adjusted here, on the reading side.
    """
    path, mine = Path(path).resolve(), PROJECT / "reference"
    return ROOT / "reference" / path.relative_to(mine) if path.is_relative_to(mine) else path
