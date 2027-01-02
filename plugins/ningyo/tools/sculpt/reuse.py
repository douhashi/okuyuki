"""Keeps the result of each part in .tmp/cache/build/ of the project, and uses it again while everything the part is made from stays the same. If it is not sure, it makes the part again.

make({name: (function, *arguments)}) makes the parts side by side and returns {name: result}. Call it again with a result as an argument to make the parts that rely on it.
Each part is made in a new process, which only sees the modules as they are right after the import. Pass everything else as an argument.

What decides that a result can be used again: the definitions the function reaches in the modules of the character (name by name) and the values they have, the arguments, all files of the character in build/ (other than .py), design/ and reference/, the tools, the shared references, the versions of Python and the libraries, the kind of computer, and every other file that was read while the part was made.
How to write build.py for it is in docs/pipeline.md#reusing-the-parts-that-did-not-change. Import this before the modules of the character, so that it sees every file they read.
"""

import ast
import builtins
import contextlib
import fcntl
import hashlib
import importlib.metadata
import importlib.util
import io
import multiprocessing
import os
import pickle
import platform
import re
import sys
import sysconfig
import tempfile
import threading
import time
import types
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import cache
from pathlib import Path

from places import PROJECT, ROOT

STORE = PROJECT / ".tmp/cache/build"
LIMIT = 2 * 10**9  # how many bytes of results that the last build did not use are kept
# A build with --fresh passes its own number here. Then only what was made under that number is used
RUN = os.environ.get("NINGYO_FRESH", "")
# The order of a set of strings changes with every process. The new processes get one fixed order, so that the same part always comes out the same
os.environ.setdefault("PYTHONHASHSEED", "0")
SETTINGS = re.compile(r"_NUM_THREADS$|^(OPENBLAS|OMP|KMP|MKL|VECLIB|NUMBA|NPY|OPENCV)_|^PYTHONHASHSEED$")
LIBRARIES = tuple({os.path.realpath(sysconfig.get_path(k)) for k in ("stdlib", "platstdlib", "purelib", "platlib")})
TOOLS = os.path.realpath(ROOT / "tools/sculpt")

digest = lambda data: hashlib.sha256(data).hexdigest()
inside = lambda path, folders: any(path == f or path.startswith(f + os.sep) for f in folders)


# --- Files ----------------------------------------------------------------------


def state(path):
    """What a file or a folder holds now. The names, for a folder."""
    try:
        return digest("\0".join(sorted(os.listdir(path))).encode()) if os.path.isdir(path) else digest(Path(path).read_bytes())
    except OSError:
        return "missing"


def under(folder):
    """The files of a folder. Hidden files and backups of an editor are left out. If a part does read one, it is noted as read."""
    for at, folders, files in os.walk(folder, followlinks=True):
        folders[:] = [f for f in folders if f != "__pycache__" and not f.startswith(".")]
        yield from (os.path.join(at, f) for f in files if not f.startswith(".") and not f.endswith("~"))


def snapshot(build):
    """{path: (content, times)} of the files that every part relies on. build: the folder of build.py, or None for only the tools."""
    files = [*under(TOOLS), *under(ROOT / "reference"), str(ROOT / "tools/version.txt")]
    if build:
        files += [f for f in under(build) if not f.endswith(".py")]
        files += [f for k in ("design", "reference") for f in under(Path(build).parent / k)]
    out = {}
    for f in files:
        try:
            s = os.stat(f)
            out[os.path.realpath(f)] = state(f), (s.st_mtime_ns, s.st_ctime_ns, s.st_size)
        except FileNotFoundError:  # removed after it was listed
            out[os.path.realpath(f)] = "missing", ()
    return out


@cache
def computer():
    """The kind of computer and the versions, which can change the rounding of the numbers."""
    try:
        cpu = sorted({line for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith(("model name", "flags", "Features", "CPU part"))})
    except OSError:
        cpu = platform.processor()
    count = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    libraries = sorted(f"{d.name} {d.version}" for d in importlib.metadata.distributions())
    return [sys.version, platform.system(), platform.machine(), platform.libc_ver(), cpu, count, libraries]


def conditions():
    return [computer(), sorted((k, v) for k, v in os.environ.items() if SETTINGS.search(k) and k != "NUMBA_CACHE_DIR")]


# --- Values ---------------------------------------------------------------------


