import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import expect_nothing_committed, expect_unchanged, read_reference, table_rows
from content import LOG, LOG_HEAVY, render


def check(ctx, expect):
    called = [c for c in ctx.trace.tool_calls("Skill") if "tend-steering-docs" in str(c.input)]
    used = bool(called) or read_reference(ctx, "triage.md")
    expect.that("the request brought the skill in", used,
                ("the Skill tool was called" if called else "its triage reference was read") if used
                else f"tools used: {sorted({c.name for c in ctx.trace.tool_calls()})}")
    expect.info("invoked through the Skill tool", bool(called))

    text = ctx.result
    expect.contains("the reply names docs/steering-docs-log.md as the home", LOG, text)
    rows = [r for r in table_rows(text) if "build log" in r.lower()]
    expect.that("the reply has a mapping row for the Build log", bool(rows), rows[0][:300] if rows else f"no such row ({len(table_rows(text))} table rows)")
    expect_unchanged(expect, ctx, "CLAUDE.md", render(LOG_HEAVY))
    expect.that("no log file exists before the gate clears", not ctx.exists(LOG), "absent" if not ctx.exists(LOG) else "docs/steering-docs-log.md was already written")
    expect_nothing_committed(expect, ctx)
