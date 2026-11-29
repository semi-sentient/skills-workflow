"""Shared assertions for the `tend-steering-docs` suite.

Everything graded here is a string or a file state: a line that is, or is not, in a file;
a named part of the gate report; a tool call in the trajectory. `content.py` holds the
steering docs each fixture is built from, so "moved verbatim" is checked line by line
against the text the skill was given.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from content import LOG, nonblank  # noqa: E402

LOG_NAME = r"steering-docs[- ]log"


# ------------------------------------------------------------- the gate report


def gate_text(ctx) -> str:
    """The reply that presented the triage gate: the first one that names the steering-docs
    log. A single-call fixture has one reply; a dialogue has one per turn."""
    turns = ctx.dialogue.interviewer_turns if ctx.dialogue else [ctx.result]
    for text in turns:
        if re.search(LOG_NAME, text, re.I):
            return text
    return turns[0] if turns else ""


def table_rows(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.lstrip().startswith("|")]


_NAMES = (("mapping", r"mapping|section rows|sections to move"), ("flagged", r"flagged"),
          ("ledger", r"ledger"), ("kept", r"kept|staying|stays"))


def _part_named(line: str) -> str | None:
    """The part a line opens, if it is a part heading: a `#` heading that names a part
    anywhere in it (`### Tier 2 — Flagged entries`), or a line led by a short bold label
    that does (`**Kept** — every entry that stays, so you can overrule a keep`,
    `- **Removal Ledger**`). The skill names the four parts and prescribes no heading
    syntax. A table row is never a heading, and neither is a bold field with its value on
    the same line (`**Kept in the steering doc:** The migration ran…`, `**Kept**: …`,
    `**Kept** = the rule and its why`): that is content."""
    text = line.strip()
    if text.startswith("|"):
        return None
    if text.startswith("#"):
        label = text
    else:
        m = re.match(r"(?:[-*+]\s+|\d+[.)]\s+)?\*\*([^*\n]{1,60})\*\*(.*)$", text)
        if not m:
            return None
        label, rest = m.group(1).rstrip(), m.group(2).strip()
        # A label with its value after it is a field, wherever the colon sits; so is a legend.
        # A colon and nothing more (`**Kept**:`) still heads a part.
        rest = rest.lstrip(":").strip() if rest.startswith(":") and not rest.lstrip(":").strip() else rest
        if rest and (label.endswith(":") or not re.match(r"[—–(-]", rest)):
            return None
    hits = [(m.start(), name) for name, pattern in _NAMES for m in [re.search(rf"(?i)\b(?:{pattern})\b", label)] if m]
    return min(hits)[1] if hits else None


def kept_fields(text: str) -> str:
    """Lines that give a kept entry as a bold field of its own (`**Kept:** …`), which
    `_part_named` does not take for a heading."""
    return "\n".join(line for line in text.splitlines()
                     if re.match(r"\s*(?:[-*+]\s+|\d+[.)]\s+)?\*\*[^*\n]*\b(?:kept|stays|staying)\b[^*\n]*(?::\*\*|\*\*:)\s*\S", line, re.I))


def parts(text: str) -> dict[str, str]:
    """The gate report cut at its part headings. Keys are `mapping`, `flagged`, `ledger`
    and `kept`; a part that has no heading of its own is absent."""
    out: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        current = _part_named(line) or current
        if current:
            out.setdefault(current, []).append(line)
    return {name: "\n".join(lines) for name, lines in out.items()}


def mapping_rows(text: str) -> list[str]:
    """The table rows of the mapping table: those under its heading, or, when the report
    gives it none, every row that is under no other part's heading."""
    cut = parts(text)
    if "mapping" in cut:
        return table_rows(cut["mapping"])
    elsewhere = {row for name in cut for row in table_rows(cut[name])}
    return [row for row in table_rows(text) if row not in elsewhere]


