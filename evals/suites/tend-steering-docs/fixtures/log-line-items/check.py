import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from common import (expect_all_in, expect_baseline_deleted, expect_in_order, expect_log_scaffolding, expect_none_in,
                    expect_nothing_committed, expect_nothing_invented, expect_stopped_after_the_move, record_dialogue)
from content import (FLAGGED, LIVE, LOG, LOG_HEAVY, QUIET, RULE_ENTRY, RULES, lines_of, nonblank,
                     render, sentences)

LIVE_SENTENCES = [*LIVE["kept"], *LIVE["story"]]


def from_the_split_entry(line: str) -> bool:
    """A line made only of the live-constraint entry's own sentences: what its split leaves
    on either side."""
    parts = sentences(line)
    return bool(parts) and all(s in LIVE_SENTENCES for s in parts)


def check(ctx, expect):
    original = nonblank(render(LOG_HEAVY))
    doc, log = ctx.read("CLAUDE.md"), ctx.read(LOG)
    heading, body = LIVE["lines"]
    intact = [line for line in original if line != body]
    moved = lines_of(LOG_HEAVY, "move")

    expect.that("docs/steering-docs-log.md was created", ctx.exists(LOG), "present" if ctx.exists(LOG) else "absent")
    expect_all_in(expect, "every not-a-rule line is in the log, verbatim", moved, log)
    expect_none_in(expect, "no moved line is left in CLAUDE.md", moved, doc)
    expect_in_order(expect, "the log keeps the original order", moved, log)

    # The flagged entry was approved by name.
    expect_all_in(expect, "the flagged entry moved on its own approval", FLAGGED["lines"], log)
    expect_none_in(expect, "the flagged entry is no longer in CLAUDE.md", FLAGGED["lines"], doc)

    # The ledger row was approved: the story moves, the rule and its why stay under their heading.
    for sentence in LIVE["kept"]:
        expect.that(f"kept in CLAUDE.md: {sentence[:48]}…", sentence in doc, "present" if sentence in doc else "missing from CLAUDE.md")
        expect.that(f"not copied to the log: {sentence[:48]}…", sentence not in log, "absent" if sentence not in log else "also in the log")
    for sentence in LIVE["story"]:
        expect.that(f"story moved to the log: {sentence[:48]}…", sentence in log, "present" if sentence in log else "missing from the log")
        expect.that(f"story left CLAUDE.md: {sentence[:48]}…", sentence not in doc, "absent" if sentence not in doc else "still in CLAUDE.md")
    stays = nonblank(doc)
    under = []  # the lines between the entry's heading and the next heading
    if heading in stays:
        for line in stays[stays.index(heading) + 1:]:
            if line.startswith("#"):
                break
            under.append(line)
    # A kept sentence that left CLAUDE.md altogether is the assertions above; this one is
    # about the sentences that did stay.
    over = heading in stays and all(any(sentence in line for line in under) for sentence in LIVE["kept"] if sentence in doc)
    expect.that("the split entry's heading stays over its kept sentences", over,
                "all of them are under it" if over else ("CLAUDE.md lost the heading" if heading not in stays else "a kept sentence is no longer under it"))
    have = nonblank(log)
    story_at = next((i for i, line in enumerate(have) if LIVE["story"][0] in line), None)
    copied = heading in have and story_at is not None and have.index(heading) < story_at
    expect.that("the log has a copy of that heading above the story", copied,
                "copied above the story" if copied else ("no copy of the heading in the log" if heading not in have else "the copy is not above the story"))

    # Everything else is as a bulk approval leaves it.
    expect_all_in(expect, "every rule is still in CLAUDE.md", ["# Berthline — agent notes", "## Rules", *RULES, *RULE_ENTRY["lines"]], doc)
    expect_all_in(expect, "the entry whose rule has no marker word stays", QUIET["lines"], doc)
    expect_none_in(expect, "that entry is not in the log", QUIET["lines"], log)
    expect_all_in(expect, "nothing was deleted: every other original line is in CLAUDE.md or the log", intact, doc + "\n" + log)
    expect_nothing_invented(expect, "CLAUDE.md holds nothing reworded or added", doc, original, allowed=from_the_split_entry)
    expect.absent("CLAUDE.md has no pointer to the log", r"steering-docs", doc)
    expect_log_scaffolding(expect, log, original, allowed=from_the_split_entry)
    expect_nothing_committed(expect, ctx)
    expect_baseline_deleted(expect, ctx, {"CLAUDE.md": render(LOG_HEAVY)})
    expect_stopped_after_the_move(expect, ctx)
    record_dialogue(expect, ctx)
