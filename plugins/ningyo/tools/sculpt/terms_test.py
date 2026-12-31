"""Checks that the VRM author names and terms of use (terms.py) are read from the project settings. Runs on standard Python only."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from places import ROOT

COMMON = "characters/vrm-meta.json"
MINE = "characters/mina/vrm-meta.json"
FULL = {
    "version": "0.3.1", "authors": ["Zoë", "José"], "licenseUrl": "https://vrm.dev/licenses/1.0/",
    "avatarPermission": "everyone", "allowExcessivelyViolentUsage": True, "allowExcessivelySexualUsage": False,
    "commercialUsage": "corporation", "allowPoliticalOrReligiousUsage": True, "allowAntisocialOrHateUsage": False,
    "creditNotation": "unnecessary", "allowRedistribution": True, "modification": "allowModification",
}


def run(project, code):
    # The settings are read as UTF-8 even where no character encoding is set (LC_ALL=C)
    env = os.environ | {"PYTHONPATH": str(ROOT / "tools/sculpt"), "NINGYO_PROJECT": str(project), "LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, "-B", "-c", f"import json, terms; print(json.dumps({code}))"], cwd="/", env=env, capture_output=True, encoding="utf-8")


def meta(project):
    return run(project, "terms.meta('Mina v2', 'mina')")


class Terms(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()
        (self.at / MINE).parent.mkdir(parents=True)

    def put(self, path, value):
        (self.at / path).write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def passes(self, expected):
        got = meta(self.at)
        self.assertEqual(got.returncode, 0, got.stderr)
        # The order is compared too. If the order changes, a rebuilt VRM no longer matches the original
        self.assertEqual(list(json.loads(got.stdout).items()), list(expected.items()))

    def stops(self, *words):
        got = meta(self.at)
        self.assertEqual((got.returncode, got.stdout), (1, ""), got.stderr)
        self.assertNotIn("Traceback", got.stderr)
        for word in words:
            self.assertIn(word, got.stderr)

    def test_common_setting_in_fixed_order(self):
        self.put(COMMON, dict(reversed(FULL.items())))
        self.passes({"name": "Mina v2"} | FULL)

    def test_character_overrides_item_by_item(self):
        mine = {"modification": "prohibited", "authors": ["Chloé"], "allowRedistribution": False}
        self.put(COMMON, FULL)
        self.put(MINE, mine)
        self.passes({"name": "Mina v2"} | FULL | mine)

    def test_every_item_is_required(self):
        for item in FULL:
            with self.subTest(item):
                self.put(COMMON, {k: v for k, v in FULL.items() if k != item})
                self.stops(item, str(self.at / COMMON), str(self.at / MINE))

    def test_all_missing_items_are_listed(self):
        self.stops(*FULL, str(self.at / COMMON), str(self.at / MINE))

    def test_bad_values(self):
        bad = {
            "authors": ([], [""], [" "], ["Zoë", 1], "Zoë", None), "version": ("", " ", 1, None), "licenseUrl": ("", " ", 1, None, "https://example.com/license", "https://vrm.dev/licenses/1.0"),
            "avatarPermission": ("Everyone", "", None, ["everyone"]), "commercialUsage": ("allow", True), "creditNotation": ("none",), "modification": ("allow",),
        } | {item: (0, 1, "false", None) for item, value in FULL.items() if isinstance(value, bool)}
        self.assertEqual(set(bad), set(FULL))
        for item, values in bad.items():
            for value in values:
                with self.subTest(item, value=value):
                    self.put(COMMON, FULL | {item: value})
                    self.stops(item)

    def test_unknown_items(self):
        self.put(COMMON, FULL)
        for item in ("autors", "name"):
            with self.subTest(item):
                self.put(MINE, {item: "x"})
                self.stops(item, str(self.at / MINE))

    def test_broken_files(self):
        for path in (COMMON, MINE):
            for text in ("", "{", "[]", "null", '"x"'):
                with self.subTest(path, text=text):
                    self.put(COMMON, FULL)
                    self.put(path, text)
                    self.stops(str(self.at / path))

    def test_generator(self):
        def got():
            shown = run(self.at, "terms.generator()")
            self.assertEqual(shown.returncode, 0, shown.stderr)
            return json.loads(shown.stdout)

        self.assertEqual(got(), "ningyo")
        self.put(COMMON, FULL)
        self.assertEqual(got(), "ningyo")
        self.put(COMMON, FULL | {"generator": "Café Studio"})
        self.assertEqual(got(), "Café Studio")
        # It does not get mixed into the VRM terms of use
        self.passes({"name": "Mina v2"} | FULL)

    def test_bad_generator(self):
        for value in ("", " ", 1, None, ["Zoë"]):
            with self.subTest(value=value):
                self.put(COMMON, FULL | {"generator": value})
                self.stops("generator", str(self.at / COMMON))

    def test_generator_is_common_only(self):
        self.put(COMMON, FULL)
        self.put(MINE, {"generator": "Café Studio"})
        self.stops("generator", str(self.at / MINE))


if __name__ == "__main__":
    unittest.main()
