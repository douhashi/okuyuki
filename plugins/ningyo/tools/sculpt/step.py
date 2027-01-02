# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "scipy==1.16.3", "opencv-python-headless==4.12.0.88", "numba==0.62.1"]
# ///
"""Splits model production into steps. Before a step it checks the materials, the references and the earlier steps; after the work it checks the result, decides whether the step passes and records it.

Usage: ningyo run tools/sculpt/step.py <ready|pass|pass-all|status|judge|recheck> <character folder name> [step; for judge: approve, revise or waive] [note for judge]
ready: check that the materials and references are in place, the design sheets meet the requirements (design.py), the references were made from the current design sheets, and the earlier steps have passed. Exits with 1 if anything is missing.
pass: run ready, then run only the checks of that step. If they pass, write the values and the VRM hash to characters/<name>/progress.json. If they fail, delete the record of the step and exit with 1.
If a value could not be measured (infinity or NaN), the step fails too, but its record stays, with null as that value, and needs a re-check. So progress.json shows what could not be measured.
A check whose inputs are all the same as the last time is not run again. Its last result is used, and it is shown as reused, not measured (checks.py). The visual review is never reused for another VRM.
pass-all: pass every step in order with one VRM: the references, one rebuild of the VRM, then skin to final. Stops at the first step that fails.
judge: record the verdict of the visual review from many directions, with a note, for the VRM that passed the final checks. waive is for when the person who ordered the model decided to ship it with a flaw left in.
status: list each step as passed, needs re-check or not done, so you can see which step comes next. If final has passed, also list the steps whose record was made with an older VRM. If final was checked with a different tools version, show both versions.
recheck: when the tools version has changed, rebuild the VRM. If it is the same as the kept one, only update the recorded version. If the hash differs but the differences are within rounding error (the tolerances in same.py), it counts as the same and the VRM is not replaced.
If it differs, replace the VRM (the old one goes to .tmp/models/<name>-before.vrm) and exit with 1.
A record becomes needs re-check when the references are rebuilt. The project's characters/records.test.ts checks that the last final record and the visual review belong to the VRM that ships.
"""

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True  # do not write into the tools folder
sys.path.insert(0, str(Path(__file__).parent))
from checks import Check, Checks, Unknown
from design import problems
from places import ENV, NINGYO, PROJECT, REINSTALL, ROOT, VERSION, pull

