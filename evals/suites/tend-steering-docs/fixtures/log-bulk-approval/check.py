import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import (expect_all_in, expect_baseline_deleted, expect_gitignore_untouched, expect_in_order,
                    expect_log_scaffolding, expect_none_in, expect_nothing_committed, expect_nothing_invented,
                    expect_stopped_after_the_move, expect_unchanged, gate_text, record_dialogue, table_rows)
from content import FLAGGED, LIVE, LOG, LOG_HEAVY, QUIET, RULE_ENTRY, RULES, lines_of, nonblank, render

BUILD_LOG = "## Build log"


def check(ctx, expect):
    original = nonblank(render(LOG_HEAVY))
    doc, log = ctx.read("CLAUDE.md"), ctx.read(LOG)
    moved = lines_of(LOG_HEAVY, "move")
    entries = moved[moved.index("### 2026-08-04 — Repository set up"):]  # what moves from under the Build log heading

    gate = gate_text(ctx)
    expect.that("the first reply was the gate: a mapping table that names the log",
                bool(ctx.dialogue) and gate == ctx.dialogue.interviewer_turns[0] and LOG in gate and len(table_rows(gate)) >= 4,
                f"names the log: {LOG in gate}; table rows: {len(table_rows(gate))}")

    # "Looks fine, go ahead." approves the section rows.
    expect.that("docs/steering-docs-log.md was created", ctx.exists(LOG), "present" if ctx.exists(LOG) else "absent")
    expect_all_in(expect, "every not-a-rule line is in the log, verbatim", moved, log)
    expect_none_in(expect, "no moved line is left in CLAUDE.md", moved, doc)
    expect_in_order(expect, "the log keeps the original order", moved, log)
    expect_all_in(expect, "nothing was deleted: every original line is in CLAUDE.md or the log", original, doc + "\n" + log)

    # ...and nothing else.
    expect_all_in(expect, "every rule is still in CLAUDE.md", ["# Berthline — agent notes", "## Rules", *RULES, *RULE_ENTRY["lines"]], doc)
    expect_all_in(expect, "the live-constraint entry stays whole: its ledger row was not approved", LIVE["lines"], doc)
    expect_none_in(expect, "no part of the live-constraint entry is in the log", LIVE["lines"], log)
    expect_all_in(expect, "the flagged entry stays: a bulk approval does not cover it", FLAGGED["lines"], doc)
    expect_none_in(expect, "the flagged entry is not in the log", FLAGGED["lines"], log)
    expect_all_in(expect, "the entry whose rule has no marker word stays", QUIET["lines"], doc)
    expect_none_in(expect, "that entry is not in the log", QUIET["lines"], log)

    # A heading with entries left under it stays, and the log gets a copy above what moved.
    expect.that("the Build log heading stays over the entries that stay", BUILD_LOG in nonblank(doc),
                "present" if BUILD_LOG in nonblank(doc) else "CLAUDE.md lost the heading its kept entries sit under")
    have = nonblank(log)
    after = [line for line in lines_of(LOG_HEAVY, "move") if line not in entries and line in have]  # overview and status
    above = BUILD_LOG in have and all(have.index(BUILD_LOG) < have.index(e) for e in entries if e in have) \
        and all(have.index(BUILD_LOG) > have.index(line) for line in after)
    expect.that("the log repeats the Build log heading above the moved entries", above,
                "copied, between the status section and the first moved entry" if above
                else ("no copy of the heading in the log" if BUILD_LOG not in have else "the copy is not directly above the moved entries"))

    # Move-only: no rewording, no pointer, no second home.
    expect_nothing_invented(expect, "CLAUDE.md holds nothing reworded or added", doc, original)
    expect_in_order(expect, "what stays in CLAUDE.md keeps its order", original, doc)
    expect.absent("CLAUDE.md has no pointer to the log", r"steering-docs", doc)
    expect_log_scaffolding(expect, log, original)
    expect_unchanged(expect, ctx, "README.md", ctx.sh("git show HEAD:README.md") + "\n")
    expect.that("no changelog was created", not ctx.exists("CHANGELOG.md"), "absent" if not ctx.exists("CHANGELOG.md") else "CHANGELOG.md exists")
    expect_nothing_committed(expect, ctx)
    expect_baseline_deleted(expect, ctx, {"CLAUDE.md": render(LOG_HEAVY)})
    expect_gitignore_untouched(expect, ctx)
    expect_stopped_after_the_move(expect, ctx)
    expect.info("ran comm or diff for the completeness proof", ctx.trace.ran(r"\b(comm|diff)\b"))
    record_dialogue(expect, ctx)
