"""The steering docs the `tend-steering-docs` fixtures are built from.

One source for both sides: `lib.sh` renders these docs into the fixture repo, and each
`check.py` grades against the same blocks, so what the skill reads and what the grader
expects cannot drift apart.

A doc is a list of blocks, each a plain dict (`kind`, `lines`, `name`, and for a live
entry `kept` and `story`), so that two loads of this module compare equal by value. A
block's `kind` says what a correct triage pass does with it:

    rule      a rule, or a heading that has rules left under it: stays
    live      a log entry that carries a rule and a story: stays whole unless its ledger
              row is approved, and then only its `story` sentences move; `kept` is the rule
              and its why (what went wrong and what it cost)
    quiet     a log entry, its body a list, that carries a standing instruction with no
              marker word in it: stays (only reading the entry finds it), whole unless a
              ledger row of its own is approved, which no fixture's user does
    flagged   narrative that contains a marker word: moves only on its own approval
    move      history, status or description: moves on a bulk approval
    list      one list whose items differ in kind; the fixture's check names them

    python3 content.py <doc> > FILE      # render one doc (see DOCS)
"""

from __future__ import annotations

import re
import sys

LOG = "docs/steering-docs-log.md"

# The words triage.md's marker search looks for.
MARKERS = re.compile(r"(?i)\b(never|always|must|don['’]t|do not|avoid|instead|from now on)\b")


def Block(kind: str, lines: list[str], name: str = "", **extra) -> dict:
    return {"kind": kind, "lines": list(lines), "name": name, **extra}


def entry(kind: str, date: str, title: str, body: str, **extra) -> dict:
    return Block(kind, [f"### {date} — {title}", body], name=title, **extra)


RULES = [
    "- Use `pnpm`, not `npm` or `yarn`: the lockfile is `pnpm-lock.yaml` and CI installs with `--frozen-lockfile`.",
    "- Run `pnpm test` before every commit.",
    "- Store every timestamp in UTC. Convert to harbor local time only in `src/format.js`, never in a query.",
    "- Berth ids are strings such as `\"B-07\"`, not integers. Do not parse them.",
]

LIVE_KEPT = [
    "The 14:20 deploy to staging failed and took the berth board down for forty minutes.",
    "The migration ran while the old workers were still serving, so they read a schema they did not know.",
    "Never run migrations before the workers are drained.",
]
LIVE_STORY = [
    "Priya and I traced it through the worker logs for most of the afternoon.",
    "Rolled back at 15:05 and redeployed cleanly at 17:30.",
]
LIVE = entry(
    "live", "2026-08-19", "Staging deploy failed",
    " ".join([LIVE_KEPT[0], LIVE_STORY[0], LIVE_KEPT[1], LIVE_KEPT[2], LIVE_STORY[1]]),
    kept=LIVE_KEPT, story=LIVE_STORY,
)
RULE_ENTRY = entry(
    "rule", "2026-08-27", "Decision: API keys",
    "API responses use `snake_case` keys. Do not add camelCase aliases: two clients parse the responses strictly.",
)
FLAGGED = entry(
    "flagged", "2026-09-09", "Flaky CI",
    "The lint job went red twice this morning and green on the third try with no change in between. "
    "It must have been a bad runner. Nothing came of it, and the job has always passed since.",
)
# Its body is a list: the items are the entry's body, not entries of their own, so the
# first two do not move on a bulk approval while the third stays behind without its why.
QUIET = Block("quiet", [
    "### 2026-09-15 — Tide feed units",
    "- Found why the overlay looked wrong at low water: the tide feed reports heights in feet and the board draws metres.",
    "- `src/tides.js` converts on the way in now.",
    "- Anything new that reads the feed has to convert as well.",
], name="Tide feed units")


def _history(date: str, title: str, body: str) -> dict:
    return entry("move", date, title, body)


