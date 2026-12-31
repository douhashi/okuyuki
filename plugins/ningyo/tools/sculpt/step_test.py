"""Checks recording, showing and re-checking the tools version, with step.py copied to another place. Runs on standard Python only."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The version when the record was made, and the current version
OLD, NEW = "0.1.0", "0.2.0"
ART = {"image": "../design/turnaround.png", "metres_per_pixel": 0.001, "ground": 0, "views": {}, "body": {"fit": {}, "face": {"marks": {}}}}


class Step(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        at = Path(folder.name).resolve()
        self.tools, self.project, self.bin = at / "tools-side", at / "project", at / "bin"
        self.mini = self.project / "characters/mini"
        self.book, self.vrm = self.mini / "progress.json", self.mini / "dist/mini.vrm"
        self.before = self.project / ".tmp/models/mini-before.vrm"
        self.fill(self.tools / "reference/vroid/head.glb", "head")
        for k in ("build/skeleton.py", "design/turnaround.png", "reference/body.npz", "reference/head.npz"):
            self.fill(self.mini / k, k)
        self.fill(self.mini / "build/art.json", json.dumps(ART))
        self.fill(self.vrm, "current-shape")
        for k in ("step.py", "places.py", "design.py"):
            self.fill(self.tools / "tools/sculpt" / k, (HERE / k).read_text())
        self.version(OLD)
        self.python("-c", "from step import Work; w = Work('mini'); w.passed('reference', {}); w.passed('final', {'triangle count': 1.0}); w.write()")
        self.step("judge", "mini", "approve", "no flaws")
        self.record = self.book.read_text()

    def fill(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def version(self, value):
        self.fill(self.tools / "tools/version.txt", f"{value}\n")

    def python(self, *args, code=0):
        """-S hides installed packages such as numpy. For uv, the fake one set by build() is used."""
        env = os.environ | {"NINGYO_PROJECT": str(self.project), "PYTHONPATH": str(self.tools / "tools/sculpt"), "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        got = subprocess.run([sys.executable, "-S", "-B", *args], cwd=self.project, env=env, capture_output=True, text=True)
        self.assertEqual(got.returncode, code, got.stdout + got.stderr)
        return got.stdout

    def step(self, *args, code=0):
        return self.python(str(self.tools / "tools/sculpt/step.py"), *args, code=code)

    def build(self, script):
        """Stands in for rebuilding the VRM. $3 is where the output goes (uv run build.py <output>)."""
        self.fill(self.bin / "uv", f"#!/bin/sh\n{script}\n")
        (self.bin / "uv").chmod(0o755)

    def without_version(self):
        done = json.loads(self.record)
        del done["final"]["tools_version"]
        self.fill(self.book, json.dumps(done, ensure_ascii=False, indent=2) + "\n")

    def kept(self):
        """The VRM that ships and the records are both unchanged."""
        self.assertEqual(self.book.read_text(), self.record)
        self.assertEqual(self.vrm.read_text(), "current-shape")
        self.assertFalse(self.before.exists())

    def test_only_the_final_step_keeps_the_version(self):
        done = json.loads(self.record)
        self.assertEqual({k: v.get("tools_version") for k, v in done.items()}, {"reference": None, "final": OLD})

    def test_status_is_silent_when_the_version_is_the_same(self):
        out = self.step("status", "mini")
        self.assertIn("passed\tfinal\n", out)
        self.assertNotIn("model:recheck", out)

    def test_status_shows_both_versions_and_stays_done(self):
        self.version(NEW)
        out = self.step("status", "mini")
        self.assertIn("passed\tfinal\n", out)
        self.assertRegex(out.splitlines()[-1], f"{OLD}.*{NEW}.*ningyo model:recheck mini")

    def test_status_shows_a_record_without_version(self):
        self.without_version()
        self.assertRegex(self.step("status", "mini").splitlines()[-1], f"none.*{OLD}")

    def test_status_shows_the_version_without_references(self):
        shutil.rmtree(self.mini / "reference")
        self.version(NEW)
        out = self.step("status", "mini")
        self.assertIn("not done\tfinal\n", out)
        self.assertRegex(out.splitlines()[-1], f"{OLD}.*{NEW}")

    OLDER = "checked with an older VRM"

    def pass_with(self, vrm, *steps):
        """Record that the steps passed with the VRM, without running their checks."""
        self.fill(self.vrm, vrm)
        self.python("-c", f"from step import Work; w = Work('mini'); [w.passed(s, {{}}) for s in {steps!r}]; w.write()")

    def test_status_lists_the_steps_checked_with_an_older_vrm(self):
        self.pass_with("first-shape", "skin", "hand", "motion")
        self.pass_with("last-shape", "hand", "final")
        # The verdict decides that final has passed, so it is said there too
        for out in (self.step("judge", "mini", "approve", "no flaws"), self.step("status", "mini")):
            self.assertRegex(out.splitlines()[-1], f"{self.OLDER}: skin, motion\\. .*ningyo model:pass mini <step>")
        self.assertIn("passed\tskin\n", out)

    def test_status_is_silent_when_every_step_was_checked_with_the_last_vrm(self):
        self.pass_with("last-shape", "skin", "hand", "motion", "final")
        self.assertNotIn(self.OLDER, self.step("judge", "mini", "approve", "no flaws"))
        self.assertNotIn(self.OLDER, self.step("status", "mini"))

    def test_status_is_silent_while_the_model_is_being_made(self):
        def silent(state):
            out = self.step("status", "mini")
            self.assertIn(f"{state}\tfinal", out)
            self.assertNotIn(self.OLDER, out)

        self.pass_with("first-shape", "skin")
        # Went back to an earlier step after final passed
        self.pass_with("second-shape", "hand")
        silent("needs re-check")
        # The visual review may still send it back
        self.pass_with("third-shape", "final")
        silent("needs visual review")
        self.assertNotIn(self.OLDER, self.step("judge", "mini", "revise", "the collar is lifted"))
        silent("needs revision")
        # final has never passed
        done = json.loads(self.book.read_text())
        del done["final"]
        self.fill(self.book, json.dumps(done))
        silent("not done")

    def test_same_vrm_changes_only_the_version(self):
        self.version(NEW)
        self.build('printf current-shape > "$3"')
        self.step("recheck", "mini")
        self.record = self.record.replace(OLD, NEW)
        self.kept()
        self.assertNotIn("model:recheck", self.step("status", "mini"))

    def test_same_vrm_adds_the_missing_version(self):
        self.without_version()
        self.build('printf current-shape > "$3"')
        self.step("recheck", "mini")
        self.kept()

    def test_different_vrm_asks_for_another_pass(self):
        self.version(NEW)
        self.build('printf another-shape > "$3"')
        self.assertIn("the shape changed", self.step("recheck", "mini", code=1))
        self.assertEqual(self.book.read_text(), self.record)
        self.assertEqual(self.vrm.read_text(), "another-shape")
        self.assertEqual(self.before.read_text(), "current-shape")
        self.assertRegex(self.step("status", "mini"), "(?m)^needs re-check\tfinal")

    def test_failed_build_changes_nothing(self):
        self.version(NEW)
        # Fails after writing part of the file, or ends without writing anything (the output of the last run is still there)
        for script in ('printf partial > "$3"; exit 3', "exit 0"):
            with self.subTest(script):
                self.fill(self.project / ".tmp/mini-check/recheck.vrm", "output of the last run")
                self.build(script)
                self.assertIn("could not be rebuilt", self.step("recheck", "mini", code=1))
                self.kept()

    def test_recheck_needs_a_record_of_the_current_vrm(self):
        self.build("echo build-was-run")
        for stale in (lambda: self.fill(self.vrm, "shape changed by hand"), lambda: shutil.rmtree(self.mini / "reference")):
            stale()
            out = self.step("recheck", "mini", code=1)
            self.assertIn("ningyo model:pass mini final", out)
            self.assertNotIn("build-was-run", out)
        self.assertEqual(self.book.read_text(), self.record)

    def refused(self, *args):
        got = subprocess.run([sys.executable, "-S", "-B", str(self.tools / "tools/sculpt/step.py"), *args], cwd=self.project, env=os.environ | {"NINGYO_PROJECT": str(self.project)}, capture_output=True, text=True)
        self.assertEqual(got.returncode, 1, got.stdout + got.stderr)
        self.assertEqual(self.book.read_text(), self.record)
        return got.stderr

    def test_an_unknown_step_stops_and_shows_the_choices(self):
        ids = ["reference", "skin", "hand", "clothes", "head", "eyes", "expressions", "hair", "texture", "weights", "accessories", "motion", "final"]
        self.assertEqual([line.split("\t")[1].split("  ")[0] for line in self.step("status", "mini").splitlines()], ids)
        for what in ("ready", "pass"):
            # Passing a name instead of an id also stops and shows the choices
            for step in ("final check", "nose", ""):
                with self.subTest(what=what, step=step):
                    out = self.refused(what, "mini", step)
                    self.assertEqual(out.strip().split(": ")[1].split(", "), ids)

    def test_a_verdict_is_one_of_the_ids(self):
        for verdict in ("approval", "ok", ""):
            with self.subTest(verdict):
                out = self.refused("judge", "mini", verdict, "no flaws")
                for choice in ("approve", "revise", "waive"):
                    self.assertIn(choice, out)
        self.refused("judge", "mini", "approve", " ")
        for verdict, state in (("revise", "needs revision"), ("waive", "passed"), ("approve", "passed")):
            with self.subTest(verdict):
                self.step("judge", "mini", verdict, "the collar is lifted")
                self.assertIn(f"{state}\tfinal", self.step("status", "mini"))


if __name__ == "__main__":
    unittest.main()