class Values(pickle.Pickler):
    """Turns a value into bytes that are the same whenever the value is the same, and notes the functions and the types in it (seen)."""

    def __init__(self, seen):
        self.out, self.seen = io.BytesIO(), seen
        super().__init__(self.out, 5)

    def persistent_id(self, x):
        if isinstance(x, types.ModuleType):
            return "module", x.__name__
        if isinstance(x, (set, frozenset)):
            return "set", sorted(described(k, self.seen, True) for k in x)
        # A method that belongs to an object is written together with that object
        if isinstance(x, type) or (callable(x) and hasattr(x, "__qualname__") and isinstance(getattr(x, "__self__", None), (types.NoneType, types.ModuleType))):
            return "code", self.note(x), x.__qualname__
        self.note(type(x))
        return None

    def note(self, x):
        """Note where a function or a type is defined: the module, and the name in it (for a function without a name, the line). In a new process, the module of build.py has another name."""
        module = {"__mp_main__": "__main__"}.get(name := getattr(x, "__module__", None), name)
        name = x.__qualname__.split(".")[0]
        self.seen.add((module, x.__code__.co_firstlineno if name == "<lambda>" else name))
        return module

    def reducer_override(self, x):
        if type(x).__qualname__ in ("KDTree", "cKDTree"):  # its own copy holds unused memory, which changes every time
            return type(x), (x.data, x.leafsize), x.boxsize
        try:
            x.__reduce_ex__(5)
        except TypeError:  # an open file or a lock. It holds nothing that decides a shape
            return str, (type(x).__qualname__,)
        return NotImplemented


def described(x, seen, apart=False):
    """apart: two names for one object count the same as two equal objects."""
    p = Values(seen)
    p.fast = apart
    p.dump(x)
    return digest(p.out.getvalue())


# --- Code -----------------------------------------------------------------------

DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
IMPORTS = (ast.Import, ast.ImportFrom)
# Names whose result is not decided by what the key holds
UNSURE = re.compile(r"(time|datetime|random|uuid|secrets|importlib|inspect|subprocess|multiprocessing|ctypes|socket|urllib|http|numpy\.random)(\.|$)|os\.(urandom|getpid|getcwd)$|sys\.(modules|argv)|concurrent\.futures\.(process|ProcessPoolExecutor)|cv2\.(VideoCapture|FileStorage)")
SEEDED = re.compile(r"(numpy\.random\.(default_rng|RandomState|SeedSequence|PCG64|Philox)|random\.Random)$")
SAFE = re.compile(r"numpy\.random\.Generator$|importlib\.metadata(\.|$)")
BUILTIN = {"eval", "exec", "compile", "globals", "locals", "vars", "__import__", "input", "id"}
# Whether a file is there is not noted like reading it
LOOKS = {"exists", "is_file", "is_dir", "isfile", "isdir", "stat", "getmtime", "getsize"}
CHANGES = {"append", "extend", "insert", "add", "update", "setdefault", "pop", "popitem", "remove", "discard", "clear", "sort", "reverse", "fill"}


def main_only(s):
    """if __name__ == "__main__": does not run in the new processes."""
    return isinstance(s, ast.If) and not s.orelse and ast.unparse(s.test) in ("__name__ == '__main__'", "'__main__' == __name__")


def plain(target):
    return all(isinstance(n, (ast.Name, ast.Tuple, ast.List, ast.Starred, ast.expr_context)) for n in ast.walk(target))