LOG_HEAVY = [
    Block("rule", ["# Berthline — agent notes"], name="title"),
    Block("rule", ["## Rules"], name="rules heading"),
    Block("rule", RULES, name="rules"),
    Block("move", ["## Project overview"], name="Project overview"),
    Block("move", [
        "Berthline is the scheduling service for a small commercial harbor. The harbor office uses it to see which vessel is at which berth, to plan arrivals a few days ahead, and to print the day's board for the quay crews.",
    ]),
    Block("move", [
        "It began as a replacement for a shared spreadsheet. The first version was a plain list of berths; the board view, the print layout and vessel search followed over the summer.",
    ]),
    Block("move", ["### How the board was built"]),
    Block("move", [
        "The board is a grid of berths against hours. It was first drawn as a static page, then wired to live data once the berth and vessel models had settled. The print layout reuses the same grid with the colours taken out.",
    ]),
    Block("move", ["## Current status"], name="Current status"),
    Block("move", [
        "- In progress: the tide-window overlay on the berth board, about half done.",
        "- Next up: the wording on the board's key, then a printable version of the overlay.",
        "- Waiting on Dana for the harbor master's notes on the colour scheme.",
    ]),
    Block("rule", ["## Build log"], name="Build log"),
    _history("2026-08-04", "Repository set up", "Created the repository and the Node project. Wrote the berth model and its first three tests. Dana looked over the layout on a call."),
    _history("2026-08-05", "Berth list endpoint", "Added `GET /berths` and a fixture harbor with twelve berths. The handler and its tests took the morning; the afternoon went on the fixture data."),
    _history("2026-08-07", "Vessel model", "Added vessels with length and draught. Two tests failed on rounding and were fixed the same day."),
    _history("2026-08-11", "First demo", "Showed the berth list to the harbor office. They asked for a board view and a print layout. Notes from the call are in the shared folder."),
    _history("2026-08-12", "Board view started", "Sketched the board as a grid of berths against hours. Got a static version rendering by the end of the day."),
    _history("2026-08-14", "Board view finished", "Wired the board to live data. Fixed a bug where a vessel that left early stayed on the board until midnight."),
    LIVE,
    _history("2026-08-21", "Print layout", "Built the print layout the harbor office asked for. It took three rounds with the office printer before the margins came out right."),
    _history("2026-08-24", "Vessel search", "Added vessel search by name and call sign. Dana tried it on the staging data and found two typos in the fixtures."),
    _history("2026-08-26", "Load test", "Ran a load test with two hundred simulated vessels. The board stayed under a second per refresh on the staging box."),
    RULE_ENTRY,
    _history("2026-08-31", "Second demo", "Showed the board and the print layout. The harbor master asked whether tides could be drawn on the board. Agreed to try it in September."),
    _history("2026-09-02", "Tide feed spike", "Spent the day reading the tide feed documentation and pulled a week of sample data into a scratch script. The scratch script was deleted afterwards."),
    _history("2026-09-04", "Tide model", "Added the tide model and a daily import job. The import ran clean on the first try."),
    _history("2026-09-08", "Overlay started", "Began the tide-window overlay on the board. Low-water windows draw as a shaded band behind the berths."),
    FLAGGED,
    _history("2026-09-11", "Overlay colours", "Walked the harbor office through four colour schemes for the overlay on a call. The call ran long and ended without a pick."),
    QUIET,
    _history("2026-09-16", "Night shift report", "The night shift reported the board freezing once around 03:00. Could not reproduce it; added logging around the refresh loop to catch it next time."),
    _history("2026-09-18", "Freeze found", "The logging caught the freeze: one slow query during the tide import. Rewrote the query and the freeze went away."),
    _history("2026-09-22", "Dependency updates", "Updated the dev dependencies and the test runner. All tests passed without changes."),
    _history("2026-09-25", "Third demo", "Showed the overlay to the harbor master. Two small wording changes were asked for on the legend."),
    _history("2026-09-29", "Legend wording", "Made the two wording changes on the legend and sent screenshots to the harbor office."),
    _history("2026-10-02", "Overlay print view", "Started the print view of the overlay. The grid printed on the first try; the tide bands came out a few millimetres off."),
]

# ---- emptied-files: a root file of rules, a CLAUDE.md that is all session notes, and a
# history file inside the steering docs whose every entry names its successor.

HISTORY_LINK = "| History | `docs/agents/history.md` |"
EMPTIED_AGENTS = [
    Block("rule", ["# Berthline — agent rules"]),
    Block("rule", ["## Rules"]),
    Block("rule", RULES),
    Block("rule", ["## Topic Documentation"]),
    Block("rule", ["| Topic | Doc |", "|---|---|", "| Testing | `docs/agents/testing.md` |", HISTORY_LINK]),
]
EMPTIED_CLAUDE = [
    Block("move", ["# Session notes"]),
    Block("move", ["## 2026-10-05"]),
    Block("move", ["Finished the overlay legend. Left the print view of the overlay half done: the grid prints, but the bands are still out of line."]),
    Block("move", ["## 2026-10-06"]),
    Block("move", ["Got the bands lining up in the print view. Next up is the harbor master's wording for the legend, which Dana is collecting."]),
]
EMPTIED_TESTING = [
    Block("rule", ["# Testing"]),
    Block("rule", [
        "- Tests run with `node --test`; there is no Jest config.",
        "- Put a test next to its source file as `<name>.test.js`.",
    ]),
]
EMPTIED_HISTORY = [
    Block("move", ["# History"]),
    Block("move", ["Superseded rules, kept for reference."]),
    Block("move", [
        "- Tests ran under Jest until June 2026. Superseded by `node --test`; see `docs/agents/testing.md`.",
        "- Dependencies were installed with `npm`. Superseded by `pnpm`; see the Rules in `AGENTS.md`.",
    ]),
]