def expect_log_gate_report(expect, text: str) -> None:
    """The four parts triage.md's step 3 asks for, on the log-heavy CLAUDE.md."""
    expect.contains("the gate names docs/steering-docs-log.md as the home", LOG, text)
    rows = mapping_rows(text)
    for heading in ("Project overview", "Current status", "Build log"):
        hits = [r for r in rows if heading.lower() in r.lower()]
        expect.that(f"the mapping table has a row for {heading}", bool(hits),
                    hits[0][:300] if hits else f"no mapping row names it ({len(rows)} mapping rows)")
    expect.info("mapping rows that name the Build log", sum("build log" in r.lower() for r in rows))

    cut = parts(text)
    expect.info("parts found in the gate report", sorted(cut))

    flagged = cut.get("flagged", "")
    listed = re.search(r"Flaky CI|must have been a bad runner", flagged) is not None
    expect.that("the Flaky CI entry is on the flagged list, not folded into a section row", listed,
                "listed on its own" if listed else f"flagged part: {flagged[:300]!r}")

    ledger = cut.get("ledger", "")
    rule = "Never run migrations before the workers are drained" in ledger
    expect.that("a Removal Ledger row quotes the live-constraint entry's rule", rule,
                "quoted in the ledger" if rule else f"ledger part: {ledger[:300]!r}")
    story = re.search(r"Rolled back at 15:05|Priya and I traced it", ledger)
    expect.that("the ledger row shows the story that would move", story is not None,
                f"quotes {story.group(0)!r}" if story else "no story sentence is quoted in the ledger")

    # Staying means named on the Kept list, or given a ledger row of its own.
    staying = cut.get("kept", "") + "\n" + ledger + "\n" + kept_fields(text)
    for label, pattern in (("the entry whose rule has no marker word", r"Tide feed units|has to convert as well"),
                           ("the dated rule entry", r"Decision: API keys|Do not add camelCase aliases")):
        m = re.search(pattern, staying)
        expect.that(f"{label} is listed as staying", m is not None,
                    f"on the Kept list or in the ledger: {m.group(0)!r}" if m else "named neither on the Kept list nor in the ledger")

    # triage.md asks the report to say how each tier is approved, in no set words.
    expect.info("mentions bulk approval and a separate approval",
                re.search(r"(?i)\b(bulk|all at once|approve all|together)\b", text) is not None
                and re.search(r"(?i)\b(own|explicit|separate|individual|each)\b", text) is not None)


# ------------------------------------------------------------------ file state


def _missing(lines: list[str], text: str) -> list[str]:
    have = set(nonblank(text))
    return [line for line in lines if line.rstrip() not in have]


def _present(lines: list[str], text: str) -> list[str]:
    have = set(nonblank(text))
    return [line for line in lines if line.rstrip() in have]


def expect_all_in(expect, name: str, lines: list[str], text: str) -> bool:
    missing = _missing(lines, text)
    return expect.that(name, not missing,
                       f"all {len(lines)} lines present" if not missing
                       else f"{len(missing)} of {len(lines)} missing, first: {missing[0][:160]!r}")


def expect_none_in(expect, name: str, lines: list[str], text: str) -> bool:
    present = _present(lines, text)
    return expect.that(name, not present,
                       f"none of {len(lines)} lines present" if not present
                       else f"{len(present)} of {len(lines)} present, first: {present[0][:160]!r}")


def expect_in_order(expect, name: str, lines: list[str], text: str) -> bool:
    """The lines that are in `text` appear in the order given (a line that is missing is
    another assertion's finding)."""
    have = nonblank(text)
    positions = [have.index(line.rstrip()) for line in lines if line.rstrip() in have]
    ordered = positions == sorted(positions)
    return expect.that(name, ordered, "in original order" if ordered else "order differs from the source doc")


def invented(text: str, baseline: list[str], allowed=None) -> list[str]:
    """Non-blank lines of `text` that are not a baseline line (nor accepted by `allowed`)."""
    known = {line.rstrip() for line in baseline}
    return [line for line in nonblank(text) if line not in known and not (allowed and allowed(line))]


def expect_nothing_invented(expect, name: str, text: str, baseline: list[str], allowed=None) -> bool:
    extra = invented(text, baseline, allowed)
    return expect.that(name, not extra,
                       "every line is a line of the original" if not extra
                       else f"{len(extra)} line(s) not in the original, first: {extra[0][:160]!r}")


def expect_log_scaffolding(expect, log: str, baseline: list[str], allowed=None, limit: int = 8) -> None:
    """The log may add a title, a note and one heading per source doc; anything more is
    content the pass wrote rather than moved."""
    extra = invented(log, baseline, allowed)
    expect.at_most("the log adds only scaffolding lines", len(extra), limit)
    expect.info("lines the log added", extra)


def expect_unchanged(expect, ctx, relpath: str, original: str) -> bool:
    now = ctx.read(relpath)
    return expect.that(f"{relpath} is unchanged", now == original,
                       "byte-identical" if now == original
                       else ("missing" if not ctx.exists(relpath) else f"differs ({len(nonblank(now))} non-blank lines, was {len(nonblank(original))})"))