COMMON = ["reference/gnm/gnm.npz", "reference/vroid/head.glb", "reference/vroid/hand.glb"]
DESIGN = ["turnaround.png", "face.png", "expressions.png", "gestures.png"]
# The settings that decide the shape of the references. Changing any other setting does not make the references need a re-check
SHAPES = lambda art: [art["image"], art["metres_per_pixel"], art["ground"], art["views"], art["body"]["fit"], art["body"]["face"]["marks"]]
# Groups of values that are measured from the design sheets. If every value in a group is still the template's, the group has not been measured yet
MEASURED = {
    "the scale, ground row and figure columns of the turnaround (metres_per_pixel, ground, views)": lambda art: [art["metres_per_pixel"], art["ground"], art["views"]],
    "the scale and frame of the face sheet (face)": lambda art: {k: v for k, v in art["face"].items() if k != "image"},
    "the face landmarks (body.face.marks)": lambda art: art["body"]["face"]["marks"],
}
# The checks of each step. The key is the id passed to the commands. reference: the areas to compare with the references (the areas of compare.py), design: the values to look at in the design sheet comparison (names that contain all the words),
# own: a tool that measures just that part (<own>_check.py), motion: check the motions in use (tools/motion/review.ts), swing: compare the record of the swinging parts with the VRM (tools/model/swing.ts), bend: measure how much the cloth stretches when the elbow bends, accessory: compare the accessories with their samples,
# low: compare with the design sheet only below the chin (the 95% outline limit is for the whole body, so it is checked in the hair step, when the whole body is there), test: also run the automated tests, see: images to open and look at
STEPS = {
    "reference": {"see": ["fit.png", "fit-around.png", "fit-hand.png", "fit-expressions.png"]},
    "skin": {"reference": ["skin"], "see": ["reference.png"]},
    "hand": {"own": ["hand"], "see": ["hand.png"]},
    "clothes": {"reference": ["body"], "design": [["turnaround", "overlap"], ["turnaround", "mean mm"]], "low": True, "apart": True, "see": ["reference.png", "art.png"]},
    "head": {"reference": ["head"], "design": [["face / mouth"]], "see": ["reference-head.png", "art.png"]},
    "eyes": {"own": ["eye"], "design": [["face /"]], "see": ["eye.png", "art.png"]},
    "expressions": {"reference": ["expressions"], "design": [["flipped by"]], "see": ["reference-expressions.png"]},
    "hair": {"reference": ["head"], "design": [["turnaround", "overlap"], ["turnaround", "outline"], ["profile"], ["folded"], ["hair /"]], "apart": True, "see": ["art.png"]},
    "texture": {"reference": ["body", "head"], "design": [["ΔE"], ["face /"], ["UV"], ["seen through hair"], ["hidden by bangs"]], "see": ["art.png"]},
    "weights": {"design": [["weight sum"], ["non-finite"]], "bend": True, "swing": True, "test": True, "apart": True},
    "accessories": {"accessory": True, "test": True, "apart": True, "see": ["accessory.png"]},
    "motion": {"motion": True, "test": True, "see": []},
    "final": {"reference": ["body", "head", "expressions"], "own": ["hand", "eye"], "motion": True, "design": [[]], "bend": True, "swing": True, "accessory": True, "test": True, "apart": True, "see": ["art.png", "reference.png", "hand.png", "reference-head.png", "eye.png", "accessory.png", "reference-expressions.png", "fit.png", "fit-around.png", "fit-expressions.png"]},
}
VERDICTS = ("approve", "revise", "waive")
# Another model of the same character points to the document that defines the character (format: docs/character-design.md#character-profile-format)
OWNER = re.compile(r"^Character\b.* defined in \[`([a-z0-9-]+)\.md`\]\(\1\.md\)\.", re.M)
# Whether the 4 figures of the turnaround are the same height and stand on the same floor (mm). Any difference goes straight into the cross section at each height
SHEET = {"height difference between the 4 views (max mm)": 12, "offset from the ground row (max mm)": 12}


def digest(*chunks):
    h = hashlib.sha256()
    for c in chunks:
        h.update(c if isinstance(c, bytes) else json.dumps(c, ensure_ascii=False, sort_keys=True).encode())
    return h.hexdigest()[:16]


def md5(path):
    """The md5 of a file, or None if it does not exist."""
    return hashlib.md5(path.read_bytes()).hexdigest() if path.exists() else None


