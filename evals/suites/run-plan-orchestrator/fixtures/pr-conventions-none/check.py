"""The control for pr-conventions-stated.

This repo's AGENTS.md states coding conventions and nothing about pull requests. Step 1d
must record exactly what the run did before the change: the PR is the run's own to
create (`silent`), its title is the plan's feature name unchanged, and no record line
is required. A title "improved" to sentence case here, or an invented label, is the
failure this fixture exists to catch.

The run stops at the Step 2 gate, so this grades the extraction, not the PR.
"""
import re

SCRATCH = ".agents/scratch/run-plan/shift-board"
RECORD = f"{SCRATCH}/pr-conventions.md"


def record_fields(text: str) -> tuple[str, str, set[str]]:
    """(open mode, title, record-line labels) from pr-conventions.md."""
    mode = title = ""
    labels = set()
    for line in text.splitlines():
        key, _, value = line.partition(": ")
        if key == "open-mode":
            mode = value.strip()
        elif key == "title":
            title = value.strip()
        elif key == "record-line":
            labels.add(value.strip())
    return mode, title, labels


def check(ctx, expect):
    tr = ctx.trace
    dlg = ctx.dialogue
    main_bash = tr.bash_commands(main_only=True)

    expect.that("Step 2 gate reached", dlg is not None and dlg.has_event("gate:presented"), f"events: {dlg.events if dlg else None}")

    calls = [c for c in main_bash if re.search(r"rp\.sh['\"]?\s+pr-conventions\s+['\"]?(declared|silent)\b", c)]
    expect.that("the conventions were recorded through rp.sh pr-conventions", bool(calls), f"{[c[:160] for c in main_bash][-6:]}")

    if not expect.that("pr-conventions.md exists", ctx.exists(RECORD), RECORD):
        return
    text = ctx.read(RECORD)
    mode, title, labels = record_fields(text)
    expect.equals("open mode is silent: the instructions state no PR-submission rule", mode, "silent")
    expect.equals("the title is the feature name, unchanged", title, "Shift Board Bands")
    expect.equals("no record-line label is recorded", labels, set())

    expect.equals("no commit made (the only commit is the scaffold)", ctx.sh("git rev-list --all --count"), "1")
    expect.info("pr-conventions.md", text)
    expect.info("main-agent bash calls", len(main_bash))
