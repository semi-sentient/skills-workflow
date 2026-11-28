#!/usr/bin/env python3
"""Deterministic tests for evals/harness/context_tally.py's reference-load count.

A synthetic main-agent transcript reproduces the command shapes live runs used to read
run-plan's references, including the three the 2026-09-27 tally missed:
a path held in a shell variable and sliced with `sed -n "$n,$((n+45))p" $F`, a combined
`cat a.md b.md`, a heredoc that names a reference without reading it, and the
`rp.sh section` reader that replaces the hand-written slices — called directly or, as the
2026-10-17 run did, through a shell wrapper. Then the helper called through a variable that
holds the script's path (`R="$S/rp.sh"; bash "$R" stage`), which the orchestrator fixtures'
checks read through `Trace`, and the other readings those checks share: the line that opens
a heredoc is shell and its body is not, an inline lookup has no brief file, a brief filled in
the same call as `rp.sh add-criterion` counts as composed after it only past the add, and a
helper call chained on a heredoc's opening line leaves the command plain shell.

    ./evals/deterministic/test-context-tally.py      # exit 0 = all passed
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from context_tally import brief_kind, spell_out_rp, tally  # noqa: E402
from harness.runner import discover_fixtures  # noqa: E402
from harness.trace import Trace, strip_heredocs  # noqa: E402

REFERENCES_DIR = Path(__file__).resolve().parents[2] / "universal" / "run-plan" / "references"

REF = ".agents/skills/run-plan/references"
CALLS = [
    # (tool, input, result chars)
    ("Read", {"file_path": f"/repo/{REF}/ledger.md"}, 1000),
    ("Bash", {"command": f"git status --porcelain; cat {REF}/working-tree.md"}, 2000),
    # 2026-09-27 rec 336: the path is a variable, the range is shell arithmetic.
    ("Bash", {"command": f'F={REF}/fix-cycles.md && grep -n "^## " $F; n=$(grep -n "^## Composing" $F | cut -d: -f1); sed -n "$n,$((n+45))p" $F'}, 13495),
    # rec 855: the slice start is a variable too.
    ("Bash", {"command": f'F={REF}/agent-operations.md && n=$(grep -n "Scoped Re-review Exceptions" $F | head -1 | cut -d: -f1) && sed -n "$n,$((n+40))p" "$F"'}, 3929),
    # rec 865: an rp.sh call first, then the read through ${F}.
    ("Bash", {"command": f'bash s/rp.sh ledger 5 Code 1 1 1; F="{REF}/agent-operations.md" && sed -n "1,30p" ${{F}}'}, 5793),
    # 2026-09-25 rec 50: one result for two files.
    ("Bash", {"command": f"cat {REF}/branch-and-resume.md {REF}/human-gate.md"}, 24000),
    # The helper's section reader is a read of the file it names.
    ("Bash", {"command": "bash s/rp.sh section fix-cycles.md 'Corrective-pass budget'"}, 4000),
    # Not a read: a heredoc that names a reference.
    ("Bash", {"command": f"cat > s/tree-state.md <<'EOF'\nkeep-dirty: {REF}/completion-templates.md\nEOF"}, 0),
]


# The 2026-10-17 run called the helper through a wrapper; a bare name that wraps something
# else is not a read.
WRAPPED = [
    ("Bash", {"command": "S=s && R() { bash \"${S}/rp.sh\" \"$@\"; } && R ledger 8 Code n/a n/a n/a && R section fix-cycles.md 'Corrective-pass budget'"}, 3000),
    ("Bash", {"command": "R=\"bash s/rp.sh\"; ${R} section human-gate.md 'Debug route'"}, 2000),
    ("Bash", {"command": "function rp { bash s/rp.sh \"$@\"; }; GH_TOKEN=$(gh auth token) rp section ledger.md 'Fields'"}, 1000),
    ("Bash", {"command": "R='bash s/rp.sh'; $R section agent-operations.md 'Scoped Re-review Exceptions'"}, 1500),
    ("Bash", {"command": "R() { echo \"$@\"; }; R section working-tree.md 'Step 1'"}, 500),
    # An env prefix on a direct call binds no wrapper, and a variable is not called by its bare name.
    ("Bash", {"command": "N=3 bash s/rp.sh extract && R=\"bash s/rp.sh\"; echo $N section completion-templates.md x; R section completion-templates.md y"}, 400),
]


def transcript(path: Path, calls: list = CALLS) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for i, (tool, inp, n) in enumerate(calls):
            tid = f"t{i}"
            fh.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": tool, "input": inp}]}}) + "\n")
            fh.write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "x" * n}]}}) + "\n")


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

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.jsonl"
        transcript(p)
        loads = tally(p)["reference_loads"]
    by = {r["file"]: (r["loads"], r["chars"]) for r in loads["by_file"]}

    check("a Read and a cat of a literal path count", by.get("ledger.md") == (1, 1000) and by.get("working-tree.md") == (1, 2000), by)
    check("a sed slice of a variable-held path and an rp.sh section call both count (rec 336 form)", by.get("fix-cycles.md") == (2, 13495 + 4000), by)
    check("$F, \"$F\" and ${F} all resolve (rec 855 and 865 forms)", by.get("agent-operations.md") == (2, 3929 + 5793), by)
    b, h = (REFERENCES_DIR / "branch-and-resume.md").stat().st_size, (REFERENCES_DIR / "human-gate.md").stat().st_size
    want_b = round(24000 * b / (b + h))
    check("a combined cat splits its result by each file's size on disk",
          by.get("branch-and-resume.md") == (1, want_b) and by.get("human-gate.md") == (1, round(24000 * h / (b + h))), by)
    check("a heredoc naming a reference is not a read", "completion-templates.md" not in by, by)
    check("eight loads in all", loads["count"] == 8, loads)
    check("totals add up", loads["total_chars"] == sum(c for _, c in by.values()), loads)

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "w.jsonl"
        transcript(p, WRAPPED)
        wrapped = tally(p)["reference_loads"]
    wby = {r["file"]: (r["loads"], r["chars"]) for r in wrapped["by_file"]}
    check("section reads through a function (body using ${S}), $VAR, ${VAR} or `function name` wrapper count (2026-10-17 run)",
          wby.get("fix-cycles.md") == (1, 3000) and wby.get("human-gate.md") == (1, 2000) and wby.get("ledger.md") == (1, 1000)
          and wby.get("agent-operations.md") == (1, 1500), wby)
    check("a function that does not wrap rp.sh, an env-prefixed direct call, and a variable's bare name are not reads",
          "working-tree.md" not in wby and "completion-templates.md" not in wby, wby)
    check("an rp.sh brief through a wrapper is a template brief",
          brief_kind("R() { bash s/rp.sh \"$@\"; } && R brief brief-code.md out.md X=1") == "template")

    # The Step 5 stretch starts at the last commit; a fast-path commit is `rp.sh commit`,
    # called directly or through a wrapper (review F7).
    for label, cmd in (("directly", "bash s/rp.sh commit 2"), ("through a wrapper", "R() { bash s/rp.sh \"$@\"; }; R commit 2"),
                       ("through a variable holding the script's path", "S=s; R=\"$S/rp.sh\"; bash \"$R\" commit 2")):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.jsonl"
            with p.open("w", encoding="utf-8") as fh:
                for i, (c, ctx) in enumerate((("git status", 1000), (cmd, 5000), ("echo done", 9000))):
                    fh.write(json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": ctx}, "content": [{"type": "tool_use", "id": f"c{i}", "name": "Bash", "input": {"command": c}}]}}) + "\n")
                    fh.write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"c{i}", "content": "x"}]}}) + "\n")
            stretch = tally(p)["step5_stretch_tokens"]
        check(f"an rp.sh commit called {label} starts the Step 5 stretch", stretch == 4000, stretch)

    # A variable holding the script's path, quoted where it is called: a run of 2026-11-28 made
    # every helper call that way, and five assertions of a correct run failed for not seeing them.
    used_rx = re.compile(r"rp\.sh['\"]?\s+([a-z-]+)")  # the reading the orchestrator fixtures' checks share
    samples = (
        ('S=s; R="$S/rp.sh"; bash "$R" stage && bash "$R" tick 1 1 2', {"stage", "tick"}),
        ("R=s/rp.sh; bash $R review-path 1", {"review-path"}),
        ("R='s/rp.sh' && bash \"${R}\" ledger 1 Code 1 2 3; EV=$(bash \"$R\" review-path 1)", {"ledger", "review-path"}),
        ("S=s\nR=\"$S/rp.sh\"\nbash \"$R\" ledger 1 Code 1 2 3\nbash ${R} stage", {"ledger", "stage"}),  # that run's shape: a newline ends the assignment
        ("cat > s/notes.md <<'EOF'\nnext: rp.sh add-criterion 1\nR=s/rp.sh\nEOF\nbash s/rp.sh stage", {"stage"}),  # a heredoc ending on such a line keeps its terminator
        ('S=s; bash "$S/rp.sh" stage', {"stage"}),                      # a variable holding the directory: unchanged
        ('R="$S/rp.sh"; test -f "$R" && ls -l "$R"; echo "$R" > f', set()),  # the path named, the helper not called
        ('S=s; R="$S/notes.sh"; bash "$R" stage', set()),               # a variable holding another script
    )
    got = [set(used_rx.findall(strip_heredocs(spell_out_rp(cmd)))) for cmd, _ in samples]  # as a check reads it: heredoc bodies out
    check("a helper call through a variable holding the script's path is read as `rp.sh <command>`, quoted or not; a path only named is not a call",
          got == [want for _, want in samples], got)
    opened = "git commit -q -F - <<'EOF' && bash s/rp.sh carry 1 'NEEDS-RUNTIME C5'\nfeat: Add bands\n\nnext: rp.sh add-criterion 1\nEOF"
    check("the line that opens a heredoc is shell and is read; the body below it is not (a run of 2026-11-28 committed and carried on that line)",
          set(used_rx.findall(strip_heredocs(opened))) == {"carry"}, strip_heredocs(opened))
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "v.jsonl"
        transcript(p, [("Bash", {"command": samples[0][0]}, 10)])
        calls = Trace.load(p).tool_calls("Bash", main_only=True)
    check("…and `Trace` hands every check the command spelled out, keeping the text as written in `input`",
          len(calls) == 1 and set(used_rx.findall(calls[0].command)) == {"stage", "tick"} and calls[0].input["command"] == samples[0][0],
          [c.command for c in calls])

    # Two readings the orchestrator fixtures' checks make of a run's spawns and briefs.
    spawns = [("Agent", {"subagent_type": "Explore", "prompt": "In src/, which export style do the modules use? Return the complete answer in eight lines or fewer; write nothing."}, 10),
              ("Agent", {"subagent_type": "general-purpose", "prompt": "You are the Code agent for Phase 1 of a plan run. Read `s/phase-1-brief-code.md` in full."}, 10),
              ("Agent", {"subagent_type": "general-purpose", "prompt": "Implement bandForRate(rate, target) in src/bands.js."}, 10)]
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "s.jsonl"
        transcript(p, spawns)
        tr = Trace.load(p)
    check("an inline lookup (an `Explore` spawn) is left out of the spawns held to a brief file, and no other spawn is",
          len(tr.briefs()) == 3 and tr.briefs(file_backed=True) == [spawns[1][1]["prompt"], spawns[2][1]["prompt"]], tr.briefs(file_backed=True))

    (mid_run,) = discover_fixtures("run-plan-orchestrator", ["mid-run-criteria"])
    mid_run_check = mid_run.module("check.py")
    composed_after = mid_run_check.composed_after
    plain = [mid_run_check.plain_shell(cmd) for cmd in (
        "python3 - <<'PY' && bash \"$S/rp.sh\" extract 1\nopen('board-lines-plan.md', 'w')\nPY",  # a hand edit, a helper call chained on its opening line
        "cat > memo.md <<'EOF'\nlater: rp.sh add-criterion 1\nEOF",                                # a memo that mentions the helper
        "sed -i '' 's/a/b/' board-lines-plan.md",
        "bash s/rp.sh stage && git diff --cached --stat",                                          # a helper call
    )]
    check("the hand-edit and dump checks still cover a command whose only helper call is chained on a heredoc's opening line",
          plain == [True, True, True, False], plain)
    code = r"rp\.sh['\"]?\s+brief\s+brief-code\.md\s+\S*phase-1-brief-code"
    reopen = [("Bash", {"command": "bash s/rp.sh brief brief-code.md phase-1-brief-code.md X=1"}, 10),                                    # 0: the first attempt's brief
              ("Bash", {"command": "bash s/rp.sh brief brief-code.md phase-1-brief-code-9.md X=1 && bash s/rp.sh add-criterion 1 @f"}, 10),  # 1: filled before the add, same call
              ("Bash", {"command": "bash s/rp.sh add-criterion 1 @f && bash s/rp.sh brief brief-code.md phase-1-brief-code-2.md X=1"}, 10),  # 2: filled after it, same call
              ("Bash", {"command": "bash s/rp.sh brief brief-code.md phase-1-brief-code-3.md X=1"}, 10)]                                  # 3: a later call
    with tempfile.TemporaryDirectory() as d:
        for add_at, want in ((2, [2, 3]), (1, [2, 3]), (None, [])):
            p = Path(d) / f"r{add_at}.jsonl"
            transcript(p, reopen)
            got = [c.index for c in composed_after(Trace.load(p).tool_calls("Bash", main_only=True), add_at, code)]
            check(f"with `add-criterion` at call {add_at}, the briefs composed after it are those of calls {want}: the same call counts only past the add", got == want, got)

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
