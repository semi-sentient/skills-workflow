#!/usr/bin/env python3
"""Deterministic test for `run.py --effort`.

The CLI takes `--effort <level>`, and before it the harness had no way to pass one: every
recorded run took whatever level the CLI resolved. `--effort` pins the level for every
session under test, as `--model` pins the model, and the level is written beside the
model in each outcome, in the `--json` result and in the baseline record.

Nothing here starts a session. Where a case reads the command a session would be started
with, `subprocess.run` is replaced while the harness builds it; where one calls
`run.py`, `Runner` is replaced, so nothing gets as far as a session:

1. `Runner.invoke` passes `--effort <level>` when a level is set, on a first call and on
   a resumed one. With none set, the command is the same one less those two words.
2. A dialogue is driven through `run_dialogue` by a runner that has a level: every call
   to the session under test carries it, and the simulated engineer's never does.
3. An outcome carries the level from the moment a run starts, so a run that fails in
   setup still says what it was launched with. `to_dict`, which is what the `--json`
   result and `.claude/outcome.json` hold, and `Report.baseline` have it.
   The same case holds the rest of the command: every session, the simulated engineer's
   included, passes `--strict-mcp-config`, so no MCP server of the account or the machine
   is loaded, and a fixture's `append_system_prompt` reaches the session under test only.
4. `run.py` takes the CLI's five level names and no other, prints the level and the
   model in its plan, the model being the one `Runner` starts a session with, and
   refuses `--effort` while
   `CLAUDE_CODE_EFFORT_LEVEL` is set: the CLI puts that variable above the flag, and
   `run.py` hands its environment to every session, so the level recorded would not be
   the level run. Past its plan, it hands `Runner` the level and the model it printed.

    python3 evals/deterministic/test-effort-flag.py      # exit 0 = all passed
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run as run_py  # noqa: E402
from harness import dialogue, runner as runner_mod  # noqa: E402
from harness.expect import Result  # noqa: E402
from harness.report import Report  # noqa: E402
from harness.runner import Arm, Fixture, RunOutcome, Runner  # noqa: E402

ENV = "CLAUDE_CODE_EFFORT_LEVEL"
MODEL_ENV = "SKILLS_EVAL_MODEL"
SIM_REPLY = json.dumps({"reply": "Understood, thanks.", "events": [], "done": True})


def commands(module, call) -> list[list[str]]:
    """Every command `call` would have run, each answered with a session result whose text
    is a simulated user's closing reply, so that a dialogue driven through it ends.
    `module.subprocess` is the one `subprocess` module, so the replacement holds for the
    whole process: the runner's calls and the simulator's are both seen."""
    seen: list[list[str]] = []

    def fake(cmd, **kwargs):
        seen.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"result": SIM_REPLY, "session_id": "s"}), stderr="")

    keep = module.subprocess.run
    module.subprocess.run = fake
    try:
        call()
    finally:
        module.subprocess.run = keep
    return seen


def option(cmd: list[str], name: str) -> str | None:
    """The word after an option in a command; None when the option is not there."""
    return cmd[cmd.index(name) + 1] if name in cmd else None


@contextlib.contextmanager
def environment(env: dict | None = None):
    """The process environment without the two variables the harness reads, plus `env`,
    so that no case depends on what the caller has set."""
    keep = dict(os.environ)
    for name in (ENV, MODEL_ENV):
        os.environ.pop(name, None)
    os.environ.update(env or {})
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(keep)


class PastThePlan(Exception):
    """Raised in place of constructing a `Runner`, with what `run.py` handed it."""


def run_py_main(*args: str, env: dict | None = None) -> tuple[int, str, str]:
    """`run.py commit <args>` called in this process: (exit status, stdout, stderr).
    Nothing can run: constructing a `Runner` raises `PastThePlan`."""

    def no_runner(*positional, **named):
        raise PastThePlan(named)

    out, err = io.StringIO(), io.StringIO()
    keep = sys.argv, run_py.check_prereqs, run_py.Runner
    sys.argv = ["run.py", "commit", "--yes", *args]
    run_py.check_prereqs, run_py.Runner = (lambda: []), no_runner
    try:
        with environment(env), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                status = run_py.main()
            except SystemExit as exc:  # argparse refuses an unknown level this way
                status = exc.code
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

    def attempt(name: str, thunk) -> None:
        """One case whose thunk returns (ok, evidence); one that raises fails that case only."""
        try:
            ok, evidence = thunk()
        except Exception as exc:  # noqa: BLE001 — an option the harness lacks is a failed case
            ok, evidence = False, f"{type(exc).__name__}: {exc}"
        check(name, ok, evidence)

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)

        print("the session under test")

        def invoked(effort, resume=None):
            runner = Runner(workdir=work / "runs", model="claude-opus-5-5", effort=effort)
            (cmd,) = commands(runner_mod, lambda: runner.invoke("hello", work, 5, resume=resume))
            return cmd

        attempt("with a level set, the session's command carries `--effort <level>` beside `--model`",
                lambda: ((cmd := invoked("medium")) and option(cmd, "--effort") == "medium" and option(cmd, "--model") == "claude-opus-5-5", cmd[3:]))
        attempt("…and so does a resumed one, which is every later turn of a dialogue",
                lambda: ((cmd := invoked("xhigh", resume="abc")) and option(cmd, "--effort") == "xhigh" and option(cmd, "--resume") == "abc", cmd[3:]))
        attempt("with no level set, the command is the same one less `--effort <level>`: nothing else differs",
                lambda: ((cmd := invoked(None)) == [w for w in invoked("medium") if w not in ("--effort", "medium")] and "--effort" not in cmd, cmd[3:]))
        before = ["claude", "-p", "hello", "--output-format", "json", "--setting-sources", "project", "--strict-mcp-config", "--permission-mode", "bypassPermissions",
                  "--disallowedTools", "WebSearch", "WebFetch", "Artifact", "--model", "claude-opus-5-5"]
        attempt("…and is word for word the command the harness runs without it", lambda: ((cmd := invoked(None)) == before, cmd))

        print("a dialogue")
        talk = work / "dialogue"
        talk.mkdir()
        (talk / "persona.md").write_text("# Who you are\n\nAn engineer.", "utf-8")

        def talked():
            runner = Runner(workdir=work / "runs", effort="high")
            repo = work / "talk-repo"
            (repo / ".claude").mkdir(parents=True, exist_ok=True)
            seen = commands(runner_mod, lambda: dialogue.run_dialogue(runner, Fixture("suite", "dialogue", talk, {"max_turns": 2}), repo, "/skill"))
            tested = [cmd for cmd in seen if "--system-prompt" not in cmd]
            simulated = [cmd for cmd in seen if "--system-prompt" in cmd]
            ok = (len(tested) >= 2 and bool(simulated) and all(option(cmd, "--effort") == "high" for cmd in tested)
                  and any("--resume" in cmd for cmd in tested) and not any("--effort" in cmd for cmd in simulated))
            return ok, [("simulator" if cmd in simulated else "session", option(cmd, "--effort"), "--resume" in cmd) for cmd in seen]

        attempt("every call to the session under test carries the level, the resumed ones too, and the simulated engineer's never does", talked)

        print("what a session is started with besides the level")
        NOTICE = "This session is non-interactive."

        def surroundings(meta):
            runner = Runner(workdir=work / "runs")
            repo = work / "talk-repo"
            seen = commands(runner_mod, lambda: dialogue.run_dialogue(runner, Fixture("suite", "dialogue", talk, {"max_turns": 2, **meta}), repo, "/skill"))
            return [cmd for cmd in seen if "--system-prompt" not in cmd], [cmd for cmd in seen if "--system-prompt" in cmd]

        def no_mcp():
            tested, simulated = surroundings({})
            return (len(tested) >= 2 and bool(simulated) and any("--resume" in cmd for cmd in tested)
                    and all("--strict-mcp-config" in cmd and not any(word.startswith("--mcp-config") for word in cmd) for cmd in tested + simulated),
                    [cmd[3:] for cmd in tested + simulated if "--strict-mcp-config" not in cmd])

        attempt("no session loads an MCP server: the one under test and the simulated engineer both pass `--strict-mcp-config` and no `--mcp-config`", no_mcp)

        def appended():
            tested, simulated = surroundings({"append_system_prompt": NOTICE})
            return (len(tested) >= 2 and any("--resume" in cmd for cmd in tested) and bool(simulated)
                    and all(option(cmd, "--append-system-prompt") == NOTICE for cmd in tested)
                    and not any("--append-system-prompt" in cmd for cmd in simulated), [option(cmd, "--append-system-prompt") for cmd in tested])

        attempt("a fixture's `append_system_prompt` reaches every call to the session under test, the resumed ones too, and never the simulated engineer", appended)
        attempt("…and a fixture without one adds no `--append-system-prompt`",
                lambda: ((got := surroundings({}))[0] and not any("--append-system-prompt" in cmd for cmd in got[0] + got[1]), None))

        bare = work / "single"
        bare.mkdir()

        def single_call(meta):
            fx1 = Fixture("suite", "single", bare, {"skill": "commit", **meta})
            seen = commands(runner_mod, lambda: Runner(workdir=work / "runs").run_one(fx1, Arm("worktree"), 1))
            return [cmd for cmd in seen if cmd[:2] == ["claude", "-p"]]

        attempt("…and a single-call fixture's reaches its one session through `run_one`",
                lambda: (len(got := single_call({"append_system_prompt": NOTICE})) == 1 and option(got[0], "--append-system-prompt") == NOTICE, [cmd[3:] for cmd in got]))
        attempt("…and a key left out, or set to null, adds nothing there either",
                lambda: (all(len(got := single_call(meta)) == 1 and "--append-system-prompt" not in got[0] for meta in ({}, {"append_system_prompt": None})), None))

        print("the record")
        broken = work / "fixture"
        broken.mkdir()
        (broken / "setup.sh").write_text("echo 'no such state' >&2\nexit 3\n", "utf-8")
        fx = Fixture("suite", "fixture", broken, {})

        def from_setup(effort):
            outcome = Runner(workdir=work / "runs", effort=effort).run_one(fx, Arm("worktree"), 1)
            return outcome.error.startswith("setup:"), outcome.effort, outcome.to_dict().get("effort")

        attempt("an outcome carries the level its run was launched with, though the run failed in setup",
                lambda: ((got := from_setup("high")) == (True, "high", "high"), got))
        attempt("…and an empty level when none was passed", lambda: ((got := from_setup(None)) == (True, "", ""), got))

        def recorded(effort):
            outcome = RunOutcome(fx, "worktree", 1, repo=work, model="claude-opus-5-5", effort=effort)
            outcome.results = [Result("an assertion", True)]
            return Report([outcome]).baseline({"worktree": "worktree (clean)"}, 1)

        attempt("the baseline record holds the level beside the model, by arm",
                lambda: ((got := recorded("medium")).get("effort") == {"worktree": ["medium"]} and got["models"] == {"worktree": ["claude-opus-5-5"]}
                         and list(got).index("effort") == list(got).index("models") + 1, {k: got.get(k) for k in ("models", "effort")}))
        attempt("…and `not passed` when none was, which claims nothing about the level the CLI then took",
                lambda: ((got := recorded("").get("effort")) == {"worktree": ["not passed"]}, got))

        print("run.py")
        status, out, err = run_py_main("--dry-run", "--effort", "medium", "--model", "claude-opus-5-5")
        check("`--dry-run --effort medium` prints the level in the plan, beside the model",
              status == 0 and "effort medium" in out and "model claude-opus-5-5" in out and "nothing executed" in out,
              f"exit {status}; {out.strip().splitlines()[-4:]} {err.strip()[:200]}")
        status, out, err = run_py_main("--dry-run")
        check("…and with neither passed, says that each is left to the CLI",
              status == 0 and "model: left to the CLI, effort: left to the CLI" in out, f"exit {status}; {out.strip().splitlines()[:4]}")
        status, out, err = run_py_main("--dry-run", env={MODEL_ENV: "claude-sonnet-5-5"})
        with environment({MODEL_ENV: "claude-sonnet-5-5"}):
            started_with = Runner(workdir=work / "runs").model
        check(f"the plan names the model {MODEL_ENV} sets, which is the one `Runner` starts every session with",
              status == 0 and "model claude-sonnet-5-5" in out and started_with == "claude-sonnet-5-5",
              f"exit {status}; Runner's model {started_with!r}; {out.strip().splitlines()[:4]}")
        accepted = {level: run_py_main("--dry-run", "--effort", level)[0] for level in ("low", "medium", "high", "xhigh", "max")}
        check("each of the CLI's five level names is taken, and they are all the names `run.py` has",
              set(accepted.values()) == {0} and tuple(accepted) == run_py.EFFORT_LEVELS, f"{accepted}; {run_py.EFFORT_LEVELS}")

        def handed():
            try:
                run_py_main("--effort", "medium", env={MODEL_ENV: "claude-sonnet-5-5"})
            except PastThePlan as stopped:
                (named,) = stopped.args
                return (named.get("effort"), named.get("model")) == ("medium", "claude-sonnet-5-5"), named
            return False, "run.py never constructed a Runner"

        attempt("past its plan, `run.py` hands `Runner` the level and the model the plan named", handed)
        status, out, err = run_py_main("--dry-run", "--effort", "extreme")
        check("a level the CLI does not have is refused before anything runs", status == 2 and "extreme" in err, f"exit {status}; {err.strip()[-200:]}")
        status, out, err = run_py_main("--dry-run", "--effort", "medium", env={ENV: "high"})
        check(f"`--effort` is refused while {ENV} is set, which the CLI puts above the flag",
              status == 1 and ENV in err and "nothing executed" not in out, f"exit {status}; {err.strip()[:200]}")
        status, out, err = run_py_main("--dry-run", env={ENV: "high"})
        check("…and without `--effort` the variable is the caller's own business", status == 0 and "nothing executed" in out, f"exit {status}; {err.strip()[:200]}")

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
