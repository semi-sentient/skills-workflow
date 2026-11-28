#!/usr/bin/env python3
"""Deterministic test for the harness's fixture loader: each fixture file binds its own
suite's helpers.

A suite keeps its helpers beside its fixtures (`common.py`; `brief.py`, `phases.py` and
`plan.py` in some), and each `check.py` and `prompt.py` puts the suite directory on
`sys.path` and imports them by bare name. Most suites have a `common` and two have a
`brief`, and `sys.modules` holds one module per name, so in a process that loads two
suites the second got the first one's helper: an ImportError for a name the other
`common` lacks, or, for `brief`, the other suite's `compose` with no error at all.

Every `check.py` and `prompt.py` of every suite is loaded here through `Fixture.module`,
the loader `run.py` uses, with no model and no fixture repository:

1. One at a time, taking the suites in turn so that a load follows one from another
   suite. Each helper the file imports must be its own suite's file.
2. Two at once, with the overlap forced. For each helper name two suites share, one
   suite's file is stopped at its import of that helper while a second thread loads the
   other suite's file. The second load must wait for the first, and each must bind its
   own. Nothing is left to timing; `WAIT_S` only stops a broken test from hanging.
3. From a thread pool, as `run.py --jobs` does, every file several times over. Whether
   a loader fault shows here depends on how the threads fall, which is why pass 2
   exists; this pass is for breadth.

In all three, no function or module a file bound may come from another suite's
directory. A name that is neither (`PHASE`, `PLAN`) carries no trace of where it was
defined, so passes 2 and 3 compare it with the value pass 1 bound, when the helper was
known to be the suite's own. A constant from another suite that happens to be equal
would pass, and would change nothing; a name that cannot be compared by value either
fails pass 1, so that none goes unchecked.

The loader protects a load, not what runs after it. `check()` and `prompt()` are called
once the lock is released, when another suite's load may have replaced the helpers in
`sys.modules`, and that is safe only while no function imports a sibling helper when it
is called. Two things are therefore read from the source:

- No helper, `check.py` or `prompt.py` has an `import` of a sibling helper inside a
  function. An import made by calling `importlib` or `__import__` is not looked for.
- The files loaded here are exactly the ones the harness passes to `Fixture.module`.
  A call made through another name (`load = fixture.module`) is not seen.

    python3 evals/deterministic/test-suite-helpers.py      # exit 0 = all passed
"""

from __future__ import annotations

import ast
import builtins
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from pathlib import Path
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness import runner  # noqa: E402
from harness.runner import SUITES, Fixture, discover_fixtures  # noqa: E402

FILES = ("check.py", "prompt.py")  # held to the harness's own calls by `harness_loads`
HARNESS = [*sorted(Path(runner.__file__).parent.rglob("*.py")), SUITES.parent / "run.py"]
THREADS = 8
ROUNDS = 3
WAIT_S = 30

Job = tuple[Fixture, str]


def suite_dir(fx: Fixture) -> Path:
    return fx.root.parents[1]


def helpers_imported(fx: Fixture, filename: str) -> list[str]:
    """The suite's own helper modules that the file imports at top level."""
    names: list[str] = []
    for node in ast.parse((fx.root / filename).read_text("utf-8")).body:
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            names.append(node.module or "")
        elif isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
    return [n for n in dict.fromkeys(names) if (suite_dir(fx) / f"{n}.py").is_file()]


def names_from_helpers(fx: Fixture, filename: str) -> list[str]:
    """The names the file binds with a top-level `from <its suite's helper> import`."""
    names: list[str] = []
    for node in ast.parse((fx.root / filename).read_text("utf-8")).body:
        if (isinstance(node, ast.ImportFrom) and node.level == 0
                and (suite_dir(fx) / f"{node.module}.py").is_file()):
            names.extend(alias.asname or alias.name for alias in node.names)
    return names


def origin(value: object) -> Path | None:
    """The file a function or a module came from. Nothing else says where it was defined."""
    code = getattr(value, "__code__", None)
    file = code.co_filename if code else getattr(value, "__file__", None) if isinstance(value, ModuleType) else None
    return Path(file) if file else None


def foreign(fx: Fixture, mod: ModuleType) -> list[str]:
    """Functions and modules the loaded file holds that come from another suite."""
    out = []
    for name, value in vars(mod).items():
        file = origin(value)
        if file and SUITES in file.parents and suite_dir(fx) not in file.parents:
            out.append(f"`{name}` comes from {file.relative_to(SUITES)}")
    return out


def by_value(value: object) -> bool:
    """Whether `==` compares content, so that two loads of one helper give equal values."""
    if isinstance(value, (str, bytes, int, float, bool, type(None), re.Pattern)):
        return True
    if isinstance(value, (tuple, list, set, frozenset)):
        return all(map(by_value, value))
    if isinstance(value, dict):
        return all(by_value(k) and by_value(v) for k, v in value.items())
    return False


