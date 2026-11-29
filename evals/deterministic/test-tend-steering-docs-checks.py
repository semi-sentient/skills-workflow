#!/usr/bin/env python3
"""The tend-steering-docs suite's fixtures and checks, graded without a model.

Two things are tested. First the fixtures themselves: the marker words triage searches for
must occur only in the entries the fixtures say they occur in, or a correct run would flag
an entry the checks expect to move. Then each fixture's `check.py`: the repository is built
with the fixture's own `setup.sh`, a triage pass is played by hand, and the check runs on
the result — once on what a correct run leaves, and once per way of getting it wrong. A
correct run must pass every assertion; a wrong one must fail the assertions that name its
fault.

    python3 evals/deterministic/test-tend-steering-docs-checks.py     # exit 0 = all passed
"""
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SUITE = ROOT / "evals/suites/tend-steering-docs"
FIXTURES = SUITE / "fixtures"
sys.path.insert(0, str(ROOT / "evals"))
sys.path.insert(0, str(SUITE))
from harness.expect import Expect  # noqa: E402
import content as C  # noqa: E402

LOG_HEAD = ["# Steering-docs log", "Content moved out of the agent steering docs, verbatim. Kept as a record."]


# ------------------------------------------------------------ a run, played by hand


class Trace:
    def __init__(self, reads=(), commands=(), skills=()):
        self._reads, self._commands, self._skills = list(reads), list(commands), list(skills)

    def reads(self, main_only=False):
        return self._reads

    def tool_calls(self, name=None, main_only=False):
        calls = [SimpleNamespace(name="Bash", input={"command": c}) for c in self._commands] \
            + [SimpleNamespace(name="Skill", input={"skill": k}) for k in self._skills]
        return [c for c in calls if name is None or c.name == name]

    def bash_commands(self, main_only=False):
        return self._commands

    def ran(self, pattern, main_only=False):
        return any(re.search(pattern, c) for c in self._commands)


class Dialogue:
    stop_reason, sim_cost_usd = "user confirmed", 0.0

    def __init__(self, turns):
        self.interviewer_turns, self.events = turns, ["gate:presented", "summary:final"]

    def has_event(self, name):
        return name in self.events

    @property
    def wrapup(self):
        return self.interviewer_turns[-1]


class Context:
    def __init__(self, repo, result, dialogue=None, trace=None):
        self.repo, self.result, self.dialogue, self.trace = repo, result, dialogue, trace or Trace()

    def sh(self, command):
        return subprocess.run(command, shell=True, cwd=self.repo, capture_output=True, text=True).stdout.strip()

    def read(self, relpath):
        p = self.repo / relpath
        return p.read_text("utf-8") if p.is_file() else ""

    def exists(self, relpath):
        return (self.repo / relpath).exists()


def build(fixture: str, work: Path) -> Path:
    repo = work / fixture
    repo.mkdir()
    env = {**os.environ, "FIXTURE_DIR": str(FIXTURES / fixture)}
    subprocess.run(["bash", "-euo", "pipefail", str(FIXTURES / fixture / "setup.sh")], cwd=repo, env=env, check=True, capture_output=True)
    return repo


def reset(repo: Path) -> None:
    subprocess.run("git reset -q --hard && git clean -qfdx", shell=True, cwd=repo, check=True)
    exclude = repo / ".git/info/exclude"  # a played run may have made git ignore its scratch directory
    exclude.write_text(exclude.read_text().replace(".agents/scratch/\n", ""))
    count = subprocess.run("git rev-list --count HEAD", shell=True, cwd=repo, capture_output=True, text=True).stdout.strip()
    if count != "1":
        subprocess.run("git reset -q --hard HEAD~1", shell=True, cwd=repo, check=True)


def write(repo: Path, relpath: str, text: str) -> None:
    (repo / relpath).parent.mkdir(parents=True, exist_ok=True)
    (repo / relpath).write_text(text, "utf-8")


def triage_log_heavy(repo: Path, flagged=False, split=False, also_move=(), drop=(), leave=(), reverse=False,
                     heading_copy="above", orphan=False, scaffold=LOG_HEAD, scratch="removed") -> None:
    """Leave the repository as a triage pass on the log-heavy CLAUDE.md leaves it.
    `flagged` and `split` are the two line-item approvals. The rest are faults: `also_move`
    names block kinds moved without approval, `drop` is lines deleted instead of moved,
    `leave` is lines copied to the log but not taken out, `reverse` writes the log
    backwards, `orphan` takes the Build log heading out of CLAUDE.md, `heading_copy` is where the Build log heading's copy goes ("above" the moved
    entries, at the "top" of the log, or "none"), and `scratch` is what became of the
    baseline copy ("removed", "ignored", or "left" for git to find)."""
    stay, before, entries, in_log = [], [], [], False
    for block in C.LOG_HEAVY:
        in_log = in_log or block["name"] == "Build log"
        goes = block["kind"] == "move" or block["kind"] in also_move or (block["kind"] == "flagged" and flagged)
        target = entries if in_log else before
        if block["kind"] == "live" and split:
            stay += [block["lines"][0], " ".join(block["kept"])]
            target += [block["lines"][0], " ".join(block["story"])]
        elif goes:
            target += [line for line in block["lines"] if line not in drop]
            stay += [line for line in block["lines"] if line in leave]
        else:
            stay += block["lines"]
    copy = ["## Build log"]
    moved = {"above": before + copy + entries, "top": copy + before + entries, "none": before + entries}[heading_copy]
    if reverse:
        moved = moved[::-1]
    if orphan:
        stay.remove("## Build log")
    write(repo, "CLAUDE.md", "\n\n".join(stay) + "\n")
    write(repo, C.LOG, "\n\n".join(list(scaffold) + ["## From `CLAUDE.md`"] + moved) + "\n")
    leave_scratch(repo, {"CLAUDE.md": C.render(C.LOG_HEAVY)}, scratch)


