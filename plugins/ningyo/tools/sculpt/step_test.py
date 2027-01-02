"""Checks recording, showing and re-checking the tools version, and which checks of a step run again, with step.py copied to another place. Runs on standard Python only."""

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


class Model(unittest.TestCase):
    """A small model that has passed `reference` and `final`, in a temporary project."""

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
        for k in ("step.py", "checks.py", "places.py", "design.py"):
            self.fill(self.tools / "tools/sculpt" / k, (HERE / k).read_text())
        self.version(OLD)
        self.python("-c", "from step import Work; w = Work('mini'); w.passed('reference', {}, w.hashes('reference')); w.passed('final', {'triangle count': 1.0}, w.hashes('final'))")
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


class Step(Model):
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
        self.python("-c", f"from step import Work; w = Work('mini'); [w.passed(s, {{}}, w.hashes(s)) for s in {steps!r}]")

    def test_status_lists_the_steps_checked_with_an_older_vrm(self):
        self.pass_with("first-shape", "skin", "hand", "motion")
        self.pass_with("last-shape", "hand", "final")
        # The verdict decides that final has passed, so it is said there too
        for out in (self.step("judge", "mini", "approve", "no flaws"), self.step("status", "mini")):
            self.assertRegex(out.splitlines()[-1], f"{self.OLDER}: skin, motion\\. .*ningyo model:pass-all mini")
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

    def test_recheck_and_final_rebuild_everything(self):
        """A reused part must not get into the VRM that is checked last."""
        self.build('test -n "$NINGYO_FRESH" && printf current-shape > "$3"')
        self.step("recheck", "mini")
        said = self.project / "said"
        self.fill(self.bin / "node", f'#!/bin/sh\necho "$@" > "{said}"\nexit 1\n')
        (self.bin / "node").chmod(0o755)
        self.python("-c", "from step import Work, carry_out; assert carry_out(Work('mini'), 'final')")
        self.assertRegex(said.read_text(), "ningyo.mjs model:build mini --fresh\n$")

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


# Stand-ins for the commands outside the tools. They write down what was run, then do what the test put in <bin>/<name>.sh
UV = """#!/bin/sh
here=$(dirname "$0")
case "$1" in
--version) cat "$here/uv-version" ;;
sync) ;;
python) echo "$here/env/bin/python" ;;
run)
  name=$(basename "$2" .py)
  echo "$name" >> "$here/calls"
  echo "values of $name"
  for out in "$5" "$6"; do case "$out" in */cache/checks/*) echo "result of $name" > "$out" ;; esac; done
  if [ -e "$here/$name.sh" ]; then . "$here/$name.sh"; fi
  ;;
esac
"""
NODE = """#!/bin/sh
here=$(dirname "$0")
if [ "$1" = -p ]; then cat "$here/node-version"; exit; fi
name=$2
if [ "$name" = run ]; then name=motion; fi
echo "$name" >> "$here/calls"
echo "values of $name"
if [ -e "$here/$name.sh" ]; then . "$here/$name.sh"; fi
"""


