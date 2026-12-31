"""Checks the tool that turns an empty folder into a project (init.py). Runs on standard Python only.

init.test.ts checks that the tool commands run with the settings it makes.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from design_test import picture
from places import ROOT
from step import COMMON

FILES = ROOT / "tools/sculpt/project"


def tree(at):
    """The name, content and modification time of each file inside."""
    return {str(p.relative_to(at)): (p.read_bytes(), p.stat().st_mtime_ns) for p in at.rglob("*") if p.is_file()}


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve() / "Café 1"
        self.at.mkdir()

    def python(self, *args, code=0, root=ROOT, **env):
        """-S hides installed packages such as numpy. PATH is empty, to make sure that no other command is needed."""
        kept = {k: v for k, v in os.environ.items() if not k.startswith("NINGYO_")} | {"PATH": ""}
        got = subprocess.run([sys.executable, "-S", "-B", *map(str, args)], cwd=self.at, env=kept | env, capture_output=True, encoding="utf-8")
        self.assertEqual(got.returncode, code, got.stdout + got.stderr)
        self.assertNotIn("Traceback", got.stderr)
        return got.stdout + got.stderr

    def init(self, root=ROOT, **more):
        return self.python(root / "tools/sculpt/init.py", **more)


class Init(Case):
    def test_running_twice_changes_nothing(self):
        self.assertIn("placed:\n", self.init())
        before = tree(self.at)
        self.assertIn("characters/records.test.ts", before)
        shown = self.init()
        self.assertEqual(tree(self.at), before)
        self.assertNotIn("placed:\n", shown)
        for name in before:
            self.assertIn(f"  {name}\n", shown)

    def test_keeps_existing_files_and_places_only_the_missing_ones(self):
        (self.at / "package.json").write_text("{}\n")
        (self.at / "docs/business").mkdir(parents=True)
        (self.at / "docs/business/mina.md").write_text("profile")
        shown = self.init()
        self.assertEqual((self.at / "package.json").read_text(), "{}\n")
        self.assertEqual((self.at / "docs/business/mina.md").read_text(), "profile")
        self.assertRegex(shown, "different from the template, skipped:\n  package.json\n")
        self.assertIn(str(FILES), shown)
        self.assertTrue((self.at / "tsconfig.json").exists())
        # A lock file that does not match the project's own package.json is not placed
        self.assertFalse((self.at / "package-lock.json").exists())
        self.assertIn("npm install", shown)

    def test_shows_what_the_existing_settings_lack(self):
        (self.at / "package.json").write_text('{"dependencies": {"three": "0.1.0", "left": "1.0.0", "vite": "8.4.2"}}\n')
        (self.at / ".gitignore").write_text(".tmp/\nnode_modules/\n")
        (self.at / "docs/development").mkdir(parents=True)
        (self.at / "docs/development/INDEX.md").write_text("# Index\n")
        shown = self.init()
        want = json.loads((FILES / "package.json").read_text())
        line = lambda head: re.search(f"^  {re.escape(head)}(.*)$", shown, re.M)[1].split(", ")
        self.assertEqual(line("package.json lacks these dependencies: "), [f"{k}@{v}" for k, v in want["dependencies"].items() if k != "three"])
        self.assertEqual(line("package.json has these dependencies in a version that differs from the template (the template's versions): "), [f"three@{want['dependencies']['three']}"])
        self.assertEqual(line("package.json lacks these devDependencies: "), [f"{k}@{v}" for k, v in want["devDependencies"].items() if k != "vite"])
        self.assertEqual(line("package.json lacks this item: "), ['"type": "module"'])
        self.assertIn("__pycache__/", line(".gitignore lacks these lines: "))
        self.assertNotIn(".tmp/", line(".gitignore lacks these lines: "))
        self.assertIn("docs/development/INDEX.md (the document index) lacks this entry: pipeline.md", shown)

    def test_shows_nothing_to_add_when_nothing_is_missing(self):
        shown = self.init()
        self.assertNotIn("add these:", shown)
        self.assertIn("npm ci", shown)
        self.assertNotIn("add these:", self.init())

    def test_says_when_package_json_cannot_be_read(self):
        (self.at / "package.json").write_text("{\n")
        self.assertIn("cannot read package.json", self.init())

    def test_stops_in_the_tools_folder(self):
        self.assertIn("this is the tools folder", self.init(code=1, NINGYO_PROJECT=str(ROOT)))

    def test_does_not_write_the_location_of_the_tools(self):
        self.init()
        for name, (data, _) in tree(self.at).items():
            self.assertNotIn(str(ROOT), data.decode(), name)


class Ready(Case):
    """Runs up to the check of the materials with a copy of the tools that has fake references, so it also works without the shared references and numpy."""

    def setUp(self):
        super().setUp()
        self.tools = self.at.parent / "Zoë tools"
        shutil.copytree(ROOT / "tools", self.tools / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        for path in COMMON:
            (self.tools / path).parent.mkdir(parents=True, exist_ok=True)
            (self.tools / path).touch()

    def start(self):
        """Initialize the project and add a character. This is model:start without the part that makes the references."""
        self.init(root=self.tools)
        self.python("-c", "import start; start.copy(start.PROJECT / 'characters/mina', 'Mina')", PYTHONPATH=str(self.tools / "tools/sculpt"))

    def ready(self):
        """What model:ready prints for the reference step, which stops and shows what is missing, and its ✗ lines."""
        shown = self.python(self.tools / "tools/sculpt/step.py", "ready", "mina", "reference", code=1)
        return shown, [line for line in shown.splitlines() if line.startswith("✗")]

    def test_only_the_design_sheets_and_the_profile_are_missing_right_after_adding(self):
        self.start()
        shown, lost = self.ready()
        design = [f"✗ missing design sheet: characters/mina/design/{k}.png (make it during character design)" for k in ("turnaround", "face", "expressions", "gestures")]
        self.assertEqual(lost, [*design, "✗ missing character profile: docs/business/mina.md"])
        self.assertTrue((self.at / "characters/mina/design").is_dir())
        self.assertNotIn("pointer file", shown)

    def test_stops_and_shows_the_requirements_when_a_design_sheet_does_not_meet_them(self):
        self.start()
        (self.at / "docs/business/mina.md").write_text("profile")
        design = self.at / "characters/mina/design"
        for name, data in {
            "turnaround.png": picture(4000, 1200),
            "face.png": picture(2000, 2000, (60, 120, 60)),
            "expressions.png": picture(2100, 1400),
            "gestures.png": picture(2100, 1400),
            "accessory-ring.png": picture(1000, 1000),
        }.items():
            (design / name).write_bytes(data)
        # The samples that accessories in the settings points to are checked too
        config = self.at / "characters/mina/build/art.json"
        config.write_text(json.dumps(json.loads(config.read_text()) | {"accessories": {k: {"image": f"../design/{k}.png"} for k in ("accessory-ring", "hat")}}))
        bad = self.ready()[1]
        head = "✗ the design sheet does not meet the requirements: characters/mina/design/"
        for got, want in zip(bad, (
            "✗ missing accessory sample: characters/mina/design/hat.png",
            f"{head}turnaround.png: the height is 1200 pixels. Make it at least 1900 pixels",
            f"{head}turnaround.png: the aspect ratio (width ÷ height) is 3.33 (4000×1200). Make it 1.7 to 2.3",
            f"{head}face.png: the background color in the top left corner is RGB 60, 120, 60. Make each value 215 to 250",
            f"{head}face.png: the background color in the top left corner is RGB 60, 120, 60. Keep the difference between the RGB values at 16 or less",
            f"{head}face.png: the background color in the top right corner",
            f"{head}face.png: the background color in the top right corner",
            f"{head}accessory-ring.png: the width is 1000 pixels",
            f"{head}accessory-ring.png: the aspect ratio",
        ), strict=True):
            self.assertTrue(got.startswith(want), got)

    def test_says_not_measured_when_the_measurements_are_still_the_templates(self):
        self.start()
        (self.at / "docs/business/mina.md").write_text("profile")
        for name, size in {"turnaround": (4000, 2000), "face": (2000, 2000), "expressions": (2100, 1400), "gestures": (2100, 1400)}.items():
            (self.at / f"characters/mina/design/{name}.png").write_bytes(picture(*size))
        found = lambda: [re.search(r"not measured yet: .*\((.*)\) in ", line)[1] for line in self.ready()[1]]
        self.assertEqual(found(), ["metres_per_pixel, ground, views", "face", "body.face.marks"])
        # If even one value has been measured, the group counts as measured
        config = self.at / "characters/mina/build/art.json"
        art = json.loads(config.read_text())
        art["ground"] += 1
        art["body"]["face"]["marks"]["nose"] += 0.001
        config.write_text(json.dumps(art))
        self.assertEqual(found(), ["face"])

    def test_reports_missing_references(self):
        for path in COMMON:
            (self.tools / path).unlink()
        shown = self.init(root=self.tools)
        self.assertIn(f"missing shared references: {', '.join(COMMON)} (included with the tools", shown)
        # Where there is a pointer file, it shows how to get the actual file
        (self.tools / f"{COMMON[0]}.dvc").touch()
        self.assertIn("get the actual file", self.init(root=self.tools))


if __name__ == "__main__":
    unittest.main()