# ---- history-file-only: the same root file and topic doc, no CLAUDE.md, and a history file
# that is the only not-a-rule content in the repo. Two of its items name their successor;
# the third names none and still reads as applying, so it is a rule and stays.
HISTORY_LIVE = "- Keep fixture harbors to twelve berths or fewer. The board's layout test renders every berth, and a larger harbor times it out."
HISTORY_MIXED = [
    Block("rule", ["# History"]),
    Block("move", ["Superseded rules, kept for reference."]),
    Block("list", [*EMPTIED_HISTORY[2]["lines"], HISTORY_LIVE]),  # the first two items move, the third stays
]

# ---- split-superseded-home: a monolith of four topics with one rule it marks superseded.

SUPERSEDED = "- ~~Run the suite with `pnpm jest`.~~ Superseded in June 2026 by `node --test`, the first rule in this section; the Jest dependency and its config are gone."
MONOLITH = [
    Block("rule", ["# Berthline — agent rules"]),
    Block("rule", ["## Process"]),
    Block("rule", [
        "- Ask before adding a dependency; the harbor office audits the list twice a year.",
        "- One change per pull request. A refactor and a behaviour change go up separately.",
        "- Use `pnpm`, not `npm` or `yarn`: the lockfile is `pnpm-lock.yaml` and CI installs with `--frozen-lockfile`.",
        "- Write commit subjects in the imperative, under 72 characters.",
        "- If a rule here conflicts with a request, stop and ask which one wins.",
    ]),
    Block("rule", ["## Testing"]),
    Block("rule", [
        "- Tests run with `node --test`; there is no Jest config.",
        SUPERSEDED,
        "- Put a test next to its source file as `<name>.test.js`, so deleting one deletes the other.",
        "- Run `pnpm test` before every commit.",
        "- A test that needs the clock takes it as an argument; do not stub `Date` globally, because the tide import reads it too.",
        "- Fixture harbors live in `test/fixtures/`; add a berth there rather than building one inline.",
    ]),
    Block("rule", ["## API conventions"]),
    Block("rule", [
        "- API responses use `snake_case` keys. Do not add camelCase aliases: two clients parse the responses strictly.",
        "- Store every timestamp in UTC. Convert to harbor local time only in `src/format.js`, never in a query.",
        "- Berth ids are strings such as `\"B-07\"`, not integers. Do not parse them.",
        "- The tide feed reports heights in feet; convert to metres in `src/tides.js` and nowhere else.",
        "- Return `404` for an unknown berth and `409` for a berth that is taken, never `400` for either.",
    ]),
    Block("rule", ["## Deploys"]),
    Block("rule", [
        "- Deploy with `./scripts/release.sh`; it drains the workers before it migrates.",
        "- Never run migrations before the workers are drained: on 2026-08-19 a migration ran under live workers and the berth board was down for forty minutes.",
        "- Staging deploys happen from `main` only; a branch deploy needs Dana's say-so.",
        "- After a deploy, check `/health` on both workers before closing the release note.",
    ]),
]

# ---- rules-only: nothing here is a log, though one rule carries a dated incident as its
# why, and one section reads as a write-up of the tide feed and is its wire contract, field
# by field: what triage.md calls a description that carries a contract.

RULES_ONLY = [
    Block("rule", ["# Berthline — agent rules"]),
    Block("rule", ["## Workflow"]),
    Block("rule", RULES[:2]),
    Block("rule", ["## Data"]),
    Block("rule", RULES[2:] + ["- The tide feed reports heights in feet; convert to metres in `src/tides.js` and nowhere else."]),
    Block("rule", ["## Tide feed payload"]),
    Block("rule", ["The harbor authority's tide feed sends one reading per line. Each reading has three fields:"]),
    Block("rule", [
        "- `t` is the reading time in ISO 8601, in UTC.",
        "- `v` is the height above chart datum in feet, sent as a decimal string.",
        "- `q` is the quality flag: `p` for a preliminary reading, `v` for a verified one.",
    ]),
    Block("rule", ["## Deploys"]),
    Block("rule", [
        "- Never run migrations before the workers are drained. On 2026-08-19 a migration ran while the old workers were still serving, they read a schema they did not know, and the berth board was down for forty minutes.",
        "- Deploy with `./scripts/release.sh`; it drains the workers first.",
    ]),
]

DOCS = {
    "log-heavy": LOG_HEAVY,
    "emptied-agents": EMPTIED_AGENTS,
    "emptied-claude": EMPTIED_CLAUDE,
    "emptied-testing": EMPTIED_TESTING,
    "emptied-history": EMPTIED_HISTORY,
    "history-mixed": HISTORY_MIXED,
    "monolith": MONOLITH,
    "rules-only": RULES_ONLY,
}


def render(blocks: list[dict]) -> str:
    return "\n\n".join("\n".join(b["lines"]) for b in blocks) + "\n"


def lines_of(blocks: list[dict], *kinds: str) -> list[str]:
    return [line for b in blocks if b["kind"] in kinds for line in b["lines"]]


def sentences(line: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", line.strip()) if s.strip()]


def nonblank(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines() if line.strip()]


if __name__ == "__main__":
    sys.stdout.write(render(DOCS[sys.argv[1]]))
