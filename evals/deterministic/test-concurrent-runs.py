#!/usr/bin/env python3
"""Deterministic test for what two runs at the same moment must not share:
the ablation flag while a prompt is composed, and the directory an arm's runs are built
in.

**The flag.** A prompt is composed with its own arm's value, whatever another run is
composing at that moment.

`run-plan-review` composes its prompt from the skill copy the arm materialised, and
refuses a copy in which it cannot find a section. An `--ablate` arm removes a section on
purpose, so `Runner.prompt_for` tells the composer when the arm is one, and the composer
then leaves the section out. `run.py --jobs` composes from worker threads, and with
`--ablate` and `--compare` a plain arm and an ablated arm compose in the same process.
The flag used to travel in `os.environ`, which the process has one of: whichever arm set
it last decided for both.

A real `run-plan-review` fixture is composed here through `Runner.prompt_for`, with no
model and no fixture repository, from a copy of `run-plan` whose Review brief template
has lost its `## Diff instruction` section to the code `--ablate` runs:

1. One at a time. The ablated arm's prompt composes, the plain arm's is refused on the
   same copy, and the process environment is the same during a composition as before it.
2. Two at once, in each order. Events hold both threads inside `prompt()`: the second
   has its flag set only after the first is inside, and neither leaves until the other
   has composed, so each composes while the other's flag is set. Nothing is left to
   timing; `WAIT_S` only stops a broken test from hanging. Each arm must get its own
   result.

**The directory.** `Runner.run_dir` places a run by its arm's label, and `run.py --jobs`
builds, deletes and grades those directories from worker threads. `run.py`'s own `main`
is called here with `--dry-run`, and must refuse a plan in which two arms come to one
directory, before anything would run.

    python3 evals/deterministic/test-concurrent-runs.py      # exit 0 = all passed
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import threading
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run as run_py  # noqa: E402
from harness.runner import Arm, Fixture, Runner, discover_fixtures  # noqa: E402

SUITE, FIXTURE = "run-plan-review", "bands-clean"
SECTION = "Diff instruction"
ABLATION = [("references/briefs/brief-review.md", rf"(?m)^## {SECTION}$.*?(?=^## |\Z)")]
WAIT_S = 30


class Held(Fixture):
    """The fixture, with `prompt()` held open so a test can place two compositions in time.

    `before` runs ahead of the load, so ahead of the runner setting the flag; `entering`
    inside `prompt()`, once the flag is set; `leaving` when the composer has returned or
    raised, before the runner sees it.
    """

    before = entering = leaving = staticmethod(lambda: None)

    def module(self, filename: str):
        self.before()
        mod = super().module(filename)
        compose = mod.prompt

        def prompt(skill_dir, repo):
            self.entering()
            try:
                return compose(skill_dir, repo)
            finally:
                self.leaving()

        mod.prompt = prompt
        return mod


def composed(runner: Runner, fx: Fixture, repo: Path, arm: Arm) -> str:
    """`composed`, or `refused: <why>` when the composer would not build the prompt."""
    try:
        runner.prompt_for(fx, repo, arm)
    except RuntimeError as exc:
        return f"refused: {exc}"
    return "composed"


def skill_copy(fx: Fixture, repo: Path, arm: Arm) -> Path:
    arm.materialise(fx.skill, repo / ".claude" / "skills" / fx.skill)
    return repo


def at_once(runner: Runner, fx: Fixture, repos: tuple[Path, Path], first: Arm, second: Arm) -> tuple[str, str, list[str]]:
    """Compose for both arms with each inside `prompt()` while the other's flag is set.

    Returns each arm's result and the waits that timed out (none, when the overlap held).
    """
    first_in, second_in = threading.Event(), threading.Event()
    done = threading.Event(), threading.Event()
    late: list[str] = []

    def wait(event: threading.Event, what: str) -> None:
        if not event.wait(WAIT_S):
            late.append(what)

    a, b = (Held(fx.suite, fx.name, fx.root, fx.meta) for _ in range(2))
    a.entering = lambda: (first_in.set(), wait(second_in, "the second arm never entered prompt()"))
    a.leaving = lambda: (done[0].set(), wait(done[1], "the second arm never composed"))
    b.before = lambda: wait(first_in, "the first arm never entered prompt()")
    b.entering = second_in.set
    b.leaving = lambda: (done[1].set(), wait(done[0], "the first arm never composed"))

    results = ["not run", "not run"]

    def run(i: int, held: Held, arm: Arm) -> None:
        try:
            results[i] = composed(runner, held, repos[i], arm)
        except Exception as exc:  # anything but a refusal is the test's own failure
            results[i] = f"{type(exc).__name__}: {exc}"

    threads = [threading.Thread(target=run, args=(0, a, first)), threading.Thread(target=run, args=(1, b, second))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results[0], results[1], late


def dry_run(*arms: str) -> tuple[int, str, str]:
    """`run.py commit --dry-run` with these arm options, called in this process. Returns
    (exit status, stdout, stderr). Nothing can run: constructing a `Runner` raises."""

    def no_runner(*args, **kwargs):
        raise AssertionError("run.py went past --dry-run")

    out, err = io.StringIO(), io.StringIO()
    keep = sys.argv, run_py.check_prereqs, run_py.Runner
    # --yes: were --dry-run ever ignored, main() would go to the Runner above, not to a prompt.
    sys.argv = ["run.py", "commit", "--dry-run", "--yes", *arms]
    run_py.check_prereqs, run_py.Runner = (lambda: []), no_runner  # `claude` need not be installed
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = run_py.main()
    finally:
        sys.argv, run_py.check_prereqs, run_py.Runner = keep
    return status, out.getvalue(), err.getvalue()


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

    (fx,) = discover_fixtures(SUITE, [FIXTURE])
    plain, ablated = Arm("worktree"), Arm("worktree", ABLATION)
    refusal = f"refused: brief-review.md has no section {SECTION!r}"

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        runner = Runner(workdir=work)
        whole = skill_copy(fx, work / "whole", plain)
        cut = skill_copy(fx, work / "cut", ablated)
        cut_too = skill_copy(fx, work / "cut-too", ablated)

        # The control: the fixture composes from the skill as it is, so the refusal
        # below is the missing section's doing.
        got = composed(runner, fx, whole, plain)
        check("a plain arm composes from an unablated skill copy", got == "composed", got)

        held = Held(fx.suite, fx.name, fx.root, fx.meta)
        environment = dict(os.environ)
        during: list[dict] = []
        held.entering = lambda: during.append(dict(os.environ))
        got = composed(runner, held, cut, ablated)
        check(f"an ablated arm composes from a copy without `## {SECTION}`", got == "composed", got)
        changed = sorted(k for k in environment.keys() | (during[0].keys() if during else set())
                         if not during or environment.get(k) != during[0].get(k))
        check("the process environment is the same while an ablated arm composes",
              bool(during) and not changed, f"changed or unseen: {changed or 'prompt() was never entered'}")
        got = composed(runner, fx, cut, plain)
        check("a plain arm is refused on that same copy, naming the section", got == refusal, got)

        for first, second, order in ((ablated, plain, "the ablated arm's flag set first"),
                                     (plain, ablated, "the plain arm's flag set first")):
            one, two, late = at_once(runner, fx, (cut, cut_too), first, second)
            got = {first.label: one, second.label: two}
            want = {ablated.label: "composed", plain.label: refusal}
            check(f"composing at once, {order}: each arm gets its own result",
                  got == want and not late,
                  "; ".join(f"{label}: {result}" for label, result in got.items())
                  + (f"; the overlap did not hold: {late}" if late else ""))

        # Each plan: run.py's arm options, then the labels of the arms they make. The
        # labels are held to `run_dir` itself, so a plan cannot be filed under the wrong
        # list. Directories are compared without case, as the default macOS volume does.
        (work / "a" / "skills").mkdir(parents=True)
        (work / "b" / "skills").mkdir(parents=True)
        ablate = ("--ablate", "SKILL.md:x")
        one_directory = [
            (("--compare", "HEAD", "--compare", "HEAD"), ("HEAD", "HEAD")),
            (("--compare", "HEAD~1", "--compare", "HEAD-1"), ("HEAD~1", "HEAD-1")),
            (("--arm", "feature/x", "--compare", "feature-x"), ("feature/x", "feature-x")),
            (("--arm", f"path:{work}/a/skills", "--compare", f"path:{work}/b/skills"), ("path:skills", "path:skills")),
            (("--arm", "HEAD", *ablate, "--compare", "HEAD-ablated"), ("HEAD-ablated", "HEAD-ablated")),
            (("--compare", "HEAD", "--compare", "head"), ("HEAD", "head")),
        ]
        own_directories = [
            (("--compare", "HEAD"), ("HEAD", "worktree")),
            (("--compare", "HEAD", "--compare", "HEAD~1"), ("HEAD", "HEAD~1", "worktree")),
            (("--arm", "worktree", "--compare", "worktree", *ablate), ("worktree", "worktree-ablated")),
            (("--arm", f"path:{work}/a/skills", "--compare", f"path:{work}/b"), ("path:skills", "path:b")),
            # A --compare equal to --arm, with no ablation, is dropped: one arm, not two in one place.
            (("--compare", "worktree"), ("worktree",)),
            (("--arm", "HEAD", "--compare", "HEAD"), ("HEAD",)),
        ]

        def directories(labels: tuple[str, ...]) -> list[str]:
            return [str(runner.run_dir(fx, label, 1)).casefold() for label in labels]

        wrong = []
        for options, labels in one_directory:
            status, out, err = dry_run(*options)
            refs = [o for o in options if not o.startswith("--") and o != ablate[1]]
            if len(set(directories(labels))) != 1:
                wrong.append(f"{' '.join(options)}: the test's own plan does not share a directory")
            # Each ref quoted as often as it was given: the directory's name is quoted
            # with a trailing slash, so it cannot stand in for an arm that went unnamed.
            elif (status != 1 or "nothing executed" in out
                  or any(err.count(repr(ref)) < refs.count(ref) for ref in refs)):
                wrong.append(f"{' '.join(options)}: exit {status}, stderr {err.strip()[:120]!r}")
        check(f"run.py refuses {len(one_directory)} plans in which two arms would be built in one directory, naming both",
              not wrong, "\n       ".join(wrong))

        wrong = []
        for options, labels in own_directories:
            status, out, err = dry_run(*options)
            if any(a == b for a, b in combinations(directories(labels), 2)):
                wrong.append(f"{' '.join(options)}: the test's own plan shares a directory")
            elif status != 0 or "nothing executed" not in out:
                wrong.append(f"{' '.join(options)}: exit {status}, stderr {err.strip()[:120]!r}")
        check(f"run.py accepts {len(own_directories)} plans whose arms each have a directory of their own",
              not wrong, "\n       ".join(wrong))

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
