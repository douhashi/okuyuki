"""Checks how the locations are decided. Runs on standard Python only."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def places(cwd, code, **env):
    kept = {k: v for k, v in os.environ.items() if not k.startswith(("NINGYO_", "NUMBA_"))}
    command = [sys.executable, "-B", "-c", f"from places import *; from places import PROJECT, ROOT, ENV, VERSION; {code}"]
    return subprocess.run(command, cwd=cwd, env=kept | {"PYTHONPATH": str(HERE)} | env, capture_output=True, text=True)


class Places(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()

    def test_project_is_the_current_folder(self):
        self.assertEqual(places(self.at, "print(ROOT, PROJECT)").stdout.split(), [str(ROOT), str(self.at)])

    def test_project_is_given(self):
        got = places("/", "print(PROJECT, ENV['NINGYO_ROOT'], ENV['NINGYO_PROJECT'], os.environ['NUMBA_CACHE_DIR'])", NINGYO_PROJECT=str(self.at))
        self.assertEqual(got.stdout.split(), [str(self.at), str(ROOT), str(self.at), f"{self.at}/.tmp/cache/numba"])

    def test_missing_project_stops(self):
        got = places("/", "", NINGYO_PROJECT=str(self.at / "none"))
        self.assertEqual(got.returncode, 1)
        self.assertIn("NINGYO_PROJECT", got.stderr)

    def test_common_references_come_from_the_tools(self):
        got = places(self.at, "print(common(PROJECT / 'reference/vroid/hand.glb'), common(PROJECT / 'characters/a.glb'))")
        self.assertEqual(got.stdout.split(), [str(ROOT / "reference/vroid/hand.glb"), str(self.at / "characters/a.glb")])

    def test_version_comes_from_the_tools(self):
        got = places(self.at, "print(VERSION)").stdout.strip()
        self.assertEqual(got, (ROOT / "tools/version.txt").read_text().strip())
        self.assertRegex(got, r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
