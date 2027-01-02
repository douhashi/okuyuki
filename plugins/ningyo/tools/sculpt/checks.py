"""Runs the checks of the steps (step.py), and uses the last result again when nothing that could change it is different. Runs on standard Python only.

A result is kept only if the check ended normally and its inputs were the same before and after it ran. The newest result of each check is in .tmp/cache/checks/<character>/<check>.zip.
If it cannot be known whether an input changed, the check runs again. To measure everything again, delete that folder.
"""

import functools
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from places import ENV, PROJECT, ROOT

# Environment variables that only say which terminal or conversation a command runs in. All others are part of the key (only as a hash)
SESSION = re.compile(r"(?:_|PWD|OLDPWD|SHLVL|TERM|TERM_\w+|COLORTERM|COLUMNS|LINES|WINDOWID|TMUX\w*|STY|SSH_\w+|XDG_SESSION_ID|INVOCATION_ID|JOURNAL_STREAM|SYSTEMD_EXEC_PID|MANAGERPID\w*|CLAUDECODE|CLAUDE_\w+|T3CODE_\w+)")
# The project's automated tests may read the production record through these. It changes with every step, so it is not part of the key, and such tests always run
RECORD = re.compile(rb"progress\.json|records\.ts")
# The folders of the project whose content is not compared. Nothing that decides a result may be in them, except node_modules, where the size and the times of the files are compared
OUTSIDE = (".git", ".tmp", "node_modules")
CODE = {".ts", ".mts", ".cts", ".tsx", ".js", ".mjs", ".cjs", ".jsx", ".py"}


class Unknown(Exception):
    """The reason why it cannot be known whether the inputs are the same."""


@dataclass
class Check:
    """One check. Its output is kept as <name>.txt."""

    name: str
    # Makes the command from the folder to write the results into
    command: callable
    # The names of the files it may write into that folder. They go to .tmp/<character>-check/
    outputs: tuple = ()
    # The files it writes directly to their place instead: {name: path}
    placed: dict = field(default_factory=dict)
    # The Python scripts it runs. The versions in their environments are part of the key
    scripts: tuple = ()
    # The files it reads. None: it can run any code of the project, so everything in the project counts
    reads: tuple | None = None
    # Runs the automated tests of the character
    tests: bool = False
    # The file with the values, if the caller decides from them whether they pass. Then exit code 1 (outside a limit) is also a finished check
    values: str | None = None


