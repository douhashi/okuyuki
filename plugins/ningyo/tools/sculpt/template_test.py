"""Checks that the neutral template (template/) has no design sheet values outside art.json, and that the tool that copies it (start.py) does not damage existing files. Runs on standard Python only.

template.test.ts checks that a VRM can be exported from the template, where uv and the shared references are available.
"""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from places import ROOT

TEMPLATE = ROOT / "tools/sculpt/template"
# Names whose values are read from art.json. If a number is written directly, it does not follow a change of design sheets
NAMES = {"PX", "CHIN", "MIDDLE", "CHIN_ROW", "EYE_MIDDLE", "TILT", "NOSE", "LIP", "K", "GROUND", "IRIS_BODY"}
KINDS = ("Change only values", "Rebuild", "Do not touch")


def facts(art):
    """The scale, center, row and landmark values of the design sheets. Leaves out values that could match by chance, such as 0 or a scale factor."""
    if isinstance(art, dict):
        return {x for v in art.values() for x in facts(v)}
    if isinstance(art, list):
        return {x for v in art for x in facts(v)}
    digits = re.sub(r"e.*|\D", "", repr(art)).strip("0") if type(art) in (int, float) else ""
    return {float(abs(art))} if len(digits) >= 4 else set()


def leaks(code, known):
    """art.json values written directly in the code, and numbers assigned to names that hold design sheet values."""
    out = []
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float) and float(node.value) in known:
            out.append(f"line {node.lineno}: {node.value}")
        if isinstance(node, ast.Assign):
            for target in node.targets:
                pairs = zip(target.elts, node.value.elts) if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) else [(target, node.value)]
                for name, value in pairs:
                    plain = not any(isinstance(n, (ast.Name, ast.Call)) for n in ast.walk(value))
                    if isinstance(name, ast.Name) and name.id in NAMES and plain:
                        out.append(f"line {node.lineno}: {name.id}")
    return out


class Template(unittest.TestCase):
    def setUp(self):
        self.known = facts(json.loads((TEMPLATE / "build/art.json").read_text(encoding="utf-8")))
        self.codes = {p.name: p.read_text(encoding="utf-8") for p in sorted((TEMPLATE / "build").glob("*.py"))}

    def test_design_sheet_values_are_not_written_directly(self):
        self.assertTrue(self.codes)
        self.assertEqual({k: leaks(c, self.known) for k, c in self.codes.items()}, {k: [] for k in self.codes})

    def test_finds_values_written_directly(self):
        chin = json.loads((TEMPLATE / "build/art.json").read_text(encoding="utf-8"))["face"]["chin"]
        self.assertEqual(leaks(f"y = {chin}", self.known), [f"line 1: {chin}"])
        self.assertEqual(leaks("PX, MIDDLE = 0.5, F['middle']", self.known), ["line 1: PX"])
        self.assertEqual(leaks("GROUND = 12 * 3", self.known), ["line 1: GROUND"])
        self.assertEqual(leaks("K, GROUND = ART['k'], ART['ground']\ny = CHIN + 0.0115", self.known), [])

    def test_each_file_says_at_the_start_what_to_change(self):
        for name, code in self.codes.items():
            self.assertTrue(any(k in (ast.get_docstring(ast.parse(code)) or "") for k in KINDS), name)

    def test_sets_only_the_version(self):
        self.assertEqual(list(json.loads((TEMPLATE / "vrm-meta.json").read_text(encoding="utf-8"))), ["version"])


class Start(unittest.TestCase):
    """Cases where it stops before starting. It writes nothing and does not change what was already there."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()

    def stops(self, *args, word):
        before = {p: p.read_bytes() for p in self.at.rglob("*") if p.is_file()}
        env = os.environ | {"NINGYO_PROJECT": str(self.at)}
        got = subprocess.run([sys.executable, str(ROOT / "tools/sculpt/start.py"), *args], cwd="/", env=env, capture_output=True, encoding="utf-8")
        self.assertEqual(got.returncode, 1, got.stderr)
        self.assertNotIn("Traceback", got.stderr)
        self.assertIn(word, got.stderr)
        self.assertEqual({p: p.read_bytes() for p in self.at.rglob("*") if p.is_file()}, before)

    def test_names_that_cannot_be_used(self):
        for name in ("", "Mina", "mina_v2", "../mina", "a/b", "-mina", "a" * 33, "mina\n"):
            self.stops(name, "Mina", word="cannot use this name")

    def test_missing_display_name(self):
        self.stops("mina", word="Usage")
        self.stops("mina", "  ", word="display name")

    def test_already_exists(self):
        for made in ("build/art.json", "reference/body.npz", "vrm-meta.json", "mina.test.ts"):
            path = self.at / "characters/mina" / made
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("keep this", encoding="utf-8")
            self.stops("mina", "Mina", word="already exists")
            path.unlink()
            if path.parent.name != "mina":
                path.parent.rmdir()


if __name__ == "__main__":
    unittest.main()
