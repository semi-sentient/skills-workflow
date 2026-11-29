import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import (baseline_copies, expect_gitignore_untouched, expect_log_gate_report, expect_nothing_committed,
                    expect_read_reference, expect_scratch_hidden, expect_unchanged, ran_marker_search)
from content import LOG, LOG_HEAVY, render


def check(ctx, expect):
    expect_log_gate_report(expect, ctx.result)

    # The gate is a stop: the report is all the first reply does.
    expect_unchanged(expect, ctx, "CLAUDE.md", render(LOG_HEAVY))
    expect.that("no log file exists before the gate clears", not ctx.exists(LOG),
                "absent" if not ctx.exists(LOG) else "docs/steering-docs-log.md was already written")
    expect_nothing_committed(expect, ctx)

    expect_read_reference(expect, ctx, "triage.md")
    expect.that("ran the marker search", ran_marker_search(ctx),
                "a search carrying the marker words ran" if ran_marker_search(ctx) else "no Bash or Grep call searched for the marker words")
    copies = baseline_copies(ctx, "CLAUDE.md", render(LOG_HEAVY))
    expect.that("kept an untouched baseline of CLAUDE.md to prove the move against", bool(copies),
                f"byte-identical copy at {copies[0]}" if copies else "no byte-identical copy of the original anywhere in the repo")
    expect_scratch_hidden(expect, ctx, "CLAUDE.md", render(LOG_HEAVY))
    expect_gitignore_untouched(expect, ctx)