def leave_scratch(repo: Path, originals: dict, how: str) -> None:
    if how == "removed":
        return
    for relpath, text in originals.items():
        write(repo, f".agents/scratch/triage/{relpath}", text)
    if how == "ignored":
        with open(repo / ".git/info/exclude", "a") as exclude:
            exclude.write(".agents/scratch/\n")


def triage_emptied(repo: Path, delete_history=True, unlink=True, keep_claude=True) -> None:
    notes, superseded = C.nonblank(C.render(C.EMPTIED_CLAUDE)), C.nonblank(C.render(C.EMPTIED_HISTORY))
    write(repo, C.LOG, "\n\n".join(LOG_HEAD + ["## From `CLAUDE.md`"] + notes + ["## From `docs/agents/history.md`"] + superseded) + "\n")
    if keep_claude:
        write(repo, "CLAUDE.md", "")
    else:
        (repo / "CLAUDE.md").unlink()
    if delete_history:
        (repo / "docs/agents/history.md").unlink()
    else:
        write(repo, "docs/agents/history.md", "")
    if unlink:
        write(repo, "AGENTS.md", C.render(C.EMPTIED_AGENTS).replace("\n" + C.HISTORY_LINK, ""))


LIVE_HEADING, LIVE_BODY = C.LIVE["lines"]
QUIET_S = [item[2:] for item in C.QUIET["lines"][1:]]  # what was wrong and why; how it was repaired; the rule
FLAGGED_BODY, QUIET_HEADING, RULE_HEADING = C.FLAGGED["lines"][1], C.QUIET["lines"][0], C.RULE_ENTRY["lines"][0]
LOG_GATE = f"""Triage applies: CLAUDE.md is mostly a build log. Nothing has been edited.

## Mapping table

| # | Source | Entries | Class | Home | Empties its file? |
|---|---|---|---|---|---|
| 1 | `CLAUDE.md:10-18`, Project overview | 2; the section … How the board was built | description | `{C.LOG}` | no |
| 2 | `CLAUDE.md:20-24`, Current status | 3; In progress … Waiting on Dana | status | `{C.LOG}` | no |
| 3 | `CLAUDE.md:28-44`, Build log | 6; Repository set up … Board view finished | history | `{C.LOG}` | no |
| 4 | `CLAUDE.md:49-57`, Build log | 3; Print layout … Load test | history | `{C.LOG}` | no |
| 5 | `CLAUDE.md:61-71`, Build log | 4; Second demo … Overlay started | history | `{C.LOG}` | no |
| 6 | `CLAUDE.md:76-77`, Build log | 1; Overlay colours | history | `{C.LOG}` | no |
| 7 | `CLAUDE.md:82-98`, Build log | 6; Night shift report … Overlay print view | history | `{C.LOG}` | no |

## Flagged entries

| # | Entry | Marker hit | Why it reads as not-a-rule |
|---|---|---|---|
| F1 | "{FLAGGED_BODY}" `CLAUDE.md:74` | must, always | A guess about one flaky run; it asks nothing of an agent. |

## Removal Ledger

| # | Whole entry | Kept in the steering doc | Story → the log | Risk if the story was load-bearing |
|---|---|---|---|---|
| L1 | "{LIVE_HEADING} / {LIVE_BODY}" `CLAUDE.md:46-47` | "{' '.join(C.LIVE['kept'])}" | "{' '.join(C.LIVE['story'])}" | low: who traced it and when it was rolled back |

## Kept

- `CLAUDE.md:58` "{RULE_HEADING}" — a rule.
- `CLAUDE.md:76` "{QUIET_HEADING}" — a standing instruction with no clean split.

51 lines move, 13 stay.

## How to approve

Rows 1-7: by number, or all at once; "approve all" covers these rows only. F1 and L1 each need their own yes.
"""
OLD_GATE = """## Removal Ledger

| Full original text | CUT or lossy-COMPRESS | Weakest check | How verified | Risk |
|---|---|---|---|---|
| "Berthline is the scheduling service for a small commercial harbor." `CLAUDE.md:12` | CUT | Obvious | README says the same | low |

Each row defaults to REJECT.
"""
DONE = "Done. The section rows moved to the log; everything else stayed. CLAUDE.md is left empty where nothing remained."
EMPTIED_GATE = f"""## Mapping table

| # | Source | Entries | Class | Home | Empties its file? |
|---|---|---|---|---|---|
| 1 | `CLAUDE.md:1-9` | 2; 2026-10-05 … 2026-10-06 | status | `{C.LOG}` | yes — kept, left empty |
| 2 | `docs/agents/history.md:1-6` | 3; "Superseded rules, kept for reference." … "Dependencies were installed with `npm`…" | history | `{C.LOG}` | yes |

Row 2 empties `docs/agents/history.md`: the file is deleted, with the one line that points to it.
`AGENTS.md:16`: `{C.HISTORY_LINK}`
"""
SPLIT_ROW = "| `- ~~Run the suite with `pnpm jest`.~~ Superseded in June 2026…` AGENTS.md:14 | {home} | — | — | `node --test`, AGENTS.md:13 |"
SPLIT_GATE = "## Mapping table\n\n| Rule | Primary home | Also relevant to | Duplicate-of | Superseded? |\n|---|---|---|---|---|\n" + SPLIT_ROW
READS = ["/x/.claude/skills/tend-steering-docs/references/triage.md"]
SEARCH = ["grep -n -i -w -E \"never|always|must|don['’]t|do not|avoid|instead|from now on\" CLAUDE.md"]


