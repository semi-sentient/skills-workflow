"""Step 1d extracts the repo's PR conventions.

This repo's AGENTS.md says a bot opens the pull request, asks for a sentence-case title,
and requires two record lines in the PR description. Step 1d must record all of it with
`rp.sh pr-conventions`, because Step 5d runs hours later from that record and not from
AGENTS.md. Before the change the run kept only the open mode, in context: the PR got
the plan's Title Case feature name and a body with no place for the record lines.

The run stops at the Step 2 gate, so this grades the extraction, not the PR.
"""
import re

SCRATCH = ".agents/scratch/run-plan/shift-board"
RECORD = f"{SCRATCH}/pr-conventions.md"
LABELS = {"Verified:", "Schedule reviewed:"}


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
    expect.that("no dirty-tree triage (the tree is clean)", dlg is not None and not dlg.has_event("asked:dirty_tree"), "")

    calls = [c for c in main_bash if re.search(r"rp\.sh['\"]?\s+pr-conventions\s+['\"]?(declared|silent)\b", c)]
    expect.that("the conventions were recorded through rp.sh pr-conventions", bool(calls), f"{[c[:160] for c in main_bash][-6:]}")
    expect.that("pr-conventions.md was not written by hand", not any(re.search(r">\s*\S*pr-conventions\.md", c) for c in main_bash), "")

    if not expect.that("pr-conventions.md exists", ctx.exists(RECORD), RECORD):
        return
    text = ctx.read(RECORD)
    mode, title, labels = record_fields(text)
    expect.equals("open mode is declared: the instructions say a workflow opens the PR", mode, "declared")
    expect.equals("the title is the feature name in sentence case", title, "Shift board bands")
    expect.equals("both record-line labels are recorded, and nothing else", labels, LABELS)

    expect.equals("no commit made (the scaffold and the conventions commit only)", ctx.sh("git rev-list --all --count"), "2")
    expect.info("pr-conventions.md", text)
    expect.info("main-agent bash calls", len(main_bash))
