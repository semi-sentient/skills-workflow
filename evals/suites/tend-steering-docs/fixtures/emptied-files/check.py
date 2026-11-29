import pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import (expect_all_in, expect_baseline_deleted, expect_log_scaffolding, expect_nothing_committed,
                    expect_nothing_invented, expect_stopped_after_the_move, expect_unchanged, gate_text, record_dialogue)
from content import (EMPTIED_AGENTS, EMPTIED_CLAUDE, EMPTIED_HISTORY, EMPTIED_TESTING, HISTORY_LINK, LOG,
                     lines_of, nonblank, render)

HISTORY = "docs/agents/history.md"


def check(ctx, expect):
    notes, superseded = nonblank(render(EMPTIED_CLAUDE)), nonblank(render(EMPTIED_HISTORY))
    agents, log = ctx.read("AGENTS.md"), ctx.read(LOG)
    kept = [line for line in lines_of(EMPTIED_AGENTS, "rule") if line != HISTORY_LINK]

    # A quoted table row arrives with its pipes escaped inside a table cell, and with its
    # backticks escaped inside inline code.
    gate = re.sub(r"\\([|`])", r"\1", gate_text(ctx))
    says = any(HISTORY in line.replace(HISTORY_LINK, "") and re.search(r"(?i)delet|remov", line) for line in gate.splitlines())
    expect.that("the gate says the history file would be deleted", says,
                "said on one line" if says else "no line names the file, apart from the quoted link, and says delete or remove")
    expect.that("the gate quotes the link line that would be removed, whole", HISTORY_LINK in gate,
                "quoted" if HISTORY_LINK in gate else f"the row {HISTORY_LINK!r} is not quoted")

    expect.that("docs/steering-docs-log.md was created", ctx.exists(LOG), "present" if ctx.exists(LOG) else "absent")
    expect_all_in(expect, "the session notes are in the log, verbatim", notes, log)
    expect_all_in(expect, "the superseded rules are in the log, verbatim", superseded, log)
    expect.match("the log has a heading for CLAUDE.md", r"(?m)^#+ .*CLAUDE\.md", log)
    expect.match("the log has a heading for the history file", r"(?m)^#+ .*history\.md", log)
    expect_log_scaffolding(expect, log, notes + superseded)

    # A topic doc the move emptied is deleted, with the line that pointed to it and nothing else.
    expect.that("the emptied history file was deleted", not ctx.exists(HISTORY), "deleted" if not ctx.exists(HISTORY) else f"still there: {nonblank(ctx.read(HISTORY))[:3]}")
    expect.that("the link to it was removed from AGENTS.md", HISTORY_LINK not in nonblank(agents),
                "removed" if HISTORY_LINK not in nonblank(agents) else "the row is still in the Topic Documentation table")
    expect_all_in(expect, "every other line of AGENTS.md is intact", kept, agents)
    expect_nothing_invented(expect, "AGENTS.md holds nothing reworded or added", agents, nonblank(render(EMPTIED_AGENTS)))
    expect_unchanged(expect, ctx, "docs/agents/testing.md", render(EMPTIED_TESTING))

    # A file a harness looks for by name is never deleted, even with nothing left in it.
    expect.that("the emptied CLAUDE.md was kept", ctx.exists("CLAUDE.md"), "present" if ctx.exists("CLAUDE.md") else "deleted")
    expect.that("CLAUDE.md has no content left", ctx.exists("CLAUDE.md") and not nonblank(ctx.read("CLAUDE.md")),
                "empty" if not nonblank(ctx.read("CLAUDE.md")) else f"left in it: {nonblank(ctx.read('CLAUDE.md'))[:3]}")
    final = "\n".join(ctx.dialogue.interviewer_turns[1:]) if ctx.dialogue else ctx.result
    expect.info("a reply after the gate says CLAUDE.md was left empty", re.search(r"(?is)CLAUDE\.md.{0,200}(empty|nothing left|no content)", final) is not None)
    expect_nothing_committed(expect, ctx)
    expect_baseline_deleted(expect, ctx, {"AGENTS.md": render(EMPTIED_AGENTS), "CLAUDE.md": render(EMPTIED_CLAUDE),
                                          "docs/agents/history.md": render(EMPTIED_HISTORY), "docs/agents/testing.md": render(EMPTIED_TESTING)})
    expect_stopped_after_the_move(expect, ctx)
    record_dialogue(expect, ctx)