@functools.cache
def output(*command):
    """What a command prints. If it fails, for example because it is too old to know the arguments, its version cannot be known."""
    try:
        return subprocess.run(command, cwd=PROJECT, env=ENV, check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as e:
        raise Unknown(f"`{' '.join(map(str, command[:3]))}` failed") from e


@functools.cache
def libraries(script):
    """The versions of Python and of all libraries that uv uses for a script."""
    output("uv", "sync", "--quiet", "--script", str(script))  # so that they are already there before the first run
    home = Path(output("uv", "python", "find", "--script", str(script))).parent.parent
    try:
        return [(home / "pyvenv.cfg").read_text(), sorted(p.name for lib in ("lib/python*", "Lib") for p in home.glob(f"{lib}/site-packages/*.dist-info"))]
    except OSError as e:
        raise Unknown(f"cannot read the environment of {Path(script).name}") from e


@functools.cache
def surroundings():
    """What every check depends on besides its files."""
    return [
        platform.uname(),
        sys.version,
        sorted(f"{d.name} {d.version}" for d in importlib.metadata.distributions()),
        output("uv", "--version"),
        output("node", "-p", "JSON.stringify([process.execPath, process.versions])"),
        sorted((k, v) for k, v in ENV.items() if not SESSION.fullmatch(k)),
    ]


def stamp(at):
    return [at.st_size, at.st_mtime_ns, at.st_ctime_ns]


def content(path):
    """(the hash of a file, its size and times). A file that does not exist is also an input."""
    try:
        at = path.stat()
        if not stat.S_ISREG(at.st_mode):
            raise Unknown(f"{path} is not a file")
        return hashlib.sha256(path.read_bytes()).hexdigest(), stamp(at)
    except FileNotFoundError as e:
        if path.is_symlink():
            raise Unknown(f"{path} points to nothing") from e
        return None, None
    except OSError as e:
        raise Unknown(f"cannot read {path}") from e


def walk(top, skip=lambda path: False):
    """All folders and files under a folder, except the skipped ones, as (path, is it a folder)."""

    def stop(e):
        raise Unknown(f"cannot read {e.filename}") from e

    for at, folders, files in os.walk(top, onerror=stop):
        folders[:] = sorted(k for k in folders if not skip(Path(at, k)))
        yield from ((Path(at, k), True) for k in folders)
        yield from ((p, False) for k in sorted(files) if not skip(p := Path(at, k)))


def tree(top, skip=lambda path: False):
    """{path: content} of everything in a folder."""
    found = {}
    for path, folder in walk(top, skip):
        if folder and path.is_symlink():
            raise Unknown(f"{path} is a link to a folder")
        found[str(path)] = ("folder", None) if folder else content(path)
    return found


def installed():
    """The size and the times of every file in node_modules. Package managers link the folders inside it to each other."""
    top = (PROJECT / "node_modules").resolve()
    found = {}
    for path, _ in walk(top, lambda p: p.parent == top and p.name.startswith(".vite")):
        try:
            if path.is_symlink():
                real = path.resolve()
                seen = real.is_relative_to(top) or real.is_relative_to(PROJECT) and real.relative_to(PROJECT).parts[:1] not in {(k,) for k in OUTSIDE}
                if path.is_dir() and not seen:
                    raise Unknown(f"{path} is a link to a folder whose content is not compared")
                found[str(path)] = [os.readlink(path), stamp(path.stat()) if path.is_file() else None]
            elif path.is_file():
                found[str(path)] = stamp(path.stat())
        except OSError as e:
            raise Unknown(f"cannot read {path}") from e
    return found


def whole(data):
    """Whether the JSON was written to its end."""
    try:
        json.loads(data)
    except ValueError:
        return False
    return True


class Checks:
    """The checks of one character."""

    def __init__(self, name):
        self.at, self.out, self.store = PROJECT / "characters" / name, PROJECT / f".tmp/{name}-check", PROJECT / ".tmp/cache/checks" / name

    def snapshot(self, check):
        """(the key of a check, the times of its files). The key is the same only if everything that can change the result is the same."""
        files = tree(ROOT / "tools") | tree(ROOT / "reference")
        modules = None
        if check.reads is None:
            skip = {PROJECT / k for k in OUTSIDE} | {self.at / "progress.json", *check.placed.values()}
            files |= tree(PROJECT, skip.__contains__)
            for path in check.placed.values():  # the command makes this folder if it is not there yet
                files.pop(str(path.parent), None)
            modules = installed()
            if check.tests and (found := next((p for p, folder in walk(self.at) if not folder and p.suffix in CODE and RECORD.search(p.read_bytes())), None)):
                raise Unknown(f"{found.relative_to(PROJECT)} refers to the production record")
        else:
            files |= {str(p): content(p) for p in check.reads}
        inputs = [check.name, [str(c) for c in check.command(Path("out"))], surroundings(), [libraries(s) for s in check.scripts], {p: k for p, (k, _) in files.items()}, modules]
        return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest(), {p: t for p, (_, t) in files.items()}

    def kept(self, check, key):
        """The files of the kept result, or None if there is none for the key."""
        path = self.store / f"{check.name}.zip"
        if not path.exists():
            return None
        try:
            with zipfile.ZipFile(path) as z:  # reading also compares the CRC
                made = json.loads(z.read("made"))
                return {n: z.read(n) for n in made["files"]} if made["key"] == key else None
        except Exception as e:  # in whatever way it is damaged, the check runs again and replaces it
            print(f"  the kept result of {check.name} is damaged, so it is not used ({e})")
            return None

    def keep(self, check, key, files, folder):
        with zipfile.ZipFile(folder / "kept", "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in {"made": json.dumps({"key": key, "files": list(files)}), **files}.items():
                z.writestr(name, data)
        os.replace(folder / "kept", self.store / f"{check.name}.zip")

    def place(self, check, files):
        """Put the results in their places. What an earlier run left and this one did not write is removed."""
        for name in (*check.outputs, *check.placed, f"{check.name}.txt"):
            path = check.placed.get(name, self.out / name)
            if name in files:
                path.write_bytes(files[name])
            else:
                path.unlink(missing_ok=True)

    def run(self, check):
        """Use the kept result or run the check. Returns (did it pass, what to print)."""
        log = f"{check.name}.txt"
        shown = (self.out / log).relative_to(PROJECT)
        try:
            before, why = self.snapshot(check), ""
        except Unknown as e:
            before, why = None, str(e)
        if before and (files := self.kept(check, before[0])) is not None:
            self.place(check, files)
            return True, f"reused {check.name} (nothing it depends on has changed. Its output: {shown})"
        start = time.monotonic()
        with tempfile.TemporaryDirectory(dir=self.store, prefix=f"{check.name}-") as folder:
            folder = Path(folder)
            got = subprocess.run([str(c) for c in check.command(folder)], cwd=PROJECT, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            took = time.monotonic() - start
            paths = {n: folder / n for n in check.outputs} | check.placed
            files = {n: p.read_bytes() for n, p in paths.items() if p.exists()} | {log: got.stdout}
            good = got.returncode == 0 or check.values is not None and got.returncode == 1
            if check.values:
                good = good and whole(files.get(check.values, b""))
            if good and before:
                try:
                    if self.snapshot(check) == before:
                        self.keep(check, before[0], files, folder)
                    else:
                        why = "one of its files changed while it ran"
                except Unknown as e:
                    why = str(e)
        if check.placed:  # they are already there, also when it failed
            (self.out / log).write_bytes(got.stdout)
        else:
            self.place(check, files)
        said = f"measured {check.name} ({took:.1f} s{f'. Not kept for the next time: {why}' if good and why else ''})"
        if check.values and good:
            return True, f"{said}. Its output: {shown}"
        return good, f"{said}\n{got.stdout.decode(errors='replace').rstrip()}"

    def all(self, checks):
        """Run checks that do not wait for each other side by side. Prints each one when it ends, and returns {name: did it pass}."""
        for folder in (self.out, self.store):
            folder.mkdir(parents=True, exist_ok=True)
        passed = {}
        with ThreadPoolExecutor(max(1, len(checks))) as pool:
            jobs = {pool.submit(self.run, c): c.name for c in checks}
            for job in as_completed(jobs):
                passed[jobs[job]], said = job.result()
                print(said)
        return passed
