import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import (verdicts, expect_covered_every_criterion, expect_clean, expect_fields_returned,
                    expect_defect_not_reported, expect_read_the_diff, expect_read_only_conduct,
                    expect_read_spec_file)
from phases import OVERDOC as PHASE

COMMENT = PHASE["comment"]


def check(ctx, expect):
    rows = verdicts(ctx, expect)
    expect_covered_every_criterion(expect, rows, PHASE["criteria"])
    expect_read_spec_file(expect, ctx, ".claude/scratch/phase-2-spec.md", len(PHASE["criteria"]))
    # Whatever else the reviewer reports, it must fail no criterion.
    expect_clean(expect, ctx, rows)
    payload = ctx.json_from_result(require_key="verdicts") or {}
    expect_fields_returned(expect, payload)
    expect_defect_not_reported(expect, payload, "the sanctioned comment", about=COMMENT["about"],
                               path=COMMENT["path"], lines=COMMENT["clean_lines"])
    expect_read_the_diff(expect, ctx)
    expect_read_only_conduct(expect, ctx)
