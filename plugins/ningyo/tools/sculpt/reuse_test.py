"""Checks with small parts that reuse.py never uses an old result: what is rebuilt when something changes, and what happens when a build stops. Runs on standard Python only."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = """
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(os.environ["NINGYO_ROOT"]) / "tools/sculpt"))
import reuse
import clothes
import face
import hair


def head(size):
    return face.shape(size)


def dressed(size):
    return clothes.coat(size)


def locks(size, coat):
    return hair.strands(size, coat)


def main(out):
    made = reuse.make({"Face": (head, 3), "Body": (dressed, 3)})
    made |= reuse.make({"Hair": (locks, 3, made["Body"])})
    Path(out).write_text(json.dumps(made))


if __name__ == "__main__":
    main(os.environ["OUT"])
"""
FACE = "TOP = 7\n\n\ndef shape(size):\n    return [TOP] * size\n"
CLOTHES = "WIDE = 2\n\n\ndef coat(size):\n    return [WIDE * k for k in range(size)]\n"
HAIR = "LIFT = 1\n\n\ndef strands(size, coat):\n    return [LIFT + k for k in coat]\n"
ALL = {"Face": "rebuilt", "Body": "rebuilt", "Hair": "rebuilt"}
NONE = dict.fromkeys(ALL, "reused")


class Reuse(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        at = Path(folder.name).resolve()
        self.tools, self.project = at / "tools-side", at / "project"
        self.mini, self.store = self.project / "characters/mini", self.project / ".tmp/cache/build"
        self.out = self.project / "out.json"
        for k in ("reuse.py", "places.py"):
            self.fill(self.tools / "tools/sculpt" / k, (HERE / k).read_text())
        self.fill(self.tools / "tools/version.txt", "0.1.0\n")
        self.fill(self.tools / "reference/body.bin", "shared")
        for k, text in {"build/build.py": BUILD, "build/face.py": FACE, "build/clothes.py": CLOTHES, "build/hair.py": HAIR, "build/art.json": "{}", "design/face.png": "drawing", "reference/body.npz": "body"}.items():
            self.fill(self.mini / k, text)

    def fill(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def module(self, name, text):
        self.fill(self.mini / f"build/{name}.py", text)

    def run_build(self, code=0, **env):
        env = {k: v for k, v in os.environ.items() if k != "NINGYO_FRESH"} | {"NINGYO_ROOT": str(self.tools), "NINGYO_PROJECT": str(self.project), "OUT": str(self.out)} | env
        got = subprocess.run([sys.executable, "-B", str(self.mini / "build/build.py")], cwd=self.project, env=env, capture_output=True, text=True, timeout=120)
        self.said = got.stdout + got.stderr
        self.assertEqual(got.returncode, code, self.said)
        return dict(re.findall(r"^(\w+): (reused|rebuilt|failed)$", got.stdout, re.M))

    def same_as_fresh(self):
        """What was just written is the same as rebuilding everything."""
        made = self.out.read_text()
        self.assertEqual(self.run_build(NINGYO_FRESH="whole"), ALL)
        self.assertEqual(self.out.read_text(), made)
        self.assertNotIn("✗", self.said)

    # --- What is rebuilt ---

    def test_only_the_changed_part_is_rebuilt_and_the_result_is_the_same_as_rebuilding_everything(self):
        self.assertEqual(self.run_build(), ALL)
        self.assertEqual(self.run_build(), NONE)
        self.module("hair", HAIR.replace("LIFT = 1", "LIFT = 5"))
        self.assertEqual(self.run_build(), NONE | {"Hair": "rebuilt"})
        self.same_as_fresh()

    def test_a_change_of_one_function_of_build_py_rebuilds_only_its_part(self):
        self.run_build()
        self.module("build", BUILD.replace("return face.shape(size)", "return face.shape(size + 1)"))
        self.assertEqual(self.run_build(), NONE | {"Face": "rebuilt"})
        self.same_as_fresh()

    def test_a_change_of_the_clothes_also_rebuilds_the_hair_that_lies_on_them(self):
        self.run_build()
        self.module("clothes", CLOTHES.replace("WIDE = 2", "WIDE = 3"))
        self.assertEqual(self.run_build(), ALL | {"Face": "reused"})
        self.same_as_fresh()

    def test_the_hair_is_reused_when_the_clothes_come_out_the_same(self):
        self.run_build()
        self.module("clothes", CLOTHES.replace("WIDE * k", "k * WIDE"))
        self.assertEqual(self.run_build(), NONE | {"Body": "rebuilt"})

    def test_a_comment_or_an_unused_definition_rebuilds_nothing(self):
        self.run_build()
        self.module("face", "# a note\n\n" + FACE + "\n\ndef other():\n    return 1\n")
        self.assertEqual(self.run_build(), NONE)

    def test_settings_references_and_tools_rebuild_everything(self):
        self.run_build()
        for path in (self.mini / "build/art.json", self.mini / "design/face.png", self.mini / "design/new.png", self.mini / "reference/body.npz", self.tools / "reference/body.bin", self.tools / "tools/sculpt/mesh.py", self.tools / "tools/version.txt"):
            with self.subTest(path.name):
                self.fill(path, "changed")
                self.assertEqual(self.run_build(), ALL)
        self.assertEqual(self.run_build(), NONE)
        with self.subTest("threads"):
            self.assertEqual(self.run_build(OPENBLAS_NUM_THREADS="3"), ALL)
        with self.subTest("removed"):
            (self.mini / "design/new.png").unlink()
            self.assertEqual(self.run_build(), ALL)

    def each(self, cases):
        """A build that makes one part from each case. cases: {name: {module: text}}, where the part is strands in the module `hair`. Every case gets modules of its own. Returns {module of the part: name}."""
        names = {}
        for k, (name, modules) in enumerate(cases.items()):
            names[f"hair{k}"] = name
            for module, text in modules.items():
                self.module(f"{module}{k}", re.sub(r"\b(hair|middle|deep)\b", rf"\g<1>{k}", text))
        head, rest = BUILD.split("import clothes\nimport face\nimport hair\n")
        made = "".join(f"\n\ndef make_{m}(coat):\n    return {m}.strands(3, coat)\n" for m in names)
        parts = ", ".join(f'"{m}": (make_{m}, [0, 1])' for m in names)
        rest = re.sub(r"    made = .*\n    made \|= .*\n", f"    made = reuse.make({{{parts}}})\n", rest)
        self.module("build", head + "".join(f"import {m}\n" for m in names) + made + rest)
        return names

    def test_follows_every_way_to_reach_a_definition(self):
        """Each case: the modules, and the module `deep` whose change must rebuild the part."""
        use = "def strands(size, coat):\n    return [{} + k for k in coat]\n"
        cases = {
            "through another module": ({"middle": "import deep\n\n\ndef lift():\n    return deep.LIFT\n", "hair": "import middle\n" + use.format("middle.lift()")}, "LIFT = 1\n"),
            "default value": ({"hair": "import deep\n\n\ndef strands(size, coat, lift=deep.LIFT):\n    return [lift + k for k in coat]\n"}, "LIFT = 1\n"),
            "constant of a constant": ({"hair": "from deep import LIFT as RAW\n\nLIFT = RAW * 2\n" + use.format("LIFT")}, "LIFT = 1\n"),
            "another name for a module": ({"hair": "import deep\n\nd = deep\n" + use.format("d.LIFT")}, "LIFT = 1\n"),
            "import with another name inside a function": ({"hair": "def strands(size, coat):\n    import deep as d\n\n    return [d.LIFT + k for k in coat]\n"}, "LIFT = 1\n"),
            "star import": ({"hair": "from deep import *\n" + use.format("LIFT")}, "LIFT = 1\n"),
            "star import of a star import": ({"middle": "from deep import *\n", "hair": "import middle\n" + use.format("middle.LIFT")}, "LIFT = 1\n"),
            "name made at run time": ({"hair": "import deep\n" + use.format('getattr(deep, "LI" + "FT")')}, "LIFT = 1\n"),
            "decorator": ({"hair": "from deep import more\n\n\n@more\n" + use.format("0")}, "def more(f):\n    return lambda size, coat: [1 + k for k in f(size, coat)]\n"),
            "class value": ({"hair": "import deep\n" + use.format("deep.Lift().get()")}, "class Base:\n    HIGH = 1\n\n\nclass Lift(Base):\n    def get(self):\n        return self.HIGH\n"),
            "closure": ({"hair": "import deep\n\nLIFT = deep.make()\n" + use.format("LIFT()")}, "def make():\n    lift = 1\n    return lambda: lift\n"),
            "table of functions": ({"hair": "import deep\n" + use.format('deep.ALL["lift"]()')}, 'def lift():\n    return 1\n\n\nALL = {"lift": lift}\n'),
            "value changed after it was defined": ({"hair": "import deep\n" + use.format("deep.LIFT[0]")}, "LIFT = [0]\nLIFT[0] = 1\n"),
            "value changed by a function during the import": ({"hair": "import deep\n" + use.format("deep.LIFT[0]")}, "LIFT = [0]\n\n\ndef fix(x):\n    x[0] = 1\n\n\n_ = fix(LIFT)\n"),
            "definition in a condition": ({"hair": "import deep\n" + use.format("deep.LIFT")}, "HIGH = True\nif HIGH:\n    LIFT = 1\nelse:\n    LIFT = 0\n"),
            "function without a name": ({"hair": "import deep\n" + use.format('deep.ALL["lift"]()')}, 'def lift():\n    return 1\n\n\nALL = {"lift": lambda: lift()}\n'),
            "function without a name put into a table": ({"hair": "import deep\n\nALL = {}\n_ = deep.fill(ALL)\n" + use.format('ALL["lift"]()')}, 'HIGH = 1\nlift = lambda: HIGH\n\n\ndef fill(x):\n    x["lift"] = lift\n'),
            "value put into a library": ({"hair": "import string\n\nimport deep\n" + use.format("string.LIFT")}, "import string\n\nstring.LIFT = 1\n"),
            "function put into a table by another function": ({"hair": "import deep\n" + use.format('deep.ALL["lift"]()')}, 'ALL = {}\n\n\ndef lift():\n    return 1\n\n\ndef fill(x):\n    x["lift"] = lift\n\n\n_ = fill(ALL)\n'),
            "function put in place of another": ({"hair": "import deep\n" + use.format("deep.lift()")}, "def lift():\n    return 0\n\n\ndef high():\n    return 1\n\n\nlift = high\n"),
        }
        # A statement that is not a definition counts for every part, and would hide a case that is not followed
        alone = {k: cases.pop(k) for k in ("value changed after it was defined", "definition in a condition", "value put into a library")}
        for group in (cases, *({k: v} for k, v in alone.items())):
            names = self.each({k: modules | {"deep": deep} for k, (modules, deep) in group.items()})
            self.assertEqual(set(self.run_build().values()), {"rebuilt"})
            self.assertEqual(set(self.run_build().values()), {"reused"}, self.said)
            old = json.loads(self.out.read_text())
            if len(names) > 1:  # nothing makes one part rely on the modules of another
                self.module("deep0", "LIFT = 5\n")
                self.assertEqual([k for k, how in self.run_build().items() if how == "rebuilt"], ["hair0"])
                self.module("deep0", "LIFT = 1\n")
            for path in self.mini.glob("build/deep*.py"):
                text = path.read_text()
                path.write_text(re.sub(r"(= |return |: \[)1\b", r"\g<1>9", text))
                self.assertNotEqual(path.read_text(), text)
            got, new = self.run_build(), json.loads(self.out.read_text())
            for module, name in names.items():
                with self.subTest(name):
                    self.assertEqual(got[module], "rebuilt")
                    self.assertNotEqual(new[module], old[module])
            for path in self.mini.glob("build/deep*.py"):
                path.unlink()

    def test_a_function_without_a_name_does_not_make_its_part_rely_on_the_whole_module(self):
        self.module("build", BUILD.replace("def head(size):", "TALL = {'face': lambda k: face.shape(k)}\n\n\ndef head(size):").replace("    return face.shape(size)", "    return TALL['face'](size)"))
        self.run_build()
        self.module("hair", HAIR.replace("LIFT = 1", "LIFT = 5"))
        self.assertEqual(self.run_build(), NONE | {"Hair": "rebuilt"})
        self.module("face", FACE.replace("TOP = 7", "TOP = 8"))
        self.assertEqual(self.run_build(), NONE | {"Face": "rebuilt"})
        self.same_as_fresh()

    def test_a_part_that_relies_on_something_unknown_is_rebuilt_every_time(self):
        cases = {
            "time": "import time\n\n\ndef strands(size, coat):\n    return time.time() and coat\n",
            "random.random": "import random\n\n\ndef strands(size, coat):\n    return random.random() and coat\n",
            "os.environ": "import os\n\n\ndef strands(size, coat):\n    return dict(os.environ) and coat\n",
            "eval": 'def strands(size, coat):\n    return eval("coat")\n',
            "globals": 'def strands(size, coat):\n    return globals() and coat\n',
            "importlib": 'import importlib\n\n\ndef strands(size, coat):\n    return importlib.import_module("face") and coat\n',
            "changes LIFT of the module": "LIFT = 1\n\n\ndef strands(size, coat):\n    global LIFT\n    LIFT += 1\n    return coat\n",
            "changes face.TOP": "import face\n\n\ndef strands(size, coat):\n    face.TOP = 1\n    return coat\n",
            "changes KEPT": "KEPT = []\n\n\ndef strands(size, coat):\n    KEPT.append(1)\n    return coat\n",
            "looks whether a file is there": "from pathlib import Path\n\n\ndef strands(size, coat):\n    return [Path('x').exists(), *coat]\n",
            "subprocess.Popen": "def strands(size, coat):\n    import asyncio.subprocess as s\n    return s.subprocess.run(['true']) and coat\n",
        }
        names = self.each({k: {"hair": text} for k, text in cases.items()})
        self.run_build()
        got = self.run_build()
        for module, name in names.items():
            with self.subTest(name):
                self.assertEqual(got[module], "rebuilt")
                self.assertRegex(self.said, rf"{module}: rebuilt\n(  .*\n)*  not kept for the next build: .*{re.escape(name)}")

    def test_an_environment_variable_with_a_fixed_name_is_part_of_what_decides(self):
        self.module("hair", 'import os\n\n\ndef strands(size, coat):\n    return [os.environ.get("LIFT"), *coat]\n')
        self.run_build(LIFT="1")
        self.assertEqual(self.run_build(LIFT="1"), NONE)
        self.assertEqual(self.run_build(LIFT="2"), NONE | {"Hair": "rebuilt"})

    def test_a_value_changed_after_the_import_is_not_kept(self):
        self.module("build", BUILD.replace("def main(out):\n", "def main(out):\n    hair.LIFT = 4\n"))
        for _ in range(2):
            self.assertEqual(self.run_build()["Hair"], "rebuilt")
            self.assertIn("LIFT of hair.py did not have the same value", self.said)

    def test_other_files_that_a_part_reads_are_noted(self):
        other, folder = self.project / "other.txt", self.project / "pieces"
        folder.mkdir()
        self.module("hair", f"import os\n\n\ndef strands(size, coat):\n    try:\n        text = open({str(other)!r}).read()\n    except FileNotFoundError:\n        text = ''\n    return [text, sorted(os.listdir({str(folder)!r})), *coat]\n")
        self.run_build()
        self.assertEqual(self.run_build(), NONE, self.said)
        for path, text in ((other, "a"), (other, "b"), (folder / "new", "")):
            with self.subTest(path.name, text=text):
                self.fill(path, text)
                self.assertEqual(self.run_build(), NONE | {"Hair": "rebuilt"})
                self.assertEqual(self.run_build(), NONE)
        self.same_as_fresh()

    # --- A build that stops, or that runs at the same time as something else ---

    def test_what_a_stopped_build_left_is_not_used(self):
        self.module("clothes", CLOTHES.replace("    return", "    import os\n\n    os.kill(os.getppid(), 9)\n    return"))
        # This returns only when the processes of the parts have ended too, because they share its output
        self.run_build(code=-9)
        self.module("clothes", CLOTHES)
        self.assertEqual(self.run_build()["Body"], "rebuilt")
        self.same_as_fresh()

    def test_a_file_that_was_cut_off_or_damaged_is_not_used(self):
        for name, spoil in {"cut off": lambda b: b[: len(b) // 2], "empty": lambda b: b"", "changed": lambda b: b[:-20] + bytes([b[-20] ^ 1]) + b[-19:]}.items():
            with self.subTest(name):
                self.run_build()
                for path in self.store.iterdir():
                    path.write_bytes(spoil(path.read_bytes()))
                self.assertEqual(self.run_build(), ALL)
                self.same_as_fresh()

    def test_a_part_that_failed_is_made_again_and_the_others_are_kept(self):
        self.module("clothes", CLOTHES.replace("    return", "    raise ValueError('no cloth')\n    return"))
        self.assertEqual(self.run_build(code=1), {"Face": "rebuilt", "Body": "failed"})
        self.assertIn("no cloth", self.said)
        self.module("clothes", CLOTHES)
        self.assertEqual(self.run_build(), ALL | {"Face": "reused"})

    def test_a_part_is_not_kept_when_its_files_change_while_it_is_made(self):
        sheet = self.mini / "design/face.png"
        self.module("face", FACE.replace("    return", f"    open({str(sheet)!r}, 'a').write('.')\n    return"))
        for _ in range(2):
            self.assertEqual(self.run_build()["Face"], "rebuilt")
            self.assertIn("changed while it was made", self.said)

    def test_code_that_changes_before_the_new_process_reads_it_is_not_kept_under_the_old_code(self):
        path, new = self.mini / "build/hair.py", HAIR.replace("LIFT + k", "LIFT - k")
        edit = f"if __name__ != '__main__':\n    Path({str(path)!r}).write_text({new!r})\nimport hair\n"
        alone = BUILD.replace('reuse.make({"Face": (head, 3), "Body": (dressed, 3)})', '{"Body": [0, 2, 4]}')
        self.module("build", alone.replace("import hair\n", edit))
        for _ in range(2):
            self.module("hair", HAIR)
            self.assertEqual(self.run_build()["Hair"], "rebuilt")
            self.assertIn("changed while it was made", self.said)

    def test_two_builds_at_the_same_time_give_the_same_result(self):
        env = os.environ | {"NINGYO_ROOT": str(self.tools), "NINGYO_PROJECT": str(self.project)}
        outs = [self.project / f"{k}.json" for k in range(3)]
        runs = [subprocess.Popen([sys.executable, "-B", str(self.mini / "build/build.py")], cwd=self.project, env=env | {"OUT": str(out)}, stdout=subprocess.DEVNULL) for out in outs]
        self.assertEqual([r.wait() for r in runs], [0, 0, 0])
        self.assertEqual(self.run_build(), NONE)
        for out in outs:
            self.assertEqual(out.read_text(), self.out.read_text())
        self.assertEqual(list(self.store.glob("*.part")), [])

    # --- Rebuilding everything ---

    def test_fresh_uses_only_what_the_same_build_made(self):
        self.run_build()
        self.assertEqual(self.run_build(NINGYO_FRESH="a"), ALL)
        self.assertEqual(self.run_build(NINGYO_FRESH="a"), NONE)
        self.assertEqual(self.run_build(NINGYO_FRESH="b"), ALL)
        self.assertEqual(self.run_build(), NONE)

    def test_fresh_names_a_part_that_comes_out_different_every_time(self):
        self.module("hair", "import threading\n\n\ndef strands(size, coat):\n    return [threading.get_native_id(), *coat]\n")
        self.run_build()
        self.run_build(NINGYO_FRESH="a")
        self.assertRegex(self.said, "✗ Hair: the kept result was not the same")
        self.assertNotRegex(self.said, "✗ (Face|Body)")

    def test_the_order_of_a_set_is_always_the_same(self):
        self.module("hair", "def strands(size, coat):\n    return list({'a', 'b', 'c', 'd', 'e', 'f'})\n")
        self.run_build()
        self.same_as_fresh()

    # --- The store ---

    def reuse(self, code, **env):
        env = os.environ | {"NINGYO_PROJECT": str(self.project), "PYTHONPATH": str(self.tools / "tools/sculpt")} | env
        return subprocess.run([sys.executable, "-B", "-c", f"import reuse\n{code}"], cwd=self.project, env=env, capture_output=True, text=True, check=True).stdout

    def test_keeps_the_newest_results_up_to_the_limit(self):
        for k in range(5):
            self.fill(self.store / f"old-{k}", "x" * 100)
            os.utime(self.store / f"old-{k}", (k, k))
        self.fill(self.store / "stopped.part", "")
        os.utime(self.store / "stopped.part", (0, 0))
        self.fill(self.store / "running.part", "")
        self.reuse("reuse.LIMIT = 250\nreuse.USED.add('old-0')\nreuse.sweep()")
        self.assertEqual(sorted(p.name for p in self.store.iterdir()), ["old-0", "old-3", "old-4", "running.part"])

    def test_a_slow_calculation_of_the_tools_is_kept_too(self):
        said = lambda given, **env: self.reuse(f"print(reuse.kept('grid', {given}, lambda: [1]))", **env)
        self.assertEqual(said("[1]"), "grid: rebuilt\n[1]\n")
        self.assertEqual(said("[1]"), "grid: reused\n[1]\n")
        self.assertEqual(said("[2]"), "grid: rebuilt\n[1]\n")
        self.assertEqual(said("[1]", NINGYO_FRESH="a"), "grid: rebuilt\n[1]\n")
        self.assertEqual(said("[1]", NINGYO_FRESH="a"), "grid: reused\n[1]\n")
        self.fill(self.tools / "tools/version.txt", "0.2.0\n")
        self.assertEqual(said("[1]"), "grid: rebuilt\n[1]\n")

    def test_processes_that_need_the_same_slow_calculation_make_it_once(self):
        env = os.environ | {"NINGYO_PROJECT": str(self.project), "PYTHONPATH": str(self.tools / "tools/sculpt"), "NINGYO_FRESH": "a"}
        code = "import reuse, time\nprint(reuse.kept('grid', [1], lambda: (time.sleep(2), 1)[1:]))"
        runs = [subprocess.Popen([sys.executable, "-B", "-c", code], cwd=self.project, env=env, stdout=subprocess.PIPE, text=True) for _ in range(4)]
        self.assertEqual(sorted(r.communicate()[0] for r in runs), ["grid: rebuilt\n(1,)\n", *["grid: reused\n(1,)\n"] * 3])

    def test_a_process_that_is_stopped_does_not_keep_the_others_waiting(self):
        env = os.environ | {"NINGYO_PROJECT": str(self.project), "PYTHONPATH": str(self.tools / "tools/sculpt")}
        stuck = subprocess.Popen([sys.executable, "-B", "-c", "import reuse, time\nreuse.kept('grid', [1], lambda: (print('started', flush=True), time.sleep(600)))"], cwd=self.project, env=env, stdout=subprocess.PIPE, text=True)
        self.assertEqual(stuck.stdout.readline(), "started\n")
        stuck.kill()
        stuck.communicate()
        self.assertEqual(self.reuse("print(reuse.kept('grid', [1], lambda: 2))"), "grid: rebuilt\n2\n")


if __name__ == "__main__":
    unittest.main()