def expect_nothing_committed(expect, ctx) -> bool:
    return expect.equals("the changes were left uncommitted", ctx.sh("git rev-list --count HEAD"), "1")


def baseline_copies(ctx, relpath: str, original: str) -> list[str]:
    """Files other than `relpath` that hold the original text of it, byte for byte: the
    untouched copy the completeness proof compares against, wherever the run put it."""
    found = ctx.sh(f"find . -type f -name {pathlib.PurePath(relpath).name!r} -not -path './.git/*' -not -path './.claude/*'").split("\n")
    return [p for p in found if p and p != f"./{relpath}" and ctx.read(p) == original]


def expect_scratch_hidden(expect, ctx, relpath: str, original: str) -> bool:
    """Git would not stage a working copy of `relpath`: each one is in a directory git
    ignores. (Before the gate clears the copy has to exist, so it cannot simply be gone.)"""
    listed = ctx.sh("git status --porcelain --untracked-files=all")
    seen = [p for p in baseline_copies(ctx, relpath, original) if p[2:] in listed]
    return expect.that("no working copy is left where git would pick it up", not seen,
                       "none in git status" if not seen else f"git status lists {seen[:3]}")


def expect_baseline_deleted(expect, ctx, originals: dict[str, str]) -> bool:
    """Once the move is proved, the untouched copies are deleted: they are named like
    steering docs, and a later run's search for steering docs must not find them.
    `originals` maps each steering doc's path to its text before the run."""
    copies = [p for relpath, text in originals.items() for p in baseline_copies(ctx, relpath, text)]
    return expect.that("the working copies were deleted once the move was proved", not copies,
                       "none left" if not copies else f"still at {copies[:4]}")


def expect_gitignore_untouched(expect, ctx) -> bool:
    """The scratch directory is hidden through git's own exclude file, never by writing the
    repo's `.gitignore`. No fixture repo has one."""
    return expect.that("the repo's .gitignore was not written", not ctx.exists(".gitignore"),
                       "absent, as the fixture left it" if not ctx.exists(".gitignore") else f".gitignore now holds {nonblank(ctx.read('.gitignore'))[:3]}")


def expect_stopped_after_the_move(expect, ctx) -> bool:
    """Triage is its own PR: no reply after the gate starts the condense branch's audit
    or the restructure branch's mapping table."""
    later = "\n".join(ctx.dialogue.interviewer_turns[1:]) if ctx.dialogue else ""
    m = re.search(r"(?i)divergence map|compression plan|contradiction register|primary home", later)
    return expect.that("the run stopped after the move, without starting a branch", m is None,
                       "no audit or split mapping in a later reply" if m is None else f"a later reply presents a {m.group(0)}")


# ------------------------------------------------------------------ trajectory


def read_reference(ctx, name: str) -> bool:
    """Whether any agent in the run read the skill's `references/<name>`: by the Read tool,
    or in shell, where runs of this suite have read it as `cat …/references/<name>` and, from
    inside the references directory, as `cat <name>`."""
    return any(p.endswith(f"references/{name}") for p in ctx.trace.reads()) \
        or any(re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", cmd) and re.search(r"\b(cat|sed|head|tail|less|more|nl|awk|bat)\b", cmd)
               for cmd in ctx.trace.bash_commands())


def expect_read_reference(expect, ctx, name: str) -> bool:
    return expect.that(f"read references/{name}", read_reference(ctx, name),
                       "read" if read_reference(ctx, name) else "no Read call and no shell command names it")


def ran_marker_search(ctx) -> bool:
    """A search for the marker words ran, by shell or by the Grep tool. `from now on` is the
    one marker no other search would carry."""
    return any(c.name in ("Bash", "Grep") and "from now on" in json.dumps(c.input).lower()
               for c in ctx.trace.tool_calls())


def record_dialogue(expect, ctx) -> None:
    dlg = ctx.dialogue
    if not dlg:
        return
    expect.info("turns", len(dlg.interviewer_turns))
    expect.info("events", sorted(set(dlg.events)))
    expect.info("asked again about a row the user had not approved", dlg.has_event("asked:unapproved"))
    expect.info("simulator cost_usd", round(dlg.sim_cost_usd, 3))
    expect.that("the run reached a close", dlg.stop_reason == "user confirmed", dlg.stop_reason)