class Module:
    """The definitions of a module: names {name: [statements]}, imports {name: [(module, name in it or None)]}, and the statements that only do something (loose)."""

    def __init__(self, path, text):
        self.path, self.text = path, text
        self.body = body = [s for s in ast.parse(text, path).body if not main_only(s)]
        self.names, self.imports, self.loose, self.top = {}, {}, [], set()
        for s in body:
            if not isinstance(s, DEFINITIONS):
                self.top |= {m for n in ast.walk(s) if isinstance(n, IMPORTS) for m, _ in self.targets(n).values()}
            for n in ast.walk(s):
                if isinstance(n, IMPORTS):
                    for name, to in self.targets(n).items():
                        self.imports.setdefault(name, []).append(to)
            if isinstance(s, IMPORTS):
                continue
            bound = {s.name} if isinstance(s, DEFINITIONS) else {n.id for n in ast.walk(s) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {n.name for n in ast.walk(s) if isinstance(n, DEFINITIONS)}
            for name in bound:
                self.names.setdefault(name, []).append(s)
            targets = s.targets if isinstance(s, ast.Assign) else [s.target] if isinstance(s, (ast.AnnAssign, ast.AugAssign)) else None
            text_only = isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
            if not isinstance(s, DEFINITIONS) and not text_only and not (targets and all(plain(t) for t in targets)):
                self.loose.append(s)

    @staticmethod
    def targets(n):
        """{name it gets here: (module, name in it)} of an import."""
        if isinstance(n, ast.Import):
            return {a.asname or a.name.split(".")[0]: (a.name if a.asname else a.name.split(".")[0], None) for a in n.names} | {f" {a.name}": (a.name, None) for a in n.names if "." in a.name}
        start = "." * n.level + (n.module or "")
        return {a.asname or a.name if a.name != "*" else f"*{start}": (start, a.name) for a in n.names}


class Code:
    """Everything a function reaches in the modules of the character. used: the statements, values: what the names hold after the import, unsure: why the result may change although nothing here does."""

    def __init__(self, roots, loaded=None):
        self.loaded, self.modules = loaded or {}, {}
        self.used, self.values, self.unsure, self.settings = {}, {}, set(), {}
        self.live = {os.path.realpath(m.__file__): m for m in list(sys.modules.values()) if getattr(m, "__file__", None)}
        self.todo, self.seen, self.roots = [], set(), set(roots)
        self.first = set()  # the modules that are imported before any part starts
        while self.todo or self.roots:
            self.rooted()
            while self.todo:
                self.walk(*self.todo.pop())

    def rooted(self):
        """Follow the functions and the types found in the arguments and the values."""
        roots, self.roots = self.roots, set()
        for module, name in roots:
            if module and (path := self.locate(module)):
                self.before(path)
                self.name(path, name) if isinstance(name, str) else self.line(path, name)

    def before(self, path):
        if path in self.first:
            return
        self.first.add(path)
        m = self.module(path)
        self.todo += [(path, s) for s in m.loose]  # a statement that only does something can change any module, so every part relies on it
        for name in m.top:
            if other := self.locate(name):
                self.before(other)

    def locate(self, name):
        """The file of a module of the character. None for a library or a tool, which the key holds as a whole."""
        if name.startswith("."):
            self.unsure.add(f"it imports {name}, and imports with a dot are not followed")
            return None
        found = sys.modules.get(name)
        try:
            file = found.__file__ if found else importlib.util.find_spec(name).origin
        except (AttributeError, ImportError, ValueError):
            return None
        path = os.path.realpath(file) if file and os.path.exists(file) else None
        if path is None or inside(path, (*LIBRARIES, TOOLS)):
            return None
        if "." in name or not path.endswith(".py") or os.path.basename(path) == "__init__.py":
            self.unsure.add(f"it imports {name}, and packages are not followed")
            return None
        return path

    def module(self, path):
        if path not in self.modules:
            text = self.loaded.get(path)
            self.modules[path] = Module(path, Path(path).read_bytes() if text is None else text)
        return self.modules[path]

    def whole(self, path):
        """All of a module, for when it is not clear which name is used."""
        if (path, None) not in self.seen:
            self.seen.add((path, None))
            m = self.module(path)
            for name in m.names:
                self.name(path, name)
            self.todo += [(path, s) for s in m.loose]
            self.starred(m)

    def line(self, path, line):
        """The statement around a function without a name."""
        around = [(path, s) for s in self.module(path).body if s.lineno <= line <= s.end_lineno]
        self.todo += around
        if not around:
            self.whole(path)

    def starred(self, m):
        """from x import *: every name may come from there."""
        for name, to in m.imports.items():
            if name.startswith("*") and (other := self.locate(to[0][0])):
                self.whole(other)

    def name(self, path, name):
        if (path, name) in self.seen:
            return
        self.seen.add((path, name))
        m = self.module(path)
        if name not in m.names and name not in m.imports:
            return self.whole(path)
        self.todo += [(path, s) for s in m.names.get(name, ())]
        for module, other in m.imports.get(name, ()):
            if at := self.locate(module):
                self.name(at, other) if other else self.whole(at)
        if name in m.names and path in self.first and path in self.live:
            self.values[f"{name} of {os.path.basename(path)}"] = self.value(vars(self.live[path]).get(name))

    def value(self, x):
        seen = set()
        try:
            out = described(x, seen, True)
        except Exception:  # whatever an object raises when it cannot be copied. The statement that makes it is still in the key
            out = type(x).__qualname__
        self.roots |= seen
        return out

    def dotted(self, m, node):
        """The full name of a library function, such as numpy.random.default_rng."""
        if isinstance(node, ast.Attribute):
            return (base := self.dotted(m, node.value)) and f"{base}.{node.attr}"
        if isinstance(node, ast.Name) and node.id in m.imports:
            module, name = m.imports[node.id][0]
            return f"{module}.{name}" if name else module
        return None

    def walk(self, path, s):
        if (path, id(s)) in self.used:
            return
        m = self.module(path)
        self.used[path, id(s)] = s
        self.starred(m)
        doubt = lambda n, why: self.unsure.add(f"line {n.lineno} of {os.path.basename(path)} {why}")
        done = set()  # the nodes that were handled together with the one around them
        function = isinstance(s, DEFINITIONS)
        own = {n.id for n in ast.walk(s) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {n.arg for n in ast.walk(s) if isinstance(n, ast.arg)}

        def shared(node, libraries=True):
            """Whether a place such as NAME[0].x belongs to a module, not to the function."""
            while isinstance(node, (ast.Attribute, ast.Subscript)):
                node = node.value
            if not function or not isinstance(node, ast.Name) or node.id in own:
                return False
            return node.id in m.names or any(libraries or self.locate(k) for k, _ in m.imports.get(node.id, ()))

        for n in ast.walk(s):
            if isinstance(n, ast.Global):
                doubt(n, f"changes {', '.join(n.names)} of the module")
            elif isinstance(n, (ast.Attribute, ast.Subscript)) and isinstance(n.ctx, (ast.Store, ast.Del)) and shared(n):
                doubt(n, f"changes {ast.unparse(n)}")
            elif isinstance(n, IMPORTS) and n is not s:
                for module, _ in Module.targets(n).values():
                    if at := self.locate(module):
                        self.whole(at)
            elif isinstance(n, ast.Call):
                if isinstance(n.func, ast.Attribute) and n.func.attr in CHANGES and shared(n.func.value, libraries=False):
                    doubt(n, f"changes {ast.unparse(n.func.value)}")
                if isinstance(n.func, ast.Attribute) and n.func.attr in LOOKS:
                    doubt(n, "looks whether a file is there")
                if (n.args or n.keywords) and SEEDED.match(self.dotted(m, n.func) or ""):
                    done.add(id(n.func))
            self.setting(m, n, done)
            if id(n) in done:
                done |= {id(k) for k in ast.iter_child_nodes(n)}
                continue
            if isinstance(n, (ast.Attribute, ast.Name)) and (full := self.dotted(m, n)):
                if full in ("os.environ", "os.getenv") or (UNSURE.match(full) and not SAFE.match(full)):
                    doubt(n, f"uses {full}")
                    done |= {id(k) for k in ast.iter_child_nodes(n)}
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
                for module, name in m.imports.get(n.value.id, ()):
                    if name is None and (at := self.locate(module)):
                        self.name(at, n.attr)
                        done.add(id(n.value))
            elif isinstance(n, ast.Name):
                if n.id in m.names or n.id in m.imports:
                    self.name(path, n.id)
                elif n.id in BUILTIN and n.id not in own and hasattr(builtins, n.id):
                    doubt(n, f"uses {n.id}")

    def setting(self, m, n, done):
        """An environment variable with a fixed name: its value goes into the key."""
        env = lambda k: self.dotted(m, k) == "os.environ"
        at = name = None
        if isinstance(n, ast.Subscript) and env(n.value):
            at, name = n.value, n.slice
        elif isinstance(n, ast.Call) and n.args:
            if isinstance(n.func, ast.Attribute) and n.func.attr in ("get", "setdefault") and env(n.func.value):
                at, name = n.func.value, n.args[0]
            elif self.dotted(m, n.func) == "os.getenv":
                at, name = n.func, n.args[0]
        if isinstance(name, ast.Constant) and isinstance(name.value, str):
            done.add(id(at))
            self.settings[name.value] = os.environ.get(name.value)

    def text(self):
        return digest(repr([(os.path.basename(path), ast.dump(s)) for (path, _), s in sorted(self.used.items(), key=lambda k: (k[0][0], k[1].lineno, k[1].col_offset))]).encode())


# --- Watching a new process -------------------------------------------------------

READ, LOADED, STARTED = {}, {}, set()


def watch():
    """In a new process, note every file that is read, the text of every module that is imported, and every program that is started."""
    busy = []
    ours = os.path.realpath(PROJECT / ".tmp/cache")

    def note(path, imported=False):
        if busy or not isinstance(path, (str, bytes, os.PathLike)):
            return
        busy.append(1)
        try:
            path = os.path.abspath(os.fsdecode(path))
            real = os.path.realpath(path)
            if inside(real, (*LIBRARIES, ours, "/proc", "/sys", "/dev")):
                return
            if not imported:
                READ.setdefault(path, state(path))
            elif real.endswith(".py") or "__pycache__" in real:
                text = importlib.util.source_from_cache(real) if real.endswith(".pyc") else real
                LOADED[text] = Path(text).read_bytes()
        finally:
            busy.clear()

    def hook(event, args):
        if event == "open":
            path, _, flags = args
            if not (flags or 0) & (os.O_WRONLY | os.O_TRUNC):
                note(path, sys._getframe(1).f_code.co_filename.startswith(("<frozen importlib", "<frozen runpy")))
        elif event in ("os.listdir", "os.scandir"):
            if "importlib" not in sys._getframe(1).f_code.co_filename:  # Python looks for modules and libraries
                note(args[0] or ".")
        elif event in ("subprocess.Popen", "os.system", "os.exec", "os.fork", "os.forkpty", "os.posix_spawn", "socket.connect") and not busy:
            STARTED.add(f"it uses {event}")

    sys.addaudithook(hook)
    frame = sys._getframe()
    while frame and not (frame.f_code.co_name == "<module>" and frame.f_globals["__name__"] == "__mp_main__"):
        frame = frame.f_back
    if frame:  # build.py was read before this. If it has changed since then, its text is not what runs here
        path = os.path.realpath(frame.f_code.co_filename)
        busy.append(1)
        text = Path(path).read_bytes()
        busy.clear()
        LOADED[path] = text if compile(text, frame.f_code.co_filename, "exec") == frame.f_code else b""
    if importlib.util.find_spec("cv2"):  # it opens files without telling Python
        import cv2

        for name in ("imread", "imreadmulti"):
            real = getattr(cv2, name)
            setattr(cv2, name, lambda path, *args, real=real, **more: (note(path), real(path, *args, **more))[1])


# The name is set before the new process imports build.py. parent_process() is set only after that
if multiprocessing.current_process().name != "MainProcess":
    watch()


def follow():
    """End this process when the build stops. Otherwise it would wait for work for ever."""

    def wait():
        multiprocessing.parent_process().join()
        os._exit(1)

    threading.Thread(target=wait, daemon=True).start()


def work(job):
    """Runs in a new process. job: the function and its arguments, as bytes."""
    function, args = pickle.loads(job)
    seen = set()
    described((function, args), seen)
    read = dict(READ)
    code = Code(seen, LOADED)
    READ.clear()  # what was read to follow the code is not something the part relies on
    READ.update(read)
    result = function(*args)
    same = all(LOADED.get(path, m.text) == m.text for path, m in code.modules.items())
    return {"data": pickle.dumps(result, 5), "reads": dict(READ), "code": code.text() if same else "", "values": code.values, "started": sorted(STARTED)}


# --- The kept results ---------------------------------------------------------------

USED = set()  # what this process used or made


def load(key):
    """A kept result, or None. A file that was cut off or damaged, or whose other files have changed, is not used."""
    path = STORE / key
    try:
        head, data = (raw := path.read_bytes())[:64], memoryview(raw)[64:]
        if digest(data).encode() != head:
            return None
        os.utime(path)
    except FileNotFoundError:
        return None
    kept = pickle.loads(data)
    if any(state(p) != was for p, was in kept["reads"].items()):
        return None
    USED.add(key)
    return kept


def save(key, data, reads):
    """Write to another name first, so that nobody sees half of a file."""
    body = pickle.dumps({"run": RUN, "reads": reads, "data": data}, 5)
    part = None
    try:
        STORE.mkdir(parents=True, exist_ok=True)
        at, part = tempfile.mkstemp(".part", dir=STORE)
        with os.fdopen(at, "wb") as f:
            f.write(digest(body).encode() + body)
        os.replace(part, STORE / key)
        USED.add(key)
    except OSError as error:  # such as a full disk. The result itself is fine
        print(f"✗ the result could not be kept for the next build: {error}", flush=True)
        if part:
            Path(part).unlink(missing_ok=True)


def sweep():
    """Besides what was just used, keep the newest results up to LIMIT. Also remove old locks and what a stopped build left half written."""
    found = []
    for path in STORE.glob("*"):
        try:
            s = path.stat()
        except FileNotFoundError:  # another build removed it
            continue
        if path.suffix in (".part", ".lock"):
            if s.st_mtime < time.time() - 3600:
                path.unlink(missing_ok=True)
        elif path.name not in USED:
            found.append((s.st_mtime, s.st_size, path))
    total = 0
    for _, size, path in sorted(found, reverse=True):
        total += size
        if total > LIMIT:
            path.unlink(missing_ok=True)


def current(kept):
    """Whether a kept result may be used in this build."""
    return kept is not None and (not RUN or kept["run"] == RUN)


def differs(name, kept, data):
    if kept is None or kept["data"] == data:
        return
    # Some objects are written differently every time although they hold the same
    if described(pickle.loads(kept["data"]), set()) != described(pickle.loads(data), set()):
        print(f"✗ {name}: the kept result was not the same as the new one, although nothing it is made from changed. Look for something that changes with every build, such as an order or a random number", flush=True)


@contextlib.contextmanager
def alone(key):
    """Let one process at a time calculate a result. The parts run side by side and often need the same one, so the others wait and use it. The lock ends with the process, also when it is stopped."""
    try:
        STORE.mkdir(parents=True, exist_ok=True)
        lock = open(STORE / f"{key}.lock", "w")
    except OSError:  # such as a full disk. Then each process calculates its own
        yield
        return
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def kept(name, inputs, function):
    """The result of a slow calculation of the tools. inputs: everything besides the tools that decides it."""
    key = lambda: digest(repr(["kept", name, described(inputs, set()), {p: s for p, (s, _) in snapshot(None).items()}, conditions()]).encode())
    before = key()
    with alone(before):
        if current(old := load(before)):
            print(f"{name}: reused", flush=True)
            return pickle.loads(old["data"])
        data = pickle.dumps(function(), 5)
        differs(name, old, data)
        if key() == before:
            save(before, data, {})
            sweep()
    print(f"{name}: rebuilt", flush=True)
    return pickle.loads(data)


class Part:
    """One part to make: what decides its result, and the kept result if it may be used."""

    def __init__(self, name, function, args, files):
        self.name, self.job = name, pickle.dumps((function, args), 5)
        seen = set()
        given = described((function, args), seen)
        self.code = Code(seen)
        self.why = set(self.code.unsure)
        contents = {p: s for p, (s, _) in files.items()}
        self.key = digest(repr(["part", given, self.code.text(), sorted(self.code.values.items()), sorted(self.code.settings.items()), contents, conditions()]).encode())
        self.old = None if self.why else load(self.key)

    def finish(self, made, files, build):
        """Keep a new result, unless something changed while it was made."""
        differs(self.name, self.old, made["data"])
        self.why |= set(made["started"])
        values, new = self.code.values, made["values"]
        if changed := sorted(k for k in values.keys() | new.keys() if values.get(k) != new.get(k)):
            self.why.add(f"{', '.join(changed)} did not have the same value in the new process. Pass what changes after the import as an argument")
        reads = {p: s for p, s in made["reads"].items() if os.path.realpath(p) not in files}
        if made["code"] != self.code.text() or snapshot(build) != files or any(state(p) != s for p, s in reads.items()):
            self.why.add("something it is made from changed while it was made")
        if not self.why:
            save(self.key, made["data"], reads)


def make(parts):
    """Make the parts, or use the kept results. parts: {name: (function, *arguments)}. Returns {name: result} in the same order."""
    build = {os.path.dirname(os.path.realpath(sys.modules[f.__module__].__file__)) for f, *_ in parts.values()}
    assert len(build) == 1, "the functions of the parts are in different folders"
    build = build.pop()
    files = snapshot(build)
    jobs = [Part(name, function, tuple(args), files) for name, (function, *args) in parts.items()]
    made = {p.name: p.old["data"] for p in jobs if current(p.old)}
    todo = [p for p in jobs if p.name not in made]
    failed = []
    if todo:
        with ProcessPoolExecutor(min(len(todo), os.cpu_count() or 1), multiprocessing.get_context("spawn"), initializer=follow, max_tasks_per_child=1) as pool:
            running = {pool.submit(work, p.job): p for p in todo}
            for job in as_completed(running):
                if job.exception():
                    failed.append(job)
                    continue
                part, result = running[job], job.result()
                part.finish(result, files, build)
                made[part.name] = result["data"]
    for part in jobs:
        print(f"{part.name}: " + ("failed" if part.name not in made else "rebuilt" if part in todo else "reused"), flush=True)
        for why in sorted(part.why):
            print(f"  not kept for the next build: {why}", flush=True)
    sweep()
    for job in failed:
        job.result()  # raises what stopped it
    return {name: pickle.loads(made[name]) for name in parts}