class Reuse(Model):
    """The steps `accessories` and `motion` share the automated tests. Each has one more check of its own."""

    ALL = ["accessory_check", "motion", "test"]
    PROJECT = ["motion", "test"]  # the checks that can read anything in the project

    def setUp(self):
        super().setUp()
        for name, text in {"uv": UV, "node": NODE, "uv-version": "uv 1", "node-version": "24", "env/pyvenv.cfg": "version_info = 3.13", "env/lib/python/site-packages/numpy-2.2.6.dist-info": ""}.items():
            self.fill(self.bin / name, text)
        for name in ("uv", "node"):
            (self.bin / name).chmod(0o755)
        self.test, self.clip = self.mini / "mini.test.ts", self.project / "motions/wave.vrma"
        self.fill(self.test, "checkVrm()")
        self.fill(self.clip, "wave")
        self.fill(self.mini / "motions.json", json.dumps({"motions": {"Greeting": {"id": "wave"}}}))
        self.fill(self.project / "node_modules/three/index.js", "three")
        self.out, self.store = self.project / ".tmp/mini-check", self.project / ".tmp/cache/checks/mini"

    def act(self, name, script):
        """What a check does besides writing its results."""
        self.fill(self.bin / f"{name}.sh", script)

    def carry_out(self, *steps, code=0, **env):
        """Run the checks of steps, without the materials that `ready` looks at, and return the output."""
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            return self.python("-c", f"import sys; from step import Work, carry_out; sys.exit(any([carry_out(Work('mini'), s) for s in {steps!r}]))", code=code)
        finally:
            for k, v in old.items():
                os.environ.pop(k) if v is None else os.environ.update({k: v})

    def both(self, **env):
        """Run both steps and return the checks that ran."""
        log = self.bin / "calls"
        log.unlink(missing_ok=True)
        self.said = self.carry_out("accessories", "motion", **env)
        return sorted(log.read_text().split()) if log.exists() else []

    def results(self):
        return {p.name: p.read_bytes() for p in self.out.iterdir()}, self.book.read_text()

    def test_a_check_that_two_steps_share_runs_once(self):
        self.assertEqual(self.both(), self.ALL)
        self.assertRegex(self.said, r"(?s)measured test \([\d.]+ s\)\nvalues of test\n.*reused test \(.*\.tmp/mini-check/test\.txt\)")
        self.assertEqual(self.both(), [])
        self.assertNotRegex(self.said, "(?m)^measured")

    def test_a_change_of_any_input_runs_the_checks_that_depend_on_it(self):
        self.both()
        tools = self.tools / "tools"
        cases = {
            "VRM": (self.vrm, self.ALL),
            "settings": (self.mini / "build/art.json", self.ALL),
            "reference": (self.mini / "reference/head.npz", self.ALL),
            "design sheet": (self.mini / "design/turnaround.png", self.ALL),
            "tools version": (tools / "version.txt", self.ALL),
            "code of the tools": (tools / "sculpt/accessory_check.py", self.ALL),
            "shared reference": (self.tools / "reference/vroid/head.glb", self.ALL),
            "uv": (self.bin / "uv-version", self.ALL),
            "Node.js": (self.bin / "node-version", self.ALL),
            "motion": (self.clip, self.PROJECT),
            "automated test": (self.test, self.PROJECT),
            "a file of another character": (self.project / "characters/other/clips.ts", self.PROJECT),
            "a library of the project": (self.project / "node_modules/three/index.js", self.PROJECT),
            "a new library": (self.bin / "env/lib/python/site-packages/extra-1.dist-info", ["accessory_check"]),
        }
        for name, (path, again) in cases.items():
            with self.subTest(name):
                self.fill(path, json.dumps(ART | {"note": name}))
                self.assertEqual(self.both(), again)
                self.assertEqual(self.both(), [])
        with self.subTest("removed"):
            (self.mini / "design/turnaround.png").unlink()
            self.assertEqual(self.both(), self.ALL)
        with self.subTest("environment variable"):
            self.assertEqual(self.both(REPORT="1"), self.ALL)
            self.assertNotIn(b"REPORT", b"".join(p.read_bytes() for p in self.store.iterdir()))

    def test_another_terminal_or_conversation_changes_nothing(self):
        self.both()
        self.assertEqual(self.both(CLAUDE_CODE_SESSION_ID="2", TERM="dumb", COLUMNS="40"), [])

    def test_a_reused_result_gives_the_same_files_and_record_as_running_again(self):
        self.both()
        measured = self.results()
        shutil.rmtree(self.out)
        self.fill(self.out / "accessory.json", "left by another run")
        self.assertEqual(self.both(), [])
        self.assertEqual(self.results(), measured)
        shutil.rmtree(self.store)
        self.assertEqual(self.both(), self.ALL)
        self.assertEqual(self.results(), measured)

    def test_a_check_that_failed_or_was_stopped_is_never_reused(self):
        for name, script in {"failed": "exit 1", "stopped": "kill -9 $$"}.items():
            for check, step in (("accessory_check", "accessories"), ("test", "motion")):
                with self.subTest(name, check=check):
                    self.both()
                    shutil.rmtree(self.store)
                    self.act(check, script)
                    for _ in range(2):
                        self.assertIn(f"values of {check}", self.carry_out(step, code=1))
                        self.assertNotIn(step, json.loads(self.book.read_text()))
                    (self.bin / f"{check}.sh").unlink()
                    self.assertIn(check, self.both())

    def test_a_failure_does_not_bring_back_an_older_pass(self):
        self.both()
        self.fill(self.vrm, "broken-shape")
        self.act("test", "exit 1")
        for _ in range(2):
            self.assertIn("measured test", self.carry_out("motion", code=1))

    def test_nothing_is_kept_when_the_step_itself_is_killed(self):
        self.act("accessory_check", "kill -9 $PPID")
        self.carry_out("accessories", code=-9)
        self.assertEqual(list(self.store.glob("accessory.zip")), [])
        (self.bin / "accessory_check.sh").unlink()
        self.assertIn("accessory_check", self.both())

    def test_a_result_is_not_kept_when_an_input_changed_while_it_was_made(self):
        # The second one puts the content back, so only the times of the file show it
        for script in (f"echo more >> '{self.test}'", f"cp '{self.test}' '{self.bin}/was'; echo more >> '{self.test}'; cat '{self.bin}/was' > '{self.test}'"):
            with self.subTest(script):
                self.act("test", script)
                for _ in range(2):
                    self.assertIn("test", self.both())
                    self.assertIn("Not kept for the next time: one of its files changed while it ran", self.said)

    def test_a_step_fails_when_the_vrm_changes_while_it_is_checked(self):
        self.act("accessory_check", f"echo more >> '{self.vrm}'")
        self.assertIn("✗ the files that are checked changed", self.carry_out("accessories", code=1))
        self.assertNotIn("accessories", json.loads(self.book.read_text()))

    def test_a_damaged_result_is_not_used(self):
        self.both()
        measured = self.results()
        spoils = {"cut off": lambda b: b[: len(b) // 2], "empty": lambda b: b"", "changed": lambda b: b.replace(b"\x00result of", b"\x00", 1) if b"\x00result of" in b else b[:60] + bytes([b[60] ^ 255]) + b[61:]}
        for name, spoil in spoils.items():
            with self.subTest(name):
                for path in self.store.glob("*.zip"):
                    path.write_bytes(spoil(path.read_bytes()))
                self.assertEqual(self.both(), self.ALL)
                self.assertIn("is damaged, so it is not used", self.said)
                self.assertEqual(self.results(), measured)

    def test_every_damaged_byte_is_found_or_changes_nothing(self):
        self.both()
        measured, path = self.results(), self.store / "accessory.zip"
        whole = path.read_bytes()
        code = f"""
from pathlib import Path
from step import Checks, Work, planned
path, work = Path({str(path)!r}), Work("mini")
check, = [c for c in planned(work, "accessories") if c.name == "accessory"]
checks, whole = Checks("mini"), path.read_bytes()
key = checks.snapshot(check)[0]
right = checks.kept(check, key)
assert right
for i in range(len(whole)):
    path.write_bytes(whole[:i] + bytes([whole[i] ^ 255]) + whole[i + 1 :])
    assert checks.kept(check, key) in (None, right), i
"""
        self.python("-c", code)
        path.write_bytes(whole)
        self.assertEqual(self.both(), [])
        self.assertEqual(self.results(), measured)

    def test_values_outside_a_limit_are_kept_only_if_the_comparison_was_finished(self):
        """The comparison with the design sheets: the step decides from the values whether they pass, so exit code 1 is a result too. A crash also exits with 1."""
        code = """
from checks import Check, Checks
check = Check("art", lambda at: ["sh", "-c", SCRIPT, "sh", at / "art.json"], ("art.json",), reads=(), values="art.json")
for _ in range(2):
    print(Checks("mini").all([check]))
"""
        for script, passed, runs in (('echo "{}" > "$1"; exit 1', True, 1), ("exit 1", False, 2), ('echo "{" > "$1"; exit 1', False, 2), ('echo "{}" > "$1"; kill -9 $$', False, 2), ('echo "{}" > "$1"; exit 2', False, 2)):
            with self.subTest(script):
                shutil.rmtree(self.store, ignore_errors=True)
                out = self.python("-c", code.replace("SCRIPT", repr(script)))
                self.assertEqual(out.count(f"{{'art': {passed}}}"), 2, out)
                self.assertEqual(out.count("measured art"), runs, out)

    def test_tests_that_refer_to_the_production_record_always_run(self):
        for text in ('read("progress.json")', 'import { parseBook } from "@ningyo/records.ts"'):
            with self.subTest(text):
                self.fill(self.mini / "lib/read.ts", text)
                self.both()
                self.assertEqual(self.both(), ["test", "test"])
                self.assertIn("characters/mini/lib/read.ts refers to the production record", self.said)

    def test_a_project_that_cannot_be_compared_always_runs(self):
        other = self.project.parent / "elsewhere"
        self.fill(other / "a.ts", "")
        for path, to in ((self.project / "characters/shared", other), (self.project / "gone", "nowhere"), (self.project / "node_modules/linked", other)):
            with self.subTest(path.name):
                path.symlink_to(to)
                self.both()
                self.assertEqual(self.both(), ["motion", "test", "test"])
                self.assertIn("Not kept for the next time", self.said)
                path.unlink()
        # Package managers link the folders of node_modules to each other
        (self.project / "node_modules/linked").symlink_to("three")
        self.both()
        self.assertEqual(self.both(), [])

    def test_a_version_that_cannot_be_known_always_runs(self):
        (self.bin / "env/pyvenv.cfg").unlink()
        self.both()
        self.assertEqual(self.both(), ["accessory_check"])

    def test_what_was_recorded_for_other_steps_in_the_meantime_stays(self):
        entry = {"source_hash": "a", "vrm_hash": "b"}
        later = json.dumps(json.loads(self.record) | {"skin": entry})
        self.act("accessory_check", f"cat > '{self.book}' <<'END'\n{later}\nEND")
        self.carry_out("accessories")
        done = json.loads(self.book.read_text())
        self.assertEqual(done["skin"], entry)
        self.assertEqual(list(done), ["reference", "skin", "accessories", "final"])


if __name__ == "__main__":
    unittest.main()
