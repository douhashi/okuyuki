# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Starts a new character from a copy of the neutral template (template/). Even without design sheets, a VRM can then be exported from the shared references alone.

Usage: ningyo run tools/sculpt/start.py <character folder name> <display name>
In characters/<name>/ it makes build/, vrm-meta.json and <name>.test.ts, reference/ with neutral references, and design/ for the design sheets. If any of these except design/ already exists, it stops without writing anything.
The references are only the shared body, head and hand, stretched or shrunk to the sizes in art.json and skeleton.py of the template. So they are not recorded in progress.json. When the design sheets are ready, `ningyo model:reference` makes them again.
If it fails partway, it deletes the unfinished files and exits with 1.
"""

import json
import re
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from places import PROJECT, REINSTALL, ROOT, pull
from step import COMMON

TEMPLATE = Path(__file__).parent / "template"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")


CHIN = 1.4655  # height of the chin tip of the shared body


def body(sk, tips, scale, chin, arm):
    """The body reference (the items of the body.npz made by fit.py that the modeling uses). Scales up the shared body and stretches or shrinks it between the bones."""
    import numpy as np
    from mannequin import REFERENCE, Mannequin

    z = np.load(REFERENCE)
    names, at = [str(n) for n in z["joint_names"]], z["joints"].astype(float) * scale
    # The head bone is placed near the chin, so fitting it as it is would squash the neck of the reference. Fit it so that the chin of the reference comes to the height of the character's chin
    tall = {**sk.at, "head": np.array([0, chin + at[names.index("head"), 1] - CHIN * scale, sk.at["head"][2]])}
    # The shoulder skin is not raised together with the bone. If it were, the shoulders would bulge into a round shape when the arms are lowered
    tall |= {s + "UpperArm": sk.at[s + "UpperArm"] - [0, arm[1], 0] for s in ("left", "right")}
    sk_tall = type(sk)()
    for n in sk.names:
        sk_tall.add(n, sk.parent[n], tall[n])
    base = PROJECT / ".tmp/start-base.npz"
    base.parent.mkdir(exist_ok=True)
    np.savez(base, vertices=z["vertices"] * scale, joints=at)
    v = Mannequin(sk_tall, tips, base).v
    base.unlink()
    ends = {n.replace("Distal", "Tip"): p for n, p in tips.items()}
    joints = np.stack([(sk.at | ends).get(n, p) for n, p in zip(names, at)])
    faces = np.load(REFERENCE.with_name("faces.npz"))["triangles"]
    return {"vertices": v.astype(np.float32), "triangles": faces.astype(np.int32), "joints": joints.astype(np.float32), "joint_names": np.array(names), "weights": z["weights"]}


def head(marks):
    """The head and expression reference (same format as the head.npz made by face_fit.py). Scales the shared head by the distance between the eyes and the chin, and places it."""
    from face_fit import landmarks, load, packed, sized

    parts = load(ROOT / COMMON[1])
    v, f, _ = parts["skin"]
    _, first = sized(v, landmarks(v, f), marks)
    return packed(parts, first, first)


def references(at, check):
    """Make the neutral references in reference/."""
    import hand_fit
    import numpy as np

    sys.path.insert(0, str(at / "build"))
    import skeleton

    (at / "reference").mkdir()
    marks = json.loads((at / "build/art.json").read_text())["body"]["face"]["marks"]
    np.savez_compressed(at / "reference/body.npz", **body(*skeleton.build(), skeleton.SCALE, marks["chin"], skeleton.ARM))
    np.savez_compressed(at / "reference/head.npz", **head(marks))
    check.mkdir(parents=True, exist_ok=True)
    if hand_fit.main(at / "build/art.json", at / "build/skeleton.py", ROOT / COMMON[2], at / "reference/hand.npz", check / "fit-hand.png"):
        sys.exit("✗ the hand reference is outside the limits. Fix hand in art.json of the template")


def copy(at, title):
    """Copy the template and put in the display name. Up to here it runs on standard Python only."""
    shutil.copytree(TEMPLATE / "build", at / "build", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(TEMPLATE / "vrm-meta.json", at / "vrm-meta.json")
    shutil.copyfile(TEMPLATE / "character.test.ts", at / f"{at.name}.test.ts")
    (at / "design").mkdir(exist_ok=True)
    code = (at / "build/build.py").read_text(encoding="utf-8")
    line = 'NAME = "Template"'
    assert code.count(line) == 1, "build.py of the template has no line for the display name"
    # Write the display name in a form that is not read as code, even if it has quotation marks or symbols
    (at / "build/build.py").write_text(code.replace(line, f"NAME = {json.dumps(title, ensure_ascii=False)}"), encoding="utf-8")


def main(name, title):
    if not NAME.fullmatch(name):
        sys.exit(f"✗ cannot use this name: {name!r}. Use lowercase letters, digits and hyphens, up to 32 characters (do not start with a hyphen)")
    if not title.strip():
        sys.exit("✗ the display name is empty")
    at = PROJECT / "characters" / name
    made = [at / "build", at / "reference", at / "vrm-meta.json", at / f"{name}.test.ts"]
    if old := [p for p in made if p.exists()]:
        sys.exit(f"✗ already exists: {', '.join(str(p.relative_to(PROJECT)) for p in old)}. To start over, delete it first or use another name")
    if lost := [p for p in COMMON if not (ROOT / p).exists()]:
        sys.exit(f"✗ missing shared references: {', '.join(lost)} ({pull(ROOT / lost[0], REINSTALL)})")
    new, drawn = not at.exists(), (at / "design").exists()
    try:
        copy(at, title.strip())
        references(at, PROJECT / f".tmp/{name}-check")
    except BaseException:
        for p in made:
            shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
        if not drawn:
            shutil.rmtree(at / "design", ignore_errors=True)
        if new:
            shutil.rmtree(at, ignore_errors=True)
        raise
    print(f"""
Made characters/{name}/.
1. Write the authors and the terms of use in characters/vrm-meta.json, then run `ningyo model:build {name}` to make sure that the neutral VRM can be exported
2. Prepare docs/business/{name}.md (the character profile) and characters/{name}/design/ (the design sheets). In Claude Code, /ningyo:character-design and /ningyo:character-art-brief help with them. Then measure the design sheets and replace the values in build/art.json and MEASURED in build/skeleton.py
3. Run `ningyo model:reference {name}` to make the references again to fit the design sheets, then go through the steps in order, starting with `ningyo model:pass {name} reference`
The top of each file in build/ says whether to rebuild it or to change only the values""")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: start.py <character folder name> <display name>")
    main(*sys.argv[1:])