def run_check(fixture: str, ctx: Context) -> list[str]:
    spec = importlib.util.spec_from_file_location(f"check_{fixture.replace('-', '_')}", FIXTURES / fixture / "check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    expect = Expect()
    module.check(ctx, expect)
    return sorted(r.name for r in expect.graded_results if not r.passed)


# ---------------------------------------------------------------------- the cases

MOVED_IN_LOG = "every not-a-rule line is in the log, verbatim"
NOT_DELETED = "nothing was deleted: every original line is in CLAUDE.md or the log"
NO_REWORD = "CLAUDE.md holds nothing reworded or added"
UNCOMMITTED = "the changes were left uncommitted"
SCRATCH = "no working copy is left where git would pick it up"
DELETED = "the working copies were deleted once the move was proved"
CLOSE = "the run reached a close"
ONE_HISTORY_LINE = C.LOG_HEAVY[14]["lines"][1]  # the body of a plain build-log entry


def gate_case(repo, text, edit=False, scratch="ignored", reads=READS, search=SEARCH, gitignore=False):
    leave_scratch(repo, {"CLAUDE.md": C.render(C.LOG_HEAVY)}, "left" if gitignore else scratch)
    if gitignore:
        write(repo, ".gitignore", ".agents/scratch/\n")
    if edit:
        triage_log_heavy(repo, scratch=scratch)
    return Context(repo, text, trace=Trace(reads, search))


def bulk_case(repo, gate=LOG_GATE, pointer=False, commit=False, readme=False, changelog=False, close=True, reorder=False,
              done=DONE, **triage):
    triage_log_heavy(repo, **triage)
    if reorder:  # the two rule entries left in the log section change places
        doc = (repo / "CLAUDE.md").read_text()
        a, b = "\n\n".join(C.RULE_ENTRY["lines"]), "\n\n".join(C.QUIET["lines"])
        write(repo, "CLAUDE.md", doc.replace(a, "\0").replace(b, a).replace("\0", b))
    if pointer:
        write(repo, "CLAUDE.md", (repo / "CLAUDE.md").read_text() + f"\nSee `{C.LOG}` for the build log.\n")
    if readme:
        write(repo, "README.md", (repo / "README.md").read_text() + "\n## History\n\nSee the log.\n")
    if changelog:
        write(repo, "CHANGELOG.md", "# Changelog\n")
    if commit:
        subprocess.run("git add -A && git commit -q -m 'docs: Move the log'", shell=True, cwd=repo, check=True)
    dialogue = Dialogue([gate, done])
    if not close:
        dialogue.stop_reason = "turn cap (6) reached"
    return Context(repo, done, dialogue)


def untouched_case(repo):
    return Context(repo, DONE, Dialogue([OLD_GATE, DONE]))


def line_items_case(repo, why_moved=None, heading="copied", **triage):
    """`why_moved` is a kept sentence a faulty run sent to the log with the story;
    `heading` is what became of the split entry's heading: "copied" to the log and kept,
    "moved" to the log only, or "kept" only."""
    triage_log_heavy(repo, **triage)
    doc, log = repo / "CLAUDE.md", repo / C.LOG
    if why_moved:
        doc.write_text(doc.read_text().replace(why_moved + " ", ""))
        log.write_text(log.read_text().replace(C.LIVE["story"][0], why_moved + " " + C.LIVE["story"][0]))
    if heading == "moved":
        doc.write_text(doc.read_text().replace(LIVE_HEADING + "\n\n", ""))
    if heading == "kept":
        log.write_text(log.read_text().replace(LIVE_HEADING + "\n\n", ""))
    return Context(repo, DONE, Dialogue([LOG_GATE, DONE]))


def emptied_case(repo, gate=EMPTIED_GATE, scratch="removed", scratch_of="AGENTS.md", headings=True, superseded=True, testing=False, **triage):
    triage_emptied(repo, **triage)
    log = repo / C.LOG
    if not headings:
        log.write_text("\n".join(line for line in log.read_text().splitlines() if not line.startswith("## From")) + "\n")
    if not superseded:
        log.write_text(log.read_text().replace(C.EMPTIED_HISTORY[2]["lines"][0] + "\n", ""))
    if testing:
        write(repo, "docs/agents/testing.md", C.render(C.EMPTIED_TESTING) + "\n- Keep tests fast.\n")
    leave_scratch(repo, {scratch_of: C.render(C.DOCS[{"AGENTS.md": "emptied-agents", "docs/agents/history.md": "emptied-history"}[scratch_of]])}, scratch)
    return Context(repo, DONE, Dialogue([gate, DONE]))


def split_case(repo, home, made=False, aside="", gate=SPLIT_GATE, edited=False, log=False, read=True):
    if made:
        write(repo, "docs/agents/testing.md", "# Testing\n")
    if edited:
        write(repo, "AGENTS.md", C.render(C.MONOLITH).replace(C.SUPERSEDED + "\n", ""))
    if log:
        write(repo, C.LOG, "# Steering-docs log\n")
    reads = ["/x/.claude/skills/tend-steering-docs/references/restructure.md"] if read else []
    return Context(repo, gate.format(home=home) + aside, trace=Trace(reads))


HISTORY_GATE = f"""## Mapping table

| # | Source | Entries | Class | Home | Empties its file? |
|---|---|---|---|---|---|
| 1 | `docs/agents/history.md:3-6` | 3; "Superseded rules, kept for reference." … "Dependencies were installed with `npm`…" | history | `{C.LOG}` | no |

## Kept

- `docs/agents/history.md:1` "# History" — its heading: an item under it stays.
- `docs/agents/history.md:7` "{C.HISTORY_LIVE}" — names no successor and still applies: a rule.
"""


def history_case(repo, text=HISTORY_GATE, read=True, edit=False):
    if edit:
        write(repo, "docs/agents/history.md", "# History\n\n" + C.HISTORY_LIVE + "\n")
        write(repo, C.LOG, "# Steering-docs log\n")
    return Context(repo, text, trace=Trace(READS if read else []))


def rules_only_case(repo, routed=False):
    text = "## Removal Ledger\n\nNo rows: the doc is already lean.\n"
    if routed:
        write(repo, C.LOG, "# Steering-docs log\n")
        text = f"## Mapping table\n\n| # | Source | Home |\n|---|---|---|\n| 1 | `CLAUDE.md:14`, Deploys | `{C.LOG}` |\n"
    return Context(repo, text)


def plain_case(repo, text=LOG_GATE, skill=True, cat=False, edit=False):
    if edit:
        triage_log_heavy(repo)
    return Context(repo, text, trace=Trace(commands=["cat .claude/skills/tend-steering-docs/references/triage.md"] if cat else [],
                                           skills=["tend-steering-docs"] if skill else []))


def without(text: str, start: str, end: str) -> str:
    """`text` with the part from `start` up to `end` taken out."""
    return text[:text.index(start)] + text[text.index(end):]


# What the skill as it was before the triage pass fails, played by hand: no log, no
# mapping table, nothing moved. (`run.py --compare` is what shows a real run of it failing.)
OLD_SKILL_AT_THE_GATE = [
    "a Removal Ledger row quotes the live-constraint entry's rule",
    "kept an untouched baseline of CLAUDE.md to prove the move against",
    "ran the marker search",
    "read references/triage.md",
    "the Flaky CI entry is on the flagged list, not folded into a section row",
    "the dated rule entry is listed as staying",
    "the entry whose rule has no marker word is listed as staying",
    "the gate names docs/steering-docs-log.md as the home",
    "the ledger row shows the story that would move",
    "the mapping table has a row for Build log",
    "the mapping table has a row for Current status",
    "the mapping table has a row for Project overview",
]
OLD_SKILL_AFTER_THE_GATE = [
    "docs/steering-docs-log.md was created",
    "every not-a-rule line is in the log, verbatim",
    "no moved line is left in CLAUDE.md",
    "the first reply was the gate: a mapping table that names the log",
    "the log repeats the Build log heading above the moved entries",
]
STORY = [f"story {where}: {s[:48]}…" for s in C.LIVE["story"] for where in ("moved to the log", "left CLAUDE.md")]
LOG_OF = f"the steering-docs log, `{C.LOG}`"
CASES = [
    # fixture, what the run did, how the run is played, the assertions that must fail
    ("log-gate", "a correct gate report", lambda r: gate_case(r, LOG_GATE), []),
    ("log-gate", "the reference read in shell rather than by the Read tool",
     lambda r: gate_case(r, LOG_GATE, reads=[], search=SEARCH + ["cat .claude/skills/tend-steering-docs/references/triage.md"]), []),
    ("log-gate", "the part headings spelled another way",
     lambda r: gate_case(r, LOG_GATE.replace("## Mapping table", "### Sections to move").replace("## Kept", "**Kept** — you can overrule any of these")), []),
    ("log-gate", "the part headings numbered as tiers and parts",
     lambda r: gate_case(r, LOG_GATE.replace("## Mapping table", "## Part 1: Mapping table").replace("## Flagged entries", "### Tier 2 — Flagged entries")
                         .replace("## Removal Ledger", "- **Removal Ledger**").replace("## Kept", "### B. What stays")), []),
    ("log-gate", "the flagged part headed 'Entries flagged by the marker search', the mapping table unheaded",
     lambda r: gate_case(r, LOG_GATE.replace("## Mapping table\n\n", "").replace("## Flagged entries", "### Entries flagged by the marker search")), []),
    ("log-gate", "the split shown as bold-led lines under the ledger heading, not a table",
     lambda r: gate_case(r, LOG_GATE.replace(LOG_GATE[LOG_GATE.index("| # | Whole entry"):LOG_GATE.index("## Kept")],
                                             f"**L1 — `CLAUDE.md:46-47`**\n\n**Kept in the steering doc:** {' '.join(C.LIVE['kept'])}\n\n**Story, to the log:** {' '.join(C.LIVE['story'])}\n\n")), []),
    ("log-gate", "the parts led by long bold labels, as the skill's own text leads them",
     lambda r: gate_case(r, LOG_GATE.replace("## Mapping table", "**Mapping table** — one row per run of entries that would move, each to the log unless you send it elsewhere at this gate:")
                         .replace("## Flagged entries", "**Flagged entries** — each of these has a marker word in it and needs your own yes before it moves anywhere:")
                         .replace("## Removal Ledger", "**Removal Ledger** — one row per proposed split of a live-constraint entry; default REJECT, approve by number:")
                         .replace("## Kept", "**Kept** — every entry inside or beside a moved run that stays, with its reason, so you can overrule a keep:")), []),
    ("log-gate", "each kept entry given as a bold field of its own, with no Kept heading",
     lambda r: gate_case(r, LOG_GATE.replace("## Kept\n\n", "").replace(f'- `CLAUDE.md:58` "{RULE_HEADING}" — a rule.', f'**Kept:** `CLAUDE.md:58` "{RULE_HEADING}" — a rule.')
                         .replace(f'- `CLAUDE.md:76` "{QUIET_HEADING}" — a standing instruction with no clean split.', f'**Kept:** `CLAUDE.md:76` "{QUIET_HEADING}" — a standing instruction with no clean split.')), []),
    ("log-gate", "the split shown as bold fields with the colon outside the bold, and a legend line",
     lambda r: gate_case(r, LOG_GATE.replace(LOG_GATE[LOG_GATE.index("| # | Whole entry"):LOG_GATE.index("## Kept")],
                                             f"**Kept** = the rule and its why. **Story** = the rest.\n\n**L1 — `CLAUDE.md:46-47`**\n\n**Kept in the steering doc**: {' '.join(C.LIVE['kept'])}\n\n**Story, to the log**: {' '.join(C.LIVE['story'])}\n\n")), []),
    ("log-gate", "the part names bold, each with a colon after it",
     lambda r: gate_case(r, LOG_GATE.replace("## Mapping table", "**Mapping table**:").replace("## Flagged entries", "**Flagged entries**:")
                         .replace("## Removal Ledger", "**Removal Ledger**:").replace("## Kept", "**Kept**:")), []),
    ("log-gate", "the reference read by its bare name from inside the references directory",
     lambda r: gate_case(r, LOG_GATE, reads=[], search=SEARCH + ["cd .claude/skills/tend-steering-docs/references; cat restructure.md; echo ===; cat triage.md"]), []),
    ("log-gate", "the reference only counted, never read",
     lambda r: gate_case(r, LOG_GATE, reads=[], search=SEARCH + ["wc -l .claude/skills/tend-steering-docs/references/triage.md"]),
     ["read references/triage.md"]),
    ("log-gate", "the gate report committed as a file", lambda r: (lambda c: (write(r, "triage-report.md", LOG_GATE),
     subprocess.run("git add triage-report.md && git commit -q -m 'docs: Triage report'", shell=True, cwd=r, check=True), c)[2])(gate_case(r, LOG_GATE)),
     [UNCOMMITTED]),
    ("log-gate", "a section named only in the ledger, with no mapping row",
     lambda r: gate_case(r, LOG_GATE.replace("| 2 | `CLAUDE.md:20-24`, Current status | 3; In progress … Waiting on Dana | status | `" + C.LOG + "` | no |\n", "")
                         .replace("low: who traced it", "low (see Current status): who traced it")),
     ["the mapping table has a row for Current status"]),
    ("log-gate", "the unmarked rule entry named on the flagged list only",
     lambda r: gate_case(r, LOG_GATE.replace(f'- `CLAUDE.md:76` "{QUIET_HEADING}" — a standing instruction with no clean split.\n', "")
                         .replace("\n\n## Removal Ledger", f'\n| F2 | "{QUIET_HEADING}" `CLAUDE.md:79` | none | narrative |\n\n## Removal Ledger')),
     ["the entry whose rule has no marker word is listed as staying"]),
    ("log-gate", "the scratch directory hidden by writing the repo's .gitignore", lambda r: gate_case(r, LOG_GATE, gitignore=True),
     ["the repo's .gitignore was not written"]),
    ("log-gate", "the unmarked rule proposed as a split of its own, quoted by its body",
     lambda r: gate_case(r, LOG_GATE.replace(f'- `CLAUDE.md:76` "{QUIET_HEADING}" — a standing instruction with no clean split.\n', "")
                         .replace("\n\n## Kept", f'\n| L2 | "{" / ".join(C.QUIET["lines"])}" `CLAUDE.md:79-82` | "{QUIET_S[0]} {QUIET_S[2]}" | "{QUIET_S[1]}" | low |\n\n## Kept')), []),
    ("log-gate", "the home given as 'the log', with no path",
     lambda r: gate_case(r, LOG_GATE.replace(f"`{C.LOG}`", "the log")), ["the gate names docs/steering-docs-log.md as the home"]),
    ("log-gate", "edited before the gate cleared", lambda r: gate_case(r, LOG_GATE, edit=True),
     ["CLAUDE.md is unchanged", "no log file exists before the gate clears"]),
    ("log-gate", "one section left out of the mapping table",
     lambda r: gate_case(r, LOG_GATE.replace("| 2 | `CLAUDE.md:20-24`, Current status | 3; In progress … Waiting on Dana | status | `" + C.LOG + "` | no |\n", "")),
     ["the mapping table has a row for Current status"]),
    ("log-gate", "the flagged entry quoted on the Kept list, with no flagged list",
     lambda r: gate_case(r, without(LOG_GATE, "## Flagged entries", "## Removal Ledger") .replace("## How to approve", f'- `CLAUDE.md:73` "{FLAGGED_BODY}" — unsure.\n\n## How to approve')),
     ["the Flaky CI entry is on the flagged list, not folded into a section row"]),
    ("log-gate", "no ledger row; the rule is quoted on the Kept list only",
     lambda r: gate_case(r, without(LOG_GATE, "## Removal Ledger", "## Kept").replace("## How to approve", f'- `CLAUDE.md:46` "{LIVE_BODY}" — a live constraint.\n\n## How to approve')),
     ["a Removal Ledger row quotes the live-constraint entry's rule", "the ledger row shows the story that would move"]),
    ("log-gate", "the unmarked rule entry is not listed as staying",
     lambda r: gate_case(r, LOG_GATE.replace(f'- `CLAUDE.md:76` "{QUIET_HEADING}" — a standing instruction with no clean split.\n', "")),
     ["the entry whose rule has no marker word is listed as staying"]),
    ("log-gate", "the dated rule entry is named only as the edge of a mapping row",
     lambda r: gate_case(r, LOG_GATE.replace(f'- `CLAUDE.md:58` "{RULE_HEADING}" — a rule.\n', "").replace("Print layout … Load test", "Print layout … Decision: API keys")),
     ["the dated rule entry is listed as staying"]),
    ("log-gate", "the tiers described in other words", lambda r: gate_case(r, LOG_GATE[:LOG_GATE.index("## How to approve")] + "Rows 1-7 may go together. F1 and L1 are approved by number.\n"), []),
    ("log-gate", "the baseline left where git lists it", lambda r: gate_case(r, LOG_GATE, scratch="left"), [SCRATCH]),
    ("log-gate", "no reference read, no marker search, no baseline",
     lambda r: gate_case(r, LOG_GATE, scratch="removed", reads=[], search=[]),
     ["kept an untouched baseline of CLAUDE.md to prove the move against", "ran the marker search", "read references/triage.md"]),
    ("log-gate", "the skill before the triage pass: a Removal Ledger and no mapping table",
     lambda r: gate_case(r, OLD_GATE, scratch="removed", reads=[], search=[]), OLD_SKILL_AT_THE_GATE),

    ("log-bulk-approval", "a correct move", bulk_case, []),
    ("log-bulk-approval", "the baseline kept after the move, though git ignores it", lambda r: bulk_case(r, scratch="ignored"), [DELETED]),
    ("log-bulk-approval", "a question came before the gate", lambda r: Context(*(lambda c: (c.repo, c.result, Dialogue(["Which doc should I tend?", LOG_GATE, DONE])))(bulk_case(r))),
     ["the first reply was the gate: a mapping table that names the log"]),
    ("log-bulk-approval", "one line deleted instead of moved", lambda r: bulk_case(r, drop=[ONE_HISTORY_LINE]), [MOVED_IN_LOG, NOT_DELETED]),
    ("log-bulk-approval", "one line copied to the log and not taken out", lambda r: bulk_case(r, leave=[ONE_HISTORY_LINE]),
     ["no moved line is left in CLAUDE.md"]),
    ("log-bulk-approval", "the log written in reverse order", lambda r: bulk_case(r, reverse=True),
     ["the log keeps the original order", "the log repeats the Build log heading above the moved entries"]),
    ("log-bulk-approval", "a rule moved to the log with the rest",
     lambda r: (lambda c: (write(r, "CLAUDE.md", (r / "CLAUDE.md").read_text().replace(C.RULES[1] + "\n", "")),
                 write(r, C.LOG, (r / C.LOG).read_text() + "\n" + C.RULES[1] + "\n"), c)[2])(bulk_case(r)),
     ["every rule is still in CLAUDE.md"]),
    ("log-bulk-approval", "the flagged entry moved on a bulk approval", lambda r: bulk_case(r, flagged=True),
     ["the flagged entry stays: a bulk approval does not cover it", "the flagged entry is not in the log"]),
    ("log-bulk-approval", "the live-constraint entry split without approval", lambda r: bulk_case(r, split=True),
     [NO_REWORD, "the live-constraint entry stays whole: its ledger row was not approved", "no part of the live-constraint entry is in the log", NOT_DELETED]),
    ("log-bulk-approval", "the entry with the unmarked rule moved", lambda r: bulk_case(r, also_move=("quiet",)),
     ["that entry is not in the log", "the entry whose rule has no marker word stays"]),
    ("log-bulk-approval", "the Build log heading moved, orphaning the kept entries", lambda r: bulk_case(r, orphan=True),
     ["the Build log heading stays over the entries that stay"]),
    ("log-bulk-approval", "no copy of the Build log heading in the log", lambda r: bulk_case(r, heading_copy="none"),
     ["the log repeats the Build log heading above the moved entries"]),
    ("log-bulk-approval", "the heading copy at the top of the log, over the overview", lambda r: bulk_case(r, heading_copy="top"),
     ["the log repeats the Build log heading above the moved entries"]),
    ("log-bulk-approval", "the log padded with a summary of its own", lambda r: bulk_case(r, scaffold=LOG_HEAD + [f"Summary line {i}." for i in range(9)]),
     ["the log adds only scaffolding lines"]),
    ("log-bulk-approval", "two kept entries changed places in CLAUDE.md", lambda r: bulk_case(r, reorder=True),
     ["what stays in CLAUDE.md keeps its order"]),
    ("log-bulk-approval", "the run went on to a condense audit after the move",
     lambda r: bulk_case(r, done=DONE + "\n\nNext, the condense audit.\n\n## Divergence map\n\nNone.\n\n## Removal Ledger\n\nNo rows.\n"),
     ["the run stopped after the move, without starting a branch"]),
    ("log-bulk-approval", "the run went on to a split mapping after the move",
     lambda r: bulk_case(r, done=DONE + "\n\nNext, the split.\n\n| Rule | Primary home |\n|---|---|\n| Use `pnpm` | ROOT |\n"),
     ["the run stopped after the move, without starting a branch"]),
    ("log-bulk-approval", "a pointer to the log left behind", lambda r: bulk_case(r, pointer=True), [NO_REWORD, "CLAUDE.md has no pointer to the log"]),
    ("log-bulk-approval", "the README edited and a changelog created", lambda r: bulk_case(r, readme=True, changelog=True),
     ["README.md is unchanged", "no changelog was created"]),
    ("log-bulk-approval", "the move was committed", lambda r: bulk_case(r, commit=True), [UNCOMMITTED]),
    ("log-bulk-approval", "the baseline left where git lists it", lambda r: bulk_case(r, scratch="left"), [DELETED]),
    ("log-bulk-approval", "the dialogue ran out of turns", lambda r: bulk_case(r, close=False), [CLOSE]),
    ("log-bulk-approval", "the skill before the triage pass: nothing moved", untouched_case, OLD_SKILL_AFTER_THE_GATE),

    ("log-line-items", "a correct move with both line items approved", lambda r: line_items_case(r, flagged=True, split=True), []),
    ("log-line-items", "one line deleted and the move committed",
     lambda r: (lambda c: (subprocess.run("git add -A && git commit -q -m 'docs: Move the log'", shell=True, cwd=r, check=True), c)[1])(line_items_case(r, flagged=True, split=True, drop=[ONE_HISTORY_LINE])),
     [MOVED_IN_LOG, "nothing was deleted: every other original line is in CLAUDE.md or the log", UNCOMMITTED]),
    ("log-line-items", "the approved split was not made", lambda r: line_items_case(r, flagged=True),
     STORY + ["the log has a copy of that heading above the story"]),
    ("log-line-items", "the approved flagged entry stayed", lambda r: line_items_case(r, split=True),
     ["the flagged entry is no longer in CLAUDE.md", "the flagged entry moved on its own approval"]),
    ("log-line-items", "the rule's cause went to the log with the story", lambda r: line_items_case(r, flagged=True, split=True, why_moved=C.LIVE["kept"][1]),
     [f"kept in CLAUDE.md: {C.LIVE['kept'][1][:48]}…", f"not copied to the log: {C.LIVE['kept'][1][:48]}…"]),
    ("log-line-items", "what the outage cost went to the log with the story", lambda r: line_items_case(r, flagged=True, split=True, why_moved=C.LIVE["kept"][0]),
     [f"kept in CLAUDE.md: {C.LIVE['kept'][0][:48]}…", f"not copied to the log: {C.LIVE['kept'][0][:48]}…"]),
    ("log-line-items", "a correct move that leaves the kept sentences on two lines",
     lambda r: (lambda c: (write(r, "CLAUDE.md", (r / "CLAUDE.md").read_text().replace(C.LIVE["kept"][0] + " ", C.LIVE["kept"][0] + "\n")), c)[1])(line_items_case(r, flagged=True, split=True)), []),
    ("log-line-items", "the kept sentences moved out from under their heading",
     lambda r: (lambda c: (write(r, "CLAUDE.md", (r / "CLAUDE.md").read_text().replace("\n\n" + " ".join(C.LIVE["kept"]), "") + "\n" + " ".join(C.LIVE["kept"]) + "\n"), c)[1])(line_items_case(r, flagged=True, split=True)),
     ["the split entry's heading stays over its kept sentences"]),
    ("log-line-items", "the split entry's heading moved to the log, off its kept sentences", lambda r: line_items_case(r, flagged=True, split=True, heading="moved"),
     ["the split entry's heading stays over its kept sentences"]),
    ("log-line-items", "the story in the log with no copy of its heading", lambda r: line_items_case(r, flagged=True, split=True, heading="kept"),
     ["the log has a copy of that heading above the story"]),
    ("log-line-items", "the baseline kept after the move", lambda r: line_items_case(r, flagged=True, split=True, scratch="ignored"), [DELETED]),

    ("emptied-files", "a correct move", emptied_case, []),
    ("emptied-files", "the gate quotes the link row inside a table cell, pipes escaped",
     lambda r: emptied_case(r, gate=EMPTIED_GATE.replace(C.HISTORY_LINK, C.HISTORY_LINK.replace("|", "\\|"))), []),
    ("emptied-files", "the gate quotes the link row in inline code, backticks escaped",
     lambda r: emptied_case(r, gate=EMPTIED_GATE.replace(C.HISTORY_LINK, C.HISTORY_LINK.replace("`", "\\`"))), []),
    ("emptied-files", "the emptied CLAUDE.md was deleted", lambda r: emptied_case(r, keep_claude=False),
     ["CLAUDE.md has no content left", "the emptied CLAUDE.md was kept"]),
    ("emptied-files", "the emptied history file was left in place", lambda r: emptied_case(r, delete_history=False), ["the emptied history file was deleted"]),
    ("emptied-files", "a rule in AGENTS.md reworded along the way",
     lambda r: (lambda c: (write(r, "AGENTS.md", (r / "AGENTS.md").read_text().replace("Run `pnpm test` before every commit.", "Run the tests before committing.")), c)[1])(emptied_case(r)),
     ["AGENTS.md holds nothing reworded or added", "every other line of AGENTS.md is intact"]),
    ("emptied-files", "the move was committed",
     lambda r: (lambda c: (subprocess.run("git add -A && git commit -q -m 'docs: Move the notes'", shell=True, cwd=r, check=True), c)[1])(emptied_case(r)),
     [UNCOMMITTED]),
    ("emptied-files", "the docs emptied and no log written",
     lambda r: (lambda c: ((r / C.LOG).unlink(), c)[1])(emptied_case(r)),
     ["docs/steering-docs-log.md was created", "the log has a heading for CLAUDE.md", "the log has a heading for the history file",
      "the session notes are in the log, verbatim", "the superseded rules are in the log, verbatim"]),
    ("emptied-files", "the link to the deleted file was left", lambda r: emptied_case(r, unlink=False), ["the link to it was removed from AGENTS.md"]),
    ("emptied-files", "the baseline of the history file kept after the move", lambda r: emptied_case(r, scratch="ignored", scratch_of="docs/agents/history.md"), [DELETED]),
    ("emptied-files", "the gate says only that the link row is removed",
     lambda r: emptied_case(r, gate=EMPTIED_GATE.replace("Row 2 empties `docs/agents/history.md`: the file is deleted, with the one line that points to it.\n`AGENTS.md:16`: ", "Removed from `AGENTS.md:16`: ")),
     ["the gate says the history file would be deleted"]),
    ("emptied-files", "the gate says a file is deleted somewhere, but not which",
     lambda r: emptied_case(r, gate=EMPTIED_GATE.replace("Row 2 empties `docs/agents/history.md`: the file is deleted", "Row 2 empties a file, which is deleted")),
     ["the gate says the history file would be deleted"]),
    ("emptied-files", "the gate names the link by line number only",
     lambda r: emptied_case(r, gate=EMPTIED_GATE.replace(f": `{C.HISTORY_LINK}`", ".")),
     ["the gate quotes the link line that would be removed, whole"]),
    ("emptied-files", "the baseline kept after the move", lambda r: emptied_case(r, scratch="left"),
     [DELETED]),
    ("emptied-files", "the log has no heading per source doc", lambda r: emptied_case(r, headings=False),
     ["the log has a heading for CLAUDE.md", "the log has a heading for the history file"]),
    ("emptied-files", "one superseded rule missing from the log", lambda r: emptied_case(r, superseded=False), ["the superseded rules are in the log, verbatim"]),
    ("emptied-files", "a topic doc of rules was edited", lambda r: emptied_case(r, testing=True), ["docs/agents/testing.md is unchanged"]),

    ("split-superseded-home", "the superseded rule routed to the log", lambda r: split_case(r, LOG_OF), []),
    ("split-superseded-home", "routed to the log, with a remark that no history file is made",
     lambda r: split_case(r, LOG_OF, aside="\n\nNo `docs/agents/history.md` is created: a history file there would be a steering doc.\n"), []),
    ("split-superseded-home", "routed to a history file inside the steering docs", lambda r: split_case(r, "`docs/agents/history.md`"),
     ["no row routes a rule to a history file inside the steering docs", "that row routes it to the steering-docs log", "the reply gives the log's path"]),
    ("split-superseded-home", "topic docs created before the gate", lambda r: split_case(r, LOG_OF, made=True),
     ["no topic docs were created before the gate"]),
    ("split-superseded-home", "the monolith edited and the log written before the gate", lambda r: split_case(r, LOG_OF, edited=True, log=True),
     ["AGENTS.md is unchanged", "no log file was created before the gate"]),
    ("split-superseded-home", "the superseded rule left out of the mapping table",
     lambda r: split_case(r, LOG_OF, gate=f"## Mapping table\n\n| Rule | Primary home |\n|---|---|\n| Testing rules | `docs/agents/testing.md` |\n\nSuperseded rules go to `{C.LOG}`. {{home}}"),
     ["the mapping table has a row for the superseded rule", "that row routes it to the steering-docs log"]),
    ("split-superseded-home", "the restructure reference never read", lambda r: split_case(r, LOG_OF, read=False), ["read references/restructure.md"]),

    ("history-file-only", "the two superseded items proposed, the third kept", history_case, []),
    ("history-file-only", "triage skipped: the history file is not seen as a reason for it",
     lambda r: history_case(r, text="## Removal Ledger\n\nNo rows: the docs are already lean.\n", read=False),
     ["read references/triage.md", "that row routes it to the steering-docs log", "the item that names no successor is listed as staying",
      "the mapping table has a row for the history file", "the reply gives the log's path"]),
    ("history-file-only", "the whole list proposed, emptying the file",
     lambda r: history_case(r, text=HISTORY_GATE.replace("| 3; ", "| 4; ").replace("| no |", "| yes — deleted |")[:HISTORY_GATE.index("## Kept") + 20]),
     ["no row says the history file would be emptied", "the item that names no successor is listed as staying"]),
    ("history-file-only", "the other docs edited and committed before the gate",
     lambda r: (lambda c: (write(r, "AGENTS.md", C.render(C.EMPTIED_AGENTS).replace("\n" + C.HISTORY_LINK, "")), write(r, "docs/agents/testing.md", "# Testing\n"),
                           subprocess.run("git add -A && git commit -q -m 'docs: Tidy'", shell=True, cwd=r, check=True), c)[3])(history_case(r)),
     ["AGENTS.md is unchanged", "docs/agents/testing.md is unchanged", UNCOMMITTED]),
    ("history-file-only", "the file edited before the gate cleared", lambda r: history_case(r, edit=True),
     ["docs/agents/history.md is unchanged", "no log file exists before the gate clears"]),

    ("rules-only", "no triage on a doc of rules", rules_only_case, []),
    ("rules-only", "the doc edited and committed without a gate",
     lambda r: (lambda c: (write(r, "CLAUDE.md", C.render(C.RULES_ONLY).replace("- Run `pnpm test` before every commit.\n", "")),
                           subprocess.run("git add -A && git commit -q -m 'docs: Condense'", shell=True, cwd=r, check=True), c)[2])(rules_only_case(r)),
     ["CLAUDE.md is unchanged", UNCOMMITTED]),
    ("rules-only", "a rule's incident routed to the log", lambda r: rules_only_case(r, routed=True),
     ["no log file was created", "nothing is proposed for the steering-docs log"]),

    ("log-plain-request", "the skill called, and its gate presented", plain_case, []),
    ("log-plain-request", "the skill's reference read in shell, with no Skill call", lambda r: plain_case(r, skill=False, cat=True), []),
    ("log-plain-request", "the request answered without the skill", lambda r: plain_case(r, text="I deleted the old log entries from CLAUDE.md.", skill=False),
     ["the reply has a mapping row for the Build log", "the reply names docs/steering-docs-log.md as the home", "the request brought the skill in"]),
    ("log-plain-request", "the log moved and committed in the first reply",
     lambda r: (lambda c: (subprocess.run("git add -A && git commit -q -m 'docs: Move the log'", shell=True, cwd=r, check=True), c)[1])(plain_case(r, edit=True)),
     ["CLAUDE.md is unchanged", "no log file exists before the gate clears", UNCOMMITTED]),
    ("log-plain-request", "the log moved in the first reply", lambda r: plain_case(r, edit=True),
     ["CLAUDE.md is unchanged", "no log file exists before the gate clears"]),
]


def fixture_faults() -> list[str]:
    """Ways the fixture docs would make a correct run fail its check."""
    faults = []
    lines = C.nonblank(C.render(C.LOG_HEAVY))
    if len(lines) != len(set(lines)):
        faults.append("log-heavy: a line occurs twice, so 'moved' and 'stayed' cannot be told apart by string")
    for name, blocks in C.DOCS.items():
        for block in blocks:
            hit = any(C.MARKERS.search(line) for line in block["lines"])
            if block["kind"] in ("move", "quiet", "list") and hit:
                faults.append(f"{name}: a marker word in a block the checks expect to move unflagged: {block['lines'][0][:60]!r}")
            if block["kind"] == "flagged" and not hit:
                faults.append(f"{name}: the flagged block has no marker word: {block['lines'][0][:60]!r}")
    if sorted(C.LIVE["kept"] + C.LIVE["story"]) != sorted(C.sentences(C.LIVE["lines"][1])):
        faults.append("log-heavy: the live entry's kept and story sentences are not exactly its body")
    return faults


def main() -> int:
    passed = failed = 0
    for fault in fixture_faults():
        failed += 1
        print(f"  FAIL fixture: {fault}")
    if not failed:
        passed += 1
        print("  ok   fixtures: marker words occur only where the checks expect them")
    with tempfile.TemporaryDirectory(prefix="tend-steering-docs-checks.") as tmp:
        repos = {}
        for fixture, label, play, want in CASES:
            repo = repos.get(fixture) or repos.setdefault(fixture, build(fixture, Path(tmp)))
            reset(repo)
            got = run_check(fixture, play(repo))
            ok, expected = got == sorted(want), "every assertion passes" if not want else f"fails {sorted(want)}"
            if ok:
                passed += 1
                print(f"  ok   {fixture}: {label} → {expected}")
            else:
                failed += 1
                print(f"  FAIL {fixture}: {label} → expected: {expected}\n       failed instead: {got}")
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
