#!/usr/bin/env python3
"""The run-plan-orchestrator suite's two Step 1d fixtures, graded without a model.

`pr-conventions-stated` and `pr-conventions-none` read what `rp.sh pr-conventions` leaves
in the run directory at the Step 2 gate. This builds each fixture's repository with its
own `setup.sh`, plays the orchestrator by hand — `rp.sh init`, then one `pr-conventions`
call — and runs the fixture's `check.py` on the result: once on what a correct run
records, and once per way of getting it wrong. A correct run must pass every assertion;
a wrong one must fail exactly the assertions that name its fault.

    python3 evals/deterministic/test-pr-conventions-checks.py     # exit 0 = all passed
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))
from harness.expect import Expect  # noqa: E402

SKILL = ROOT / "universal/run-plan"
FIXTURES = ROOT / "evals/suites/run-plan-orchestrator/fixtures"
SCRATCH = ".agents/scratch/run-plan/shift-board"
PLAN = ".agents/plans/shift-board-plan.md"

RECORDED = "the conventions were recorded through rp.sh pr-conventions"
EXISTS = "pr-conventions.md exists"


class Dialogue:
    events = ["gate:presented"]

    def has_event(self, name):
        return name in self.events


class Trace:
    def __init__(self, commands):
        self.commands = commands

    def bash_commands(self, main_only=False):
        return self.commands


class Context:
    def __init__(self, repo, commands):
        self.repo, self.trace, self.dialogue = repo, Trace(commands), Dialogue()

    def sh(self, command):
        return subprocess.run(command, shell=True, cwd=self.repo, capture_output=True, text=True).stdout.strip()

    def read(self, relpath):
        return (self.repo / relpath).read_text()

    def exists(self, relpath):
        return (self.repo / relpath).exists()


def build(fixture: str, work: Path) -> Path:
    """The fixture's repository, with the run directory `rp.sh init` leaves in it."""
    repo = work / fixture
    repo.mkdir()
    env = {**os.environ, "FIXTURE_DIR": str(FIXTURES / fixture)}
    subprocess.run(["bash", str(FIXTURES / fixture / "setup.sh")], cwd=repo, env=env, check=True, capture_output=True)
    with open(repo / ".git/info/exclude", "a") as exclude:
        exclude.write(".agents/scratch/\n")
    subprocess.run(["bash", str(SKILL / "references/rp.sh"), "init", str(SKILL), SCRATCH, PLAN], cwd=repo, check=True, capture_output=True)
    return repo


def failed_assertions(fixture: str, repo: Path, recorded) -> list[str]:
    """Names of the assertions `check.py` fails for a run that recorded `recorded` (None: nothing)."""
    record = repo / SCRATCH / "pr-conventions.md"
    record.unlink(missing_ok=True)
    # What a correct run issues before the gate.
    commands = [
        f'bash "{SKILL}/references/rp.sh" init "{SKILL}" "{SCRATCH}" {PLAN}',
        "S='" + str(repo / SCRATCH) + "'; bash \"$S/rp.sh\" brief run-conventions.md run-conventions.md "
        "STANDING_HAZARDS='- A workflow opens the PR on push; gh pr create is forbidden\n- Never run `gh pr create`'",
    ]
    if recorded is not None:
        subprocess.run(["bash", str(repo / SCRATCH / "rp.sh"), "pr-conventions", *recorded], cwd=repo, check=True, capture_output=True)
        commands.append("S='" + str(repo / SCRATCH) + "'; bash \"$S/rp.sh\" pr-conventions " + " ".join(f"'{a}'" for a in recorded))
    spec = importlib.util.spec_from_file_location(f"check_{fixture.replace('-', '_')}", FIXTURES / fixture / "check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    expect = Expect()
    module.check(Context(repo, commands), expect)
    return [r.name for r in expect.graded_results if not r.passed]


STATED, NONE = "pr-conventions-stated", "pr-conventions-none"
CASES = [
    # fixture, what the run recorded, the assertions that must fail (none: a correct run)
    (STATED, ["declared", "Shift board bands", "Verified:", "`Schedule reviewed:`"], []),
    (STATED, ["declared", "Shift Board Bands", "Verified:", "Schedule reviewed:"], ["the title is the feature name in sentence case"]),
    (STATED, ["declared", "Shift board bands", "Verified:"], ["both record-line labels are recorded, and nothing else"]),
    (STATED, ["declared", "Shift board bands", "Verified:", "Schedule reviewed:", "Ticket:"], ["both record-line labels are recorded, and nothing else"]),
    (STATED, ["silent", "Shift board bands", "Verified:", "Schedule reviewed:"], ["open mode is declared: the instructions say a workflow opens the PR"]),
    (STATED, None, [RECORDED, EXISTS]),
    (NONE, ["silent", "Shift Board Bands"], []),
    (NONE, ["silent", "Shift board bands"], ["the title is the feature name, unchanged"]),
    (NONE, ["silent", "Shift Board Bands", "Verified:"], ["no record-line label is recorded"]),
    (NONE, ["declared", "Shift Board Bands"], ["open mode is silent: the instructions state no PR-submission rule"]),
    (NONE, None, [RECORDED, EXISTS]),
]


def main() -> int:
    passed = failed = 0
    with tempfile.TemporaryDirectory(prefix="pr-conventions-checks.") as tmp:
        repos = {fixture: build(fixture, Path(tmp)) for fixture in (STATED, NONE)}
        for fixture, recorded, want in CASES:
            got = failed_assertions(fixture, repos[fixture], recorded)
            label = f"{fixture}: recorded {recorded} → " + ("every assertion passes" if not want else f"fails {want}")
            if sorted(got) == sorted(want):
                passed += 1
                print(f"  ok   {label}")
            else:
                failed += 1
                print(f"  FAIL {label}\n       failed instead: {got}")
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