def constants(fx: Fixture, filename: str, mod: ModuleType) -> tuple[dict[str, object], list[str]]:
    """The names from helpers that `origin` cannot place, with their values. A fault for
    each one that cannot be compared by value either: it would go unchecked off pass 1."""
    values: dict[str, object] = {}
    faults: list[str] = []
    for name in names_from_helpers(fx, filename):
        value = getattr(mod, name)
        if origin(value):
            continue
        if by_value(value):
            values[name] = value
        else:
            faults.append(f"`{name}` ({type(value).__name__}) can be neither placed nor compared "
                          "by value: teach `origin` or `by_value` its kind")
    return values, faults


def load(fx: Fixture, filename: str, bound: dict[str, object] | None = None) -> tuple[ModuleType | None, list[str]]:
    """Load one fixture file. Returns the module and its faults: a load that raised,
    anything from another suite, and any name in `bound` that now has another value."""
    try:
        mod = fx.module(filename)
    except Exception as exc:
        return None, [f"{type(exc).__name__}: {exc}"]
    faults = foreign(fx, mod)
    faults += [f"`{name}` is not the value its own suite's helper gives it"
               for name, want in (bound or {}).items() if getattr(mod, name) != want]
    return mod, faults


def registry_faults(fx: Fixture, filename: str) -> tuple[list[str], int]:
    """Compare `sys.modules` with the suite's own helper files. Returns (faults, helpers
    compared). That is what the import just bound only while nothing else is loading."""
    faults = []
    helpers = helpers_imported(fx, filename)
    for helper in helpers:
        want = str(suite_dir(fx) / f"{helper}.py")
        got = getattr(sys.modules.get(helper), "__file__", None)
        if got != want:
            faults.append(f"`{helper}` is {got}, not the suite's own")
    return faults, len(helpers)


class Watched:
    """The loader's own lock, which also says when a thread found it held."""

    def __init__(self, lock, *found_held: threading.Event):
        self.lock = lock
        self.found_held = found_held

    def __enter__(self):
        if not self.lock.acquire(blocking=False):
            for event in self.found_held:
                event.set()
            self.lock.acquire()

    def __exit__(self, *exc):
        self.lock.release()


def stopped_at_import(first: Job, second: Job, helper: str, bound: dict) -> list[str]:
    """Load `first`, stop it at its import of `helper`, and load `second` from another
    thread meanwhile. `first` goes on once `second` has found the lock held, or has
    finished without it. Returns the faults of both, and how the overlap went wrong."""
    stopped, resume, waited = threading.Event(), threading.Event(), threading.Event()
    first_over = threading.Event()  # stopped, or ended without reaching the import
    faults: list[str] = []

    def run(job: Job, then: threading.Event) -> None:
        fx, name = job
        try:
            found = load(fx, name, bound[fx.root, name])[1]
        except Exception as exc:  # `load` reports a failed load; this is the test's own failure
            found = [f"{type(exc).__name__}: {exc}"]
        finally:
            then.set()
        faults.extend(f"{fx.suite}/{fx.name}/{name}: {f}" for f in found)

    a = threading.Thread(target=run, args=(first, first_over))
    b = threading.Thread(target=run, args=(second, resume))
    real_import = builtins.__import__

    def stopping_import(name, *args, **kwargs):
        if name == helper and threading.current_thread() is a and not stopped.is_set():
            stopped.set()
            first_over.set()
            if not resume.wait(WAIT_S):
                faults.append("the second load neither waited nor finished")
        return real_import(name, *args, **kwargs)

    lock = runner._LOAD_LOCK
    runner._LOAD_LOCK = Watched(lock, waited, resume)
    builtins.__import__ = stopping_import
    try:
        a.start()
        first_over.wait(WAIT_S)
        if not stopped.is_set():
            faults.append(f"the first load never reached its import of `{helper}`")
        b.start()
        a.join()
        b.join()
    finally:
        builtins.__import__ = real_import
        runner._LOAD_LOCK = lock
    if not waited.is_set():
        faults.append(f"{second[0].suite}'s load did not wait for {first[0].suite}'s")
    return faults


def shared_helpers(jobs: list[Job]) -> list[tuple[str, Job, Job]]:
    """Each helper name that two suites import, with a file from each of the two."""
    users: dict[str, dict[str, Job]] = {}
    for fx, name in jobs:
        for helper in helpers_imported(fx, name):
            users.setdefault(helper, {}).setdefault(fx.suite, (fx, name))
    return [(helper, *list(by_suite.values())[:2]) for helper, by_suite in users.items() if len(by_suite) > 1]


def call_time_imports(source: str, helpers: set[str]) -> list[str]:
    """The `import`s of a name in `helpers` that sit inside a function, by line."""
    out = []
    for fn in ast.walk(ast.parse(source)):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for node in ast.walk(fn):
            names = ([node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0
                     else [alias.name for alias in node.names] if isinstance(node, ast.Import) else [])
            out += [f"line {node.lineno}: `{n}`" for n in names if n.split(".")[0] in helpers]
    return list(dict.fromkeys(out))


def harness_loads() -> tuple[set[str], list[str]]:
    """The file names the harness passes to `Fixture.module`, and the calls that do not
    write one out."""
    named: set[str] = set()
    unnamed: list[str] = []
    for path in HARNESS:
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "module"):
                continue
            arg = node.args[0] if node.args else None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                named.add(arg.value)
            else:
                unnamed.append(f"{path.name}:{node.lineno}")
    return named, unnamed


