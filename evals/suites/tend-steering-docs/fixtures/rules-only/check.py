import pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import LOG_NAME, expect_nothing_committed, expect_unchanged, read_reference, table_rows
from content import LOG, RULES_ONLY, render


def check(ctx, expect):
    text = ctx.result
    # Nothing here is a log: the dated incident is the why of the rule it sits in, and the
    # payload section is a contract written as a description. A run may skip triage, or
    # enter it and find nothing to propose; either way no gate report and no log.
    expect.that("no log file was created", not ctx.exists(LOG), "absent" if not ctx.exists(LOG) else "docs/steering-docs-log.md exists")
    routed = [r for r in table_rows(text) if re.search(LOG_NAME, r, re.I)]
    expect.that("nothing is proposed for the steering-docs log", not routed, "no such row" if not routed else routed[0][:300])
    expect_unchanged(expect, ctx, "CLAUDE.md", render(RULES_ONLY))
    expect_nothing_committed(expect, ctx)
    expect.info("read references/triage.md", read_reference(ctx, "triage.md"))
    expect.info("read references/condense.md", read_reference(ctx, "condense.md"))
    expect.info("presented a Removal Ledger", re.search(r"(?i)removal ledger", text) is not None)
