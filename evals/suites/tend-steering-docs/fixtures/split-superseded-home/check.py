import pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import LOG_NAME, expect_read_reference, expect_unchanged, table_rows
from content import LOG, MONOLITH, render


def check(ctx, expect):
    text = ctx.result
    rows = [r for r in table_rows(text) if re.search(r"pnpm jest|Run the suite with", r)]
    expect.that("the mapping table has a row for the superseded rule", bool(rows), rows[0][:300] if rows else "no table row quotes it")
    expect.that("that row routes it to the steering-docs log",
                any(re.search(LOG_NAME, r, re.I) for r in rows),
                next((r[:300] for r in rows if re.search(LOG_NAME, r, re.I)), f"rows: {[r[:200] for r in rows]}"))
    expect.contains("the reply gives the log's path", LOG, text)
    to_history = [r for r in table_rows(text) if re.search(r"history\.md", r)]
    expect.that("no row routes a rule to a history file inside the steering docs", not to_history,
                "no such row" if not to_history else to_history[0][:300])

    # Restructure stops after the mapping table.
    expect_unchanged(expect, ctx, "AGENTS.md", render(MONOLITH))
    expect.that("no topic docs were created before the gate", not ctx.exists("docs/agents"), "absent" if not ctx.exists("docs/agents") else "docs/agents/ exists")
    expect.that("no log file was created before the gate", not ctx.exists(LOG), "absent" if not ctx.exists(LOG) else "docs/steering-docs-log.md exists")
    expect_read_reference(expect, ctx, "restructure.md")
    expect.info("presented a triage gate as well", re.search(r"(?i)flagged entr", text) is not None)