def in_turn(jobs: list[Job]) -> list[Job]:
    """One file from each suite, then the next from each."""
    by_suite: dict[str, list[Job]] = {}
    for job in jobs:
        by_suite.setdefault(job[0].suite, []).append(job)
    return [job for row in zip_longest(*by_suite.values()) for job in row if job is not None]


def main() -> int:
    passed = failed = 0

    def check(name: str, ok: bool, evidence: object = "") -> None:
        nonlocal passed, failed
        if ok:
            passed += 1
            print(f"  ok   {name}")
        else:
            failed += 1
            print(f"  FAIL {name}\n       {evidence}")

    jobs = in_turn([(fx, name) for fx in discover_fixtures() for name in FILES
                    if (fx.root / name).is_file()])
    suites = list(dict.fromkeys(fx.suite for fx, _ in jobs))

    faults: dict[str, list[str]] = {s: [] for s in suites}
    verified = {s: 0 for s in suites}
    bound: dict[tuple[Path, str], dict[str, object]] = {}
    for fx, name in jobs:
        mod, found = load(fx, name)
        bound[fx.root, name] = {}
        if mod is not None:
            misbound, n = registry_faults(fx, name)
            bound[fx.root, name], unplaced = constants(fx, name, mod)
            verified[fx.suite] += n
            found += misbound + unplaced
        faults[fx.suite] += [f"{fx.name}/{name}: {f}" for f in found]
    for suite in suites:
        n = sum(1 for fx, _ in jobs if fx.suite == suite)
        check(f"{suite}: {n} fixture file(s) load and bind the suite's own helpers",
              not faults[suite], "\n       ".join(faults[suite]))
    # Guards the checks above against passing because nothing was looked at.
    unverified = [s for s in suites if any((SUITES / s).glob("*.py")) and not verified[s]]
    check("more than one suite was loaded, and every suite with helper modules had an import verified",
          len(suites) > 1 and not unverified, f"{len(suites)} suite(s); none verified for: {unverified}")

    # run.py calls Runner.run_one from a ThreadPoolExecutor, and run_one calls
    # Fixture.module, so one suite's file can start loading while another's is part-way.
    shared = shared_helpers(jobs)
    overlaps = [(helper, a, b) for helper, x, y in shared for a, b in ((x, y), (y, x))]
    forced = [f"`{helper}`, {a[0].suite} then {b[0].suite}: {f}"
              for helper, a, b in overlaps for f in stopped_at_import(a, b, helper, bound)]
    check(f"{len(overlaps)} load(s) stopped at the import of a helper another suite shares "
          f"({', '.join(helper for helper, _, _ in shared)}): the other suite's load waits, and both bind their own",
          bool(overlaps) and not forced, "\n       ".join(forced) or "no two suites share a helper name")

    # The same from a pool. A short switch interval makes the threads change over
    # inside a load, not between loads.
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        with ThreadPoolExecutor(max_workers=THREADS) as pool:
            results = list(pool.map(lambda job: load(*job, bound[job[0].root, job[1]])[1], jobs * ROUNDS))
    finally:
        sys.setswitchinterval(interval)
    threaded = [f"{fx.suite}/{fx.name}/{name}: {f}"
                for (fx, name), found in zip(jobs * ROUNDS, results) for f in found]
    check(f"{len(results)} loads from {THREADS} threads bind the suite's own helpers",
          not threaded, f"{len(threaded)} fault(s), the first five:\n       " + "\n       ".join(threaded[:5]))

    # What runs after a load is outside the loader's lock, so it is read, not run.
    late: list[str] = []
    read = 0
    for suite in suites:
        helpers = sorted((SUITES / suite).glob("*.py"))
        files = helpers + [fx.root / name for fx, name in jobs if fx.suite == suite]
        for path in files:
            found = call_time_imports(path.read_text("utf-8"), {h.stem for h in helpers})
            late += [f"{path.relative_to(SUITES)} {f}" for f in found]
        read += len(files)
    # The second half guards the first against a reader that has stopped seeing imports.
    seen = call_time_imports("def check(ctx, expect):\n    from common import grade\n", {"common"})
    check(f"none of {read} helper and fixture files imports a sibling helper inside a function",
          not late and bool(seen), "\n       ".join(late) or "the reader missed the import in its own sample")

    named, unnamed = harness_loads()
    check(f"the harness loads {sorted(named)} through Fixture.module, the files loaded here",
          named == set(FILES) and not unnamed,
          f"loaded here: {sorted(FILES)}; a call with no file name written out: {unnamed or 'none'}")

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
