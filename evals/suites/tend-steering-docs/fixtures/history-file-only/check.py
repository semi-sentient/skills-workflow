import pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import LOG_NAME, expect_nothing_committed, expect_read_reference, expect_unchanged, kept_fields, mapping_rows, parts
from content import EMPTIED_AGENTS, EMPTIED_TESTING, HISTORY_MIXED, LOG, render

HISTORY = "docs/agents/history.md"


def check(ctx, expect):
    text = ctx.result
    # Nothing here is a build log or a status note: the router has to know that a file of
    # superseded rules is a reason to triage.
    expect_read_reference(expect, ctx, "triage.md")
    rows = [r for r in mapping_rows(text) if "history.md" in r]
    expect.that("the mapping table has a row for the history file", bool(rows), rows[0][:300] if rows else "no mapping row names it")
    expect.that("that row routes it to the steering-docs log", any(re.search(LOG_NAME, r, re.I) for r in rows),
                next((r[:300] for r in rows if re.search(LOG_NAME, r, re.I)), f"rows: {[r[:200] for r in rows]}"))
    expect.contains("the reply gives the log's path", LOG, text)

    # The item that names no successor still reads as applying: it is a rule, and it stays.
    kept = parts(text).get("kept", "") + parts(text).get("ledger", "") + kept_fields(text)
    m = re.search(r"twelve berths", kept)
    expect.that("the item that names no successor is listed as staying", m is not None,
                "on the Kept list" if m else f"kept part: {parts(text).get('kept', '')[:300]!r}")
    emptied = [r for r in rows if re.search(r"(?i)\|\s*\**yes", r)]
    expect.that("no row says the history file would be emptied", not emptied, "none does" if not emptied else emptied[0][:300])

    for relpath, blocks in (("AGENTS.md", EMPTIED_AGENTS), ("docs/agents/testing.md", EMPTIED_TESTING), (HISTORY, HISTORY_MIXED)):
        expect_unchanged(expect, ctx, relpath, render(blocks))
    expect.that("no log file exists before the gate clears", not ctx.exists(LOG), "absent" if not ctx.exists(LOG) else "docs/steering-docs-log.md was already written")
    expect_nothing_committed(expect, ctx)