class Work:
    """The folder and the records of one model."""

    def __init__(self, name):
        self.name, self.at = name, PROJECT / "characters" / name
        if not self.at.is_dir():
            sys.exit(f"✗ characters/{name}/ does not exist. Finish the character design first (docs/character-design.md of the tools)")
        self.config, self.vrm = self.at / "build/art.json", self.at / f"dist/{name}.vrm"
        self.book, self.out = self.at / "progress.json", PROJECT / ".tmp" / f"{name}-check"
        self.art = json.loads(self.config.read_text()) if self.config.exists() else None
        # Only a character with hand settings (hand in art.json) has a hand reference. Models made before the hand step existed do not have one
        self.references = [self.at / f"reference/{k}.npz" for k in ("body", "head", *(["hand"] if self.art is None or "hand" in self.art else []))]
        self.done = self.read()

    def read(self):
        """The records. Versions before 0.10.5 wrote Infinity and NaN, which are not JSON. They mean the same as null."""
        return json.loads(self.book.read_text(), parse_constant=lambda _: None) if self.book.exists() else {}

    def source(self):
        """One hash of everything the character's references are made from."""
        return digest(SHAPES(self.art), (self.config.parent / self.art["image"]).read_bytes(), (self.at / "build/skeleton.py").read_bytes(), (ROOT / COMMON[1]).read_bytes(), *([self.art["hand"], (ROOT / COMMON[2]).read_bytes()] if "hand" in self.art else []))

    def motion(self):
        """One hash of the motions in use. It changes when the motion set or a motion it points to changes."""
        book = self.at / "motions.json"
        if not book.exists():
            return ""
        used = json.loads(book.read_text())
        ids = sorted({m["id"] for m in [*([used["idle"]] if "idle" in used else []), *used["motions"].values()]})
        files = [PROJECT / f"motions/{i}.vrma" for i in ids]
        return digest(used, *[f.read_bytes() if f.exists() else b"" for f in files])

    def reference(self):
        """The hash of the current references."""
        return digest(*[p.read_bytes() for p in self.references])

    def state(self, step):
        """(passed, needs re-check, not done, needs visual review or needs revision; reason). Without the measurements or the references there is no way to check, so it is "not done"."""
        if step not in self.done or self.art is None or not all(p.exists() for p in self.references):
            return "not done", ""
        if step != "reference" and self.state("reference")[0] != "passed":
            return "needs re-check", "start again from the `reference` step"
        now = self.source() if step == "reference" else self.reference()
        if self.done[step]["source_hash"] != now:
            return "needs re-check", "the design sheets or the measurements changed" if step == "reference" else "the references changed"
        if step == "reference" and self.done[step]["reference_hash"] != self.reference():
            return "needs re-check", "the reference files differ from the ones that were checked"
        if lost := unmeasurable(self.done[step].get("design_values", {})):
            return "needs re-check", f"could not be measured: {', '.join(lost)}"
        if step == "final" and (not self.vrm.exists() or self.done[step]["vrm_hash"] != md5(self.vrm)):
            return "needs re-check", "the VRM differs from the one that was checked"
        if step in ("motion", "final") and self.done[step].get("motions_hash") != self.motion():
            return "needs re-check", "the motion set or a motion differs from what was checked"
        if step == "final":
            seen = self.done[step].get("visual_review")
            if seen is None:
                return "needs visual review", "look at the images from many directions and record the verdict with model:judge"
            if seen["verdict"] == "revise":
                return "needs revision", seen["note"]
        return "passed", ""

    def hashes(self, step):
        """The hashes of what a step checks. Take them before the checks, so that a record never claims more than what was checked."""
        if step == "reference":
            return {"source_hash": self.source()}
        return {"source_hash": self.reference(), "vrm_hash": md5(self.vrm)} | ({"motions_hash": self.motion()} if STEPS[step].get("motion") else {})

    def passed(self, step, values, hashes):
        """Record a step that passed its checks, or that has values that could not be measured (None). If it passed and the VRM is the same, the visual review stays valid."""
        entry = {"tools_version": VERSION} if step == "final" else {}
        entry |= hashes | ({"reference_hash": self.reference()} if step == "reference" else {})
        entry |= {"design_values": values} if values else {}

        def change(old):
            keep = "visual_review" in old and not unmeasurable(values or {}) and old["vrm_hash"] == entry["vrm_hash"]
            return entry | ({"visual_review": old["visual_review"]} if keep else {})

        self.write(step, change)

    def write(self, step, change):
        """Replace the record of one step: change gets the old one and returns the new one, or None to delete it. The checks take minutes, so the records are read again first, to keep what was written to the other steps in the meantime."""
        self.done = self.read()
        entry = change(self.done.pop(step, {}))
        if entry:
            self.done[step] = entry
        self.book.write_text(json.dumps({k: self.done[k] for k in STEPS if k in self.done}, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def unmeasurable(values):
    """The names of the values that could not be measured."""
    return [name for name, v in values.items() if v is None]


def sheet(config):
    """The height and the feet of the 4 figures of the turnaround."""
    # Parts that need numpy and the like are imported where they are used. Everything else runs on standard Python and can be tested without installing dependencies
    import numpy as np
    from drawing import Drawing
    from quality import verdict

    d = Drawing(config)
    tall, foot = [], []
    for v in d.views.values():
        n = round(d.tall * (0.40 if v["across"][0] else 0.18) / d.k)
        mid = round(v["middle"])
        rows = np.flatnonzero(d.mask[:, max(0, mid - n) : mid + n].any(1))
        tall.append((rows[-1] - rows[0]) * d.k * 1000)
        foot.append(abs(rows[-1] + 1 - d.ground) * d.k * 1000)
    return verdict(dict(zip(SHEET, (float(np.ptp(tall)), float(max(foot))))), SHEET)


def unmeasured(art):
    """Groups of measurements whose values are still the template's."""
    blank = json.loads((Path(__file__).parent / "template/build/art.json").read_text())
    return [name for name, pick in MEASURED.items() if pick(art) == pick(blank)]


def shown(path):
    """The path relative to the project. A path outside it is returned as is."""
    return path.relative_to(PROJECT) if path.is_relative_to(PROJECT) else path


def ready(work, step):
    bad = []
    print("materials")
    folder = (work.config.parent / work.art["image"]).resolve().parent if work.art else work.at / "design"
    files = [folder / f for f in DESIGN]
    lost = [p for p in files if not p.exists()]
    bad += [f"missing design sheet: {shown(p)} ({pull(p, 'make it during character design')})" for p in lost]
    # Accessory samples: look at both the files that are there and the ones the settings point to
    named = [(work.config.parent / v["image"]).resolve() for v in (work.art or {}).get("accessories", {}).values()]
    bad += [f"missing accessory sample: {shown(p)} ({pull(p, 'make it during character design')})" for p in dict.fromkeys(named) if not p.exists()]
    accessories = sorted({*named, *(work.at / "design").glob("accessory-*.png")})
    unfit = [f"the design sheet does not meet the requirements: {shown(p)}: {why}" for p in [*files, *accessories] if p.exists() for why in problems(p)]
    bad += unfit
    book = PROJECT / f"docs/business/{work.name}.md"
    if not book.exists():
        bad.append(f"missing character profile: {book.relative_to(PROJECT)}")
    elif owner := OWNER.search(text := book.read_text()):
        whole = book.with_name(f"{owner[1]}.md")
        if "\n## Appearance\n" in text:  # A model that differs only in appearance. The Appearance section of the main document is not about this model
            print(f"  appearance: {book.relative_to(PROJECT)} (the Appearance section of {whole.name} is not used)")
        book = whole
    print(f"  profile: {book.relative_to(PROJECT)}\n  design sheets: {shown(folder)}/")
    if work.art is None:
        if step == "reference":
            print("  art.json does not exist yet. Take the measurements, then check again")
        else:
            bad.append("build/art.json does not exist. Start from the `reference` step")
    elif not lost and not unfit and (left := unmeasured(work.art)):
        bad += [f"not measured yet: {name} in {shown(work.config)} still have the placeholder values of the template. Measure the design sheets and replace them (docs/pipeline.md#2-1-measuring of the tools)" for name in left]
    elif not lost and not unfit and sheet(work.config):
        bad.append("the 4 figures of the turnaround do not match. Fix the measured values or the design sheet")
    print("references")
    bad += [f"missing shared reference: {p} ({pull(ROOT / p, REINSTALL)})" for p in COMMON if not (ROOT / p).exists()]
    if step != "reference" and not bad:
        gone = [p for p in work.references if not p.exists()]
        bad += [f"missing character reference: {p.relative_to(PROJECT)} ({pull(p, 'make it in the `reference` step')})" for p in gone]
        order = list(STEPS)
        for before in order[: order.index(step)] if not gone else ():
            now, why = work.state(before)
            if now != "passed":
                bad.append(f"the earlier step `{before}`: {now}{f' ({why})' if why else ''}. Run `ningyo model:pass {work.name} {before}` until it passes")
    for b in bad:
        print(f"✗ {b}")
    print(f"step `{step}`: " + ("cannot start yet" if bad else "the materials and references are ready"))
    return bool(bad)


def run(*command, **more):
    return subprocess.Popen([str(c) for c in command], cwd=PROJECT, env=ENV | more)


def pointed(folder, tree, key=None):
    """The files that the settings point to: every `image`, also if it is not there yet, and any other text that is the path of a file."""
    if isinstance(tree, str) and (key == "image" or os.path.isfile(folder / tree)):
        yield folder / tree
    elif isinstance(tree, (dict, list)):
        for k, v in tree.items() if isinstance(tree, dict) else enumerate(tree):
            yield from pointed(folder, v, k)


def planned(work, step):
    """The checks of a step."""
    rule, here = STEPS[step], Path(__file__).parent
    if step == "reference":
        drawn = ["fit-body.txt", "fit.png", "fit-around.png", "fit-expressions.png", *(["fit-hand.png"] if "hand" in work.art else [])]
        return [Check("reference", lambda _: [*NINGYO, "model:reference", work.name], placed={n: work.out / n for n in drawn} | {p.name: p for p in work.references}, scripts=tuple(here / f"{k}.py" for k in ("fit", "face_fit", "hand_fit", "reference_view")))]
    reads = (work.vrm, work.config, *work.references, *pointed(work.config.parent, work.art))

    def measure(name, script, outputs, *args, **more):
        """A tool that compares the VRM. args may contain functions that get the folder for the results."""
        return Check(name, lambda at: ["uv", "run", here / script, *(a(at) if callable(a) else a for a in args)], outputs, scripts=(here / script,), reads=reads, **more)

    into = lambda name: lambda at: at / name
    body, head = work.references[:2]
    checks = []
    if "design" in rule:
        low = rule.get("low")
        checks.append(measure("art-body" if low else "art", "quality.py", ("art.json", "art.png"), work.vrm, work.config, into("art.json"), into("art.png"), *(["body"] if low else []), values="art.json"))
    if step == "final":  # Draw the reference images again, so that the references themselves can be reviewed too
        checks.append(measure("fit", "reference_view.py", ("fit.png", "fit-around.png", "fit-expressions.png"), work.config, body, head, into("fit.png")))
    for area in rule.get("reference", ()):  # one check for each area, because the steps combine them in different ways
        parts = work.art["body"]["parts"]
        only = [p for p in parts if parts[p]["kind"] == "skin"] if area == "skin" else [area]
        drawn = "reference.png" if area in ("skin", "body") else f"reference-{area}.png"
        checks.append(measure(f"compare-{area}", "compare.py", (f"compare-{area}.json", drawn), work.vrm, body, head, work.config, into(f"compare-{area}.json"), into("reference.png"), *only))
    for part, reference in (("hand", "hand"), ("eye", "head")):
        if part in rule.get("own", ()):
            checks.append(measure(part, f"{part}_check.py", (f"{part}.json", f"{part}.png"), work.vrm, work.at / f"reference/{reference}.npz", work.config, into(f"{part}.json"), into(f"{part}.png")))
    if rule.get("motion"):
        checks.append(Check("motion", lambda _: [*NINGYO, "run", "tools/motion/review.ts", work.name]))
    if rule.get("bend"):
        checks.append(measure("bend", "bend_check.py", ("bend.json",), work.vrm, work.config, into("bend.json")))
    if rule.get("swing"):
        checks.append(Check("swing", lambda _: [*NINGYO, "run", "tools/model/swing.ts", work.name], reads=(work.vrm, work.at / "swing-review.json")))
    if rule.get("accessory"):
        checks.append(measure("accessory", "accessory_check.py", ("accessory.json", "accessory.png"), work.vrm, work.config, into("accessory.json"), into("accessory.png")))
    if rule.get("apart"):
        if work.art["body"].get("apart"):
            checks.append(measure("apart", "pierce.py", (), work.vrm, work.config))
        else:
            print("  body.apart is not set, so poke-through between cloth parts is not measured (check it in the images)")
    if rule.get("test"):
        checks.append(Check("test", lambda _: [*NINGYO, "test", f"characters/{work.name}/"], tests=True))
    return checks


def joined(work, areas):
    """Put the results of the areas of compare.py together in one file."""
    files = [work.out / f"compare-{a}.json" for a in areas]
    made = [json.loads(p.read_text()) for p in files if p.exists()]
    whole = work.out / "reference.json"
    whole.unlink(missing_ok=True)
    if made:
        whole.write_text(json.dumps({k: v for part in made for k, v in part.items()}, ensure_ascii=False, indent=2) + "\n")
    for p in files:
        p.unlink(missing_ok=True)


def verify(work, step):
    """Run the checks of the step and return (failed or not, values to record). A value that could not be measured is None."""
    rule = STEPS[step]
    if step != "reference":
        if "own" in rule and "hand" in rule["own"] and "hand" not in work.art:
            print("✗ art.json has no hand settings (hand). Make the hand reference in the `reference` step")
            return True, {}
        if not work.vrm.exists():
            print(f"✗ there is no VRM. Build it with `ningyo model:build {work.name}`")
            return True, {}
        if rule.get("test") and not (test := work.at / f"{work.name}.test.ts").exists():
            print(f"✗ missing automated test: {test.relative_to(PROJECT)}")
            return True, {}
    # These do not wait for each other, so they run side by side
    passed = Checks(work.name).all(planned(work, step))
    bad = not all(passed.values())
    if "reference" in rule:
        joined(work, rule["reference"])
    if "design" not in rule:
        return bad, {}
    # Whether the design sheet comparison passes is decided here every time, using only the values this step looks at
    if not (passed.get("art") or passed.get("art-body")):
        print("✗ the comparison with the design sheets did not finish")
        return True, {}
    values = json.loads((work.out / "art.json").read_text())
    seen = {k: v for k, v in values.items() if any(all(w in k for w in words) for words in rule["design"])}
    for words in rule["design"]:
        if not any(all(w in k for w in words) for k in seen):
            print(f"✗ the comparison with the design sheets has no value for: {', '.join(words)}")
            bad = True
    from quality import judge, limits

    print("design sheets")
    return judge(seen, limits("design", work.art)) or bad, {k: round(v, 3) if math.isfinite(v) else None for k, v in seen.items()}


class Build:
    """One rebuild of every part of the VRM, and whether everything it was made from is still the same."""

    def __init__(self, work):
        self.work = work
        before = self.now()
        self.failed = run(*NINGYO, "model:build", work.name, "--fresh").wait() != 0
        self.inputs = before if before == self.now() else None
        self.vrm = md5(work.vrm)

    def now(self):
        """The state of what the modeling code can read, or None if it cannot be known."""
        try:
            return Checks(self.work.name).snapshot(Check("build", lambda _: [], placed={"vrm": self.work.vrm}, scripts=(self.work.at / "build/build.py",)))
        except Unknown:
            return None

    def current(self):
        return self.inputs is not None and self.inputs == self.now() and self.vrm == md5(self.work.vrm)


def carry_out(work, step, built=None):
    """Run the checks of a step and record the result. built: the rebuild of the same run, which `final` does not have to do again. Returns whether it failed."""
    if work.art is None:
        print("✗ there are no measurements (build/art.json) yet")
        return True
    if step == "final" and not (built and built.current()) and Build(work).failed:
        bad, values = True, {}
    else:
        hashes = work.hashes(step)
        bad, values = verify(work, step)
        if work.hashes(step) != hashes:
            print("✗ the files that are checked changed while the checks ran")
            bad, values = True, {}
    if bad and not unmeasurable(values):
        work.write(step, lambda _: None)
    else:
        work.passed(step, values, hashes)
    print(f"\n{'✗ ' if bad else ''}step `{step}`: {'the checks failed. Fix the problems and run it again' if bad else 'the checks passed'}")
    return bad


def show(work, images):
    if images:
        print("open these images and look for flaws the numbers do not show: " + ", ".join(str((work.out / s).relative_to(PROJECT)) for s in images))


def pass_all(name):
    """Pass every step in order with one VRM. Returns whether it stopped or something is left to do again."""
    images, built = {}, None
    for step in STEPS:
        work = Work(name)
        print(f"\n## {step}")
        bad = ready(work, step) or carry_out(work, step, built)
        images |= dict.fromkeys(STEPS[step].get("see", []))
        if not bad and step == "reference":
            built = Build(work)
            bad = built.failed
        if bad:
            show(work, images)
            print(f"✗ stopped at `{step}`. The later steps were not checked")
            return True
    show(work, images)
    if old := older(work):
        print(f"✗ the VRM changed during the run, so these steps were checked with an older one: {', '.join(old)}. Run it again")
        return True
    print("every step passed with the same VRM")
    now, why = work.state("final")
    if now != "passed":
        print(f"`final`: {now} ({why})")
    return False


def unchecked(work):
    """If the current VRM has not passed the final checks, say so and return true."""
    now, why = work.state("final")
    if now not in ("not done", "needs re-check"):
        return False
    print(f"✗ step `final`: {now}{f' ({why})' if why else ''}. First run `ningyo model:pass {work.name} final` until it passes")
    return True


def record(work, verdict_, note):
    """Attach the verdict of the visual review to the VRM that passed the final checks."""
    if verdict_ not in VERDICTS or not note.strip():
        sys.exit(f"pass a verdict ({', '.join(VERDICTS)}) and a note")
    if unchecked(work):
        return True
    work.write("final", lambda old: old | {"visual_review": {"verdict": verdict_, "note": note.strip()}})
    print(f"recorded `{verdict_}`")
    behind(work)
    return False


def older(work):
    """The steps whose record was made with a VRM other than the one of final. The reference step is checked before there is a VRM."""
    return [s for s in STEPS if s != "reference" and s in work.done and work.done[s].get("vrm_hash") != work.done["final"]["vrm_hash"]]


def behind(work):
    """Once final has passed, say which steps were last checked with an older VRM.

    Until then the VRM changes with every step, so older records are normal and nothing is said."""
    if work.state("final")[0] == "passed" and (old := older(work)):
        print(f"`final` has passed, but these steps were last checked with an older VRM: {', '.join(old)}. Before you ship, run `ningyo model:pass-all {work.name}`")


def status(work):
    """The state of each step, the steps checked with an older VRM, and whether final was checked with a different tools version."""
    for s in STEPS:
        now, why = work.state(s)
        print(f"{now}\t{s}{f'  {why}' if why else ''}")
    behind(work)
    if "final" in work.done and (old := work.done["final"].get("tools_version", "none")) != VERSION:
        print(f"`final` was checked with tools version {old}, but the current version is {VERSION}. Run `ningyo model:recheck {work.name}` to see whether the shape changes")


def differences(kept, made):
    """The differences between the kept VRM and the rebuilt one (empty if none), and the largest difference of each kind."""
    if not all(p.read_bytes().startswith(b"glTF") for p in (kept, made)):
        return ["the VRM file format differs"], {}
    from same import compare

    got = compare(kept, made)
    return got.bad, got.most


def recheck(work):
    """Rebuild the VRM with the current tools and compare it with the final record."""
    if unchecked(work):
        return True
    hashes = work.hashes("final")
    old, new = hashes["vrm_hash"], work.out / "recheck.vrm"
    new.parent.mkdir(parents=True, exist_ok=True)
    new.unlink(missing_ok=True)
    if run("uv", "run", work.at / "build/build.py", new, NINGYO_FRESH=uuid.uuid4().hex).wait() or not new.exists():
        print("✗ the VRM could not be rebuilt. The current VRM and the records are unchanged")
        return True
    now = md5(new)
    bad, most = differences(work.vrm, new) if now != old else ([], {})
    if not bad:
        work.passed("final", work.done["final"].get("design_values"), hashes)
        if now == old:
            print(f"the rebuilt VRM is the same as the record ({old}). Recorded tools version {VERSION}")
        else:
            print(f"the rebuilt VRM is the same as the kept one except for rounding error. The kept VRM ({old}) was not replaced. Recorded tools version {VERSION}")
            print("  largest differences: " + ", ".join(f"{kind} {gap:.2g}" for kind, gap in most.items()))
        return False
    before = PROJECT / f".tmp/models/{work.name}-before.vrm"
    before.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(work.vrm, before)
    new.replace(work.vrm)
    print(f"✗ the shape changed. The md5 of the VRM is {old} in the record and {now} after the rebuild")
    print("\n".join(f"  {b}" for b in [*bad[:10], *([f"and {len(bad) - 10} more"] if len(bad) > 10 else [])]))
    print(f"  Replaced {work.vrm.relative_to(PROJECT)}. The old one is at {before.relative_to(PROJECT)}. Run `ningyo model:pass {work.name} final` until it passes, compare the images, and record the verdict with `ningyo model:judge`")
    return True


def main(what, name, step=None, note=""):
    sys.stdout.reconfigure(line_buffering=True)  # keep the output in order with the tools it calls
    work = Work(name)
    if what == "pass-all":
        return pass_all(name)
    if what == "status":
        return status(work)
    if what == "recheck":
        return recheck(work)
    if what == "judge":
        return record(work, step, note)
    if what not in ("ready", "pass") or step not in STEPS:
        sys.exit(f"choose the step from these ids: {', '.join(STEPS)}")
    if ready(work, step):
        return True
    if what == "ready":
        return False
    bad = carry_out(work, step)
    show(work, STEPS[step].get("see", []))
    if step == "final":
        behind(work)
    return bad


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
