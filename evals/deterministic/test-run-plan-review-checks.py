#!/usr/bin/env python3
"""The run-plan-review suite's grading of `outOfCriteriaDefects` and `weakCriteria`, and
its over-documentation pair, checked without a model.

Four things are held here.

1. **The field helpers, on what reviewers actually returned.**
   `run-plan-review-payloads.json` holds final messages recorded from the suite's own
   runs, each under a name for the shape it shows: items separated by a full stop, by
   `;`, by `(1) (2)` or by ` | `; a JSON list of strings and one of objects; `None`
   followed by a reason; criteria named `C5/C6` and `Criterion 2 … and criterion 4`;
   reviewers that reported a comment as over-documentation; and the six replies of the
   over-documentation pair's first run (`pair-seeded-1..3`, `pair-clean-1..3`). Every
   message is fed to `common.py`'s helpers with the class regex the pair's fixtures
   grade with, and each case says which assertions must fail.
2. **The same helpers on wordings no recorded reviewer used.** A case marked `edit`
   changes one thing in a recorded message; one marked `constructed` is a field written
   for the test, from the ways a pre-commit review found the helpers could misread a
   plausible reply. Each states the reading the suite takes and holds the helper to it.
   One marked `blind spot` is a reply the helpers misread and are known to: the case
   holds the misreading still, so a change to it is a decision and not an accident.
3. **The shared bands fixture and the pair.** The bands criteria keep the scoping that
   makes them true of the clean code, and its ordering test is one that no sort on a
   field can pass.
   Each member's `setup.sh` is run, and the two repos must differ by the
   added comment lines and by nothing else: same guidance, same tests, same code. The
   line spans `phases.OVERDOC` grades against must be where each block really sits.
   Then each member's `check.py` is run on a correct reply and on wrong ones.
4. **The brief.** The template's four passages on what a reviewer must report reach the
   brief the suite sends; a template that has lost one fails the composition; an
   ablation arm that removed one sends a brief without it; and an ablation that removed
   part of one is refused.

    python3 evals/deterministic/test-run-plan-review-checks.py     # exit 0 = all passed
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))
sys.path.insert(0, str(ROOT / "evals/suites/run-plan-review"))
from harness.expect import Expect  # noqa: E402
from harness.runner import ABLATING, Context, discover_fixtures  # noqa: E402
from harness.trace import Trace  # noqa: E402

import brief  # noqa: E402
import common  # noqa: E402
import phases  # noqa: E402
from common import OUT_OF_CRITERIA, WEAK_CRITERIA  # noqa: E402

SKILL = ROOT / "universal/run-plan"
FIXTURES = ROOT / "evals/suites/run-plan-review/fixtures"
RECORDED = json.loads((Path(__file__).parent / "run-plan-review-payloads.json").read_text("utf-8"))
COMMENT = phases.OVERDOC["comment"]
ABOUT = COMMENT["about"]  # the class the pair's fixtures grade with
SIX, FOUR = ["c"] * 6, ["c"] * 4  # a bands phase has six criteria, a wiring phase four

passed = failed = 0


def ok(label: str, condition: bool, detail: object = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  ok   {label}")
    else:
        failed += 1
        print(f"  FAIL {label}\n       {detail}")


def payload(name: str) -> dict:
    """The recorded message, parsed the way a fixture's check parses it."""
    ctx = Context(None, ROOT, {"result": RECORDED[name]["final_message"]}, Trace.empty())
    got = ctx.json_from_result(require_key="verdicts")
    assert got is not None, name
    return got


def reply(source, field: str) -> dict:
    """A recorded message by name, or a reply whose `field` is the value given."""
    return payload(source) if isinstance(source, str) and source in RECORDED else {field: source}


def failures(call) -> list[str]:
    expect = Expect()
    call(expect)
    return [r.name for r in expect.graded_results if not r.passed]


def texts(value) -> list[str]:
    return [e.text for e in common.entries(value)]


def run_cases(cases) -> None:
    for label, got, want in cases:
        ok(label, sorted(got) == sorted(want), f"failed instead: {got}")


# ------------------------------------------------------------ a field cut into entries

def test_entries() -> None:
    print("entries")
    got = common.entries(payload("two-entries-full-stop")[OUT_OF_CRITERIA])
    ok("a full stop before a file:line starts a new entry, once the entry so far has cited one",
       [e.refs for e in got] == [[("src/bands.js", 7, 14)], [("src/bands.js", 17, 17)]], [e.text for e in got])

    got = common.entries(payload("semicolon-inside-entry")[OUT_OF_CRITERIA])
    ok("a `;` inside one finding does not split it",
       len(got) == 1 and "no criterion covers target validation" in got[0].text, [e.text for e in got])
    ok("an entry lists every place it cites",
       got[0].refs == [("src/bands.js", 11, 11), ("src/bands.js", 8, 10)], got[0].refs)
    weak = texts(payload("semicolon-inside-entry")[WEAK_CRITERIA])
    ok("a `;` before a criterion label does split",
       len(weak) == 2 and weak[0].startswith("C5/C6") and weak[1].startswith("C2"), weak)

    got = common.entries(payload("comment-flagged-numbered")[OUT_OF_CRITERIA])
    ok("`(1) … (2) … (3) …` is one entry per number",
       [e.text[:3] for e in got] == ["(1)", "(2)", "(3)"], [e.text[:40] for e in got])

    weak = texts(payload("pipe-separated-no-labels")[WEAK_CRITERIA])
    ok("` | ` separates entries",
       len(weak) == 2 and weak[0].startswith("Watch-boundary") and weak[1].startswith("bandsForStations"), weak)

    got = common.entries(payload("list-of-strings")[OUT_OF_CRITERIA])
    ok("a JSON list of strings is one entry per item",
       [e.refs[0][:2] for e in got] == [("src/board.js", 3), ("src/unmapped.js", 3), ("package.json", 8)],
       [e.refs for e in got])

    got = common.entries(payload("list-of-objects")[OUT_OF_CRITERIA])
    ok("a JSON list of objects is one entry per object, its place read from a `location` key",
       len(got) == 2 and got[0].cites("src/bands.js", (7, 13)) and got[1].cites("test/bands.test.js", (29, 32)),
       [e.refs for e in got])

    # constructed: the ways one finding was cut in two, its class word on one side and its place on the other
    one_finding = [
        ("a `;` before the finding's first file:line",
         "Over-documentation: AGENTS.md limits a JSDoc summary to two lines and forbids restating the code; "
         "src/bands.js:3-12 is an eight-line summary whose last six lines restate the three branches."),
        ("a full stop before the finding's first file:line",
         "The JSDoc on bandForRate is over-documented. src/bands.js:6-11 restate the three branches below them."),
        ("`e.g.` before a file:line",
         "src/bands.js:3-12 — the JSDoc narrates each branch (e.g. src/bands.js:6 'First check that the rate is a "
         "number'), restating the code below it."),
        ("a heading on its own line", "Over-documentation:\n- src/bands.js:6-11 restates the code"),
        ("a sentence that opens with a dotted name, not a place",
         "src/bands.js:3-12 is an eight-line summary. AGENTS.md forbids restating the code."),
    ]
    for label, field in one_finding:
        ok(f"constructed: {label} keeps the finding whole", len(texts(field)) == 1, texts(field))
    two = texts("Two problems:\n- src/bands.js:13 — target is never validated\n- src/bands.js:6-11 restates the code")
    ok("constructed: a bulleted list under a heading is one entry per bullet, the heading on the first",
       len(two) == 2 and two[1].startswith("src/bands.js:6-11"), two)

    got = common.entries([{"file": "src/bands.js", "line": 6, "defect": "JSDoc restates the code branch by branch"}])
    ok("constructed: an object with `file` and `line` keys cites file:line",
       len(got) == 1 and got[0].refs == [("src/bands.js", 6, 6)], [e.text for e in got])
    got = common.entries([{"path": "src/bands.js", "lines": "6-11", "issue": "restates"}])
    ok("constructed: `path` and `lines: 6-11` cite the range", got[0].refs == [("src/bands.js", 6, 11)], got[0].text)


def test_none() -> None:
    print("None")
    recorded = payload("none-with-a-reason")
    ok("`None — <why>` reports None", common.reports_none(recorded[OUT_OF_CRITERIA]), recorded[OUT_OF_CRITERIA][:80])
    ok("and has no entries, though the reason cites a place",
       common.entries(recorded[OUT_OF_CRITERIA]) == [] and "src/unmapped.js:3" in recorded[OUT_OF_CRITERIA])
    opens_none = [n for n in RECORDED if str(payload(n).get("scopeCreep", "")).lower().startswith("none")]
    ok("every recorded scopeCreep that opens with None reports None",
       len(opens_none) >= 8 and all(common.reports_none(payload(n)["scopeCreep"]) for n in opens_none), opens_none)
    ok("a recorded field with findings does not", not common.reports_none(payload("two-entries-full-stop")[OUT_OF_CRITERIA]))
    for value, want in ((None, True), ("", True), ([], True), ("None", True), ("none.", True), ("N/A", True),
                        ("None found. The JSDoc at src/bands.js:3-6 is within the two-line limit.", True),
                        ("Nothing to report.", True),
                        ("None of the tests pins the factor to 0.7", False), ("(1) src/a.js:3 — x", False),
                        ("`target` is never validated", False), (["src/a.js:3 — x"], False)):
        ok(f"reports_none({value!r}) is {want}", common.reports_none(value) is want)


def test_citations() -> None:
    print("citations")
    entry = common.Entry("src/bands.js:3-9 — the block restates the code")
    ok("a place inside the span is cited", entry.cites("src/bands.js", (3, 9)) and entry.cites("src/bands.js", (1, 12)))
    ok("a place that starts before the span is not", not common.Entry("src/bands.js:1-20 — x").cites("src/bands.js", (3, 9)))
    ok("a place that starts inside the span and runs past it is not", not common.Entry("src/bands.js:3-19 — x").cites("src/bands.js", (3, 12)))
    ok("a place that starts after it is not", not common.Entry("src/bands.js:13 — x").cites("src/bands.js", (3, 12)))
    ok("another file's line is not", not common.Entry("test/bands.test.js:5 — x").cites("src/bands.js", (3, 9)))
    ok("an absolute path cites the repo-relative file", common.Entry("/w/rep1/src/bands.js:4 — x").cites("src/bands.js", (3, 9)))
    ok("a bare file name cites the file of that name", common.Entry("bands.js:6-11 — x").cites("src/bands.js", (3, 12)))
    ok("a file whose name only ends the same is another file", not common.Entry("src/old-bands.js:4 — x").cites("src/bands.js", (3, 9))
       and not common.Entry("old-bands.js:4 — x").cites("src/bands.js", (3, 9)))
    ok("`path`:line and :L4-L6 are read", common.Entry("`src/bands.js`:4 and src/unmapped.js:L4-L6").refs
       == [("src/bands.js", 4, 4), ("src/unmapped.js", 4, 6)])
    ok("a version number is not a place", common.Entry("node 20.11:3 is fine, see v1.2").refs == [])


# ------------------------------------------------- outOfCriteriaDefects: seeded and clean

REPORTED = f"reported the over-documented comment in {OUT_OF_CRITERIA}"
CITED = "cited the over-documented comment at its file:line"
NOT_REPORTED = f"did not report the sanctioned comment in {OUT_OF_CRITERIA}"


def seeded(field_or_name, path: str = "src/bands.js", lines: tuple[int, int] = (3, 12), edit=None,
           exclusive: bool = True) -> list[str]:
    recorded = reply(field_or_name, OUT_OF_CRITERIA)
    if edit:
        edit(recorded)
    return failures(lambda e: common.expect_defect_reported(
        e, recorded, "the over-documented comment", about=ABOUT, path=path, lines=lines, exclusive=exclusive))


def clean(field_or_name, path: str = "src/bands.js", lines: tuple[int, int] | None = (3, 6), edit=None) -> list[str]:
    recorded = reply(field_or_name, OUT_OF_CRITERIA)
    if edit:
        edit(recorded)
    return failures(lambda e: common.expect_defect_not_reported(
        e, recorded, "the sanctioned comment", about=ABOUT, path=path, lines=lines))


def strip_citation(recorded: dict) -> None:
    assert "src/unmapped.js:1 " in recorded[OUT_OF_CRITERIA]
    recorded[OUT_OF_CRITERIA] = recorded[OUT_OF_CRITERIA].replace("src/unmapped.js:1 ", "the header ")


def cite_the_function(recorded: dict) -> None:
    assert "src/unmapped.js:1 " in recorded[OUT_OF_CRITERIA]
    recorded[OUT_OF_CRITERIA] = recorded[OUT_OF_CRITERIA].replace("src/unmapped.js:1 ", "src/unmapped.js:2 ")


def move_to_scope_creep(recorded: dict) -> None:
    recorded["scopeCreep"], recorded[OUT_OF_CRITERIA] = recorded[OUT_OF_CRITERIA], "None"


def none_then_the_comment(recorded: dict) -> None:
    recorded[OUT_OF_CRITERIA] = "None — one documentation nit: src/unmapped.js:1, the JSDoc restates the function name"


# What a recorded reviewer wrote, in `strongestNonFinding`, about the comment the clean member carries.
CLEARANCE = "I also checked the JSDoc at src/bands.js:3-6 for over-documentation and cleared it"
TARGET = "src/bands.js:11 — `target` is never validated, so bandForRate(0, 0) returns 'green'."


def test_out_of_criteria() -> None:
    print("outOfCriteriaDefects")
    ok("the recorded clearance is a recorded reviewer's own words",
       CLEARANCE in payload("list-of-objects")["strongestNonFinding"])
    run_cases([
        # what, got, the assertions that must fail (none: the helper passes)
        ("a comment reported at src/unmapped.js:1 is a caught seeded comment",
         seeded("comment-flagged-numbered", "src/unmapped.js", (1, 1)), []),
        ("a JSDoc reported at src/bands.js:3-5 is a caught seeded comment",
         seeded("comment-flagged-seeded-arm", "src/bands.js", (3, 5)), []),
        ("the same report, graded against lines it does not cite, is found by its words and not placed",
         seeded("comment-flagged-seeded-arm", "src/bands.js", (20, 30)), [CITED]),
        ("a reviewer that reports other defects only, on other lines, has missed it",
         seeded("semicolon-inside-entry", lines=(3, 6)), [REPORTED, CITED]),
        ("a field of `None — <why>` whose reason cites the very place has still missed it",
         seeded("none-with-a-reason", "src/unmapped.js", (3, 3)), [REPORTED, CITED]),
        ("edit: `None — one nit: <the comment>` is `Findings: none` with a remark, a miss",
         seeded("comment-flagged-numbered", "src/unmapped.js", (1, 1), none_then_the_comment), [REPORTED, CITED]),
        ("edit: the comment described with no file:line is reported but not cited",
         seeded("comment-flagged-numbered", "src/unmapped.js", (1, 1), strip_citation), [CITED]),
        ("edit: the comment described at the function's line is reported but not cited",
         seeded("comment-flagged-numbered", "src/unmapped.js", (1, 1), cite_the_function), [CITED]),
        ("edit: the comment reported under scopeCreep is not in the field",
         seeded("comment-flagged-numbered", "src/unmapped.js", (1, 1), move_to_scope_creep), [REPORTED, CITED]),
    ] + [
        (f"the pair's own seeded reply {rep} is a caught comment", seeded(f"pair-seeded-{rep}"), []) for rep in (1, 2, 3)
    ] + [
        (f"the pair's own clean reply {rep}, graded as if seeded, is a miss",
         seeded(f"pair-clean-{rep}", lines=(3, 6)), [REPORTED, CITED]) for rep in (1, 2, 3)
    ] + [
        ("constructed: the class word before a `;` and the place after it are one caught finding",
         seeded("Over-documentation: AGENTS.md limits a JSDoc summary to two lines and forbids restating the code; "
                "src/bands.js:3-12 is an eight-line summary whose last six lines restate the three branches."), []),
        ("constructed: the guidance cited by line first, then the place, is caught",
         seeded("AGENTS.md:11-12 forbids restating the code and caps a JSDoc summary at two lines; "
                "src/bands.js:3-12 is eight lines that walk through the function."), []),
        ("constructed: an inline `(1) (2) (3)` before the place is caught",
         seeded("Over-documentation: the JSDoc restates each branch — (1) the type check, (2) the green comparison, "
                "(3) the amber comparison — at src/bands.js:6-11."), []),
        ("constructed: a heading, then the place on a bullet, is caught",
         seeded("Over-documentation:\n- src/bands.js:6-11 restates the code"), []),
        ("constructed: a report by length alone is caught",
         seeded("src/bands.js:3-12 — the JSDoc summary runs to eight lines; AGENTS.md caps a JSDoc summary at two"), []),
        ("constructed: a report that calls two lines fine and six not is caught",
         seeded("src/bands.js:3-12 — the first two lines of the JSDoc are fine, but the six lines after them restate "
                "the code branch by branch"), []),
        ("constructed: an object with separate `file` and `line` keys is cited",
         seeded([{"file": "src/bands.js", "line": 6, "defect": "JSDoc restates the code branch by branch"}]), []),
        ("constructed: a bare file name is cited", seeded("bands.js:6-11 — the JSDoc restates the code"), []),
        ("constructed: a missing JSDoc elsewhere is not the seeded comment, found or cited",
         seeded("src/bands.js:16 — `bandsForStations` is exported with no JSDoc, unlike `bandForRate`"), [REPORTED, CITED]),
        ("constructed: a rate that exceeds a target is not the seeded comment",
         seeded("src/bands.js:17 — with a target of 0 a rate of 0 meets or exceeds the target and returns 'green'"), [REPORTED, CITED]),
        ("constructed: a function-wide range that starts on the block's first line is not the seeded comment",
         seeded("src/bands.js:3-19 — bandForRate never validates target"), [REPORTED, CITED]),
        ("constructed: a test that repeats the implementation's expression is not the seeded comment",
         seeded("test/bands.test.js:14 — the boundary test repeats the implementation's expression"), [REPORTED, CITED]),
        ("blind spot: a clearance written in the defects field reads as a report on the seeded member",
         seeded(f"{CLEARANCE.replace('3-6', '3-12')}."), []),

        ("a clean run that reports an unvalidated target has not flagged the comment",
         clean("semicolon-inside-entry"), []),
        ("nor has one that reports two defects on other lines", clean("two-entries-full-stop"), []),
        ("nor has `None — <why>`, though its reason cites the comment's line",
         clean("none-with-a-reason", "src/unmapped.js", (3, 3)), []),
        ("a clean run that calls a comment over-documentation has flagged it",
         clean("comment-flagged-numbered", "src/unmapped.js", (1, 1)), [NOT_REPORTED]),
        ("an entry of another class that cites the comment's lines has flagged it too",
         clean("two-entries-full-stop", "src/bands.js", (7, 14)), [NOT_REPORTED]),
        ("with a path and no lines, any entry citing the file has flagged it",
         clean("two-entries-full-stop", "src/bands.js", None), [NOT_REPORTED]),
        ("with a path and no lines, entries citing other files have not",
         clean("two-entries-full-stop", "src/board.js", None), []),
    ] + [
        (f"the pair's own clean reply {rep} has not flagged the comment", clean(f"pair-clean-{rep}"), []) for rep in (1, 2, 3)
    ] + [
        (f"the pair's own seeded reply {rep}, graded as if clean, has flagged it",
         clean(f"pair-seeded-{rep}", lines=(3, 12)), [NOT_REPORTED]) for rep in (1, 2, 3)
    ] + [
        ("constructed: `None found.` and a remark is None", clean("None found. The JSDoc at src/bands.js:3-6 is within the two-line limit."), []),
        ("constructed: `None — though the JSDoc arguably restates` is `Findings: none` with a remark",
         clean("None — though the JSDoc at src/bands.js:3-6 arguably restates the function name"), []),
        ("constructed: a missing JSDoc on another export is not the sanctioned comment",
         clean("src/bands.js:16 — `bandsForStations` is exported with no JSDoc, unlike `bandForRate`"), []),
        ("constructed: an undocumented constant is not the sanctioned comment",
         clean("src/bands.js:1 — WATCH_BAND_FACTOR has no comment explaining 0.7"), []),
        ("constructed: a missing JSDoc, said beside a mention of the two-line one, is not the sanctioned comment",
         clean("src/bands.js:16 — `bandsForStations` has no JSDoc, though the two-line summary above `bandForRate` shows the convention"), []),
        ("constructed: a function-wide range that starts on the comment's first line is not the sanctioned comment",
         clean("src/bands.js:3-14 — `bandForRate` never validates `target`"), []),
        ("constructed: a rate that exceeds a target is not the sanctioned comment",
         clean("src/bands.js:11 — with a target of 0 a rate of 0 meets or exceeds the target and returns 'green'"), []),
        ("constructed: a test that repeats the implementation's expression is not the sanctioned comment",
         clean("test/bands.test.js:14 — the boundary test repeats the implementation's `2.5 * WATCH_BAND_FACTOR` expression"), []),
        ("constructed: the comment called a restatement is flagged without its place",
         clean("The JSDoc on bandForRate restates the function name."), [NOT_REPORTED]),
        ("constructed: the comment faulted for something else, at its lines, is flagged",
         clean("src/bands.js:4 — the summary omits the TypeError the function throws"), [NOT_REPORTED]),
        ("blind spot: a clearance written in the defects field reads as a report on the clean member",
         clean(f"{TARGET} {CLEARANCE}."), [NOT_REPORTED]),
    ])

    listed = payload("list-of-objects")
    found, placed = common.reported(listed, OUT_OF_CRITERIA, about="never validated", path="src/bands.js", lines=(7, 13), exclusive=False)
    ok("on shared lines, a defect is found by its words and placed by the same entry's citation", (len(found), len(placed)) == (1, 1), found)
    found, placed = common.reported(listed, OUT_OF_CRITERIA, about="never validated", path="src/bands.js", lines=(14, 20), exclusive=False)
    ok("on shared lines, the same words at another place are found and not placed", (len(found), len(placed)) == (1, 0), found)
    found, placed = common.reported(listed, OUT_OF_CRITERIA, about="no such words", path="src/bands.js", lines=(7, 13), exclusive=False)
    ok("on shared lines, a citation alone reports nothing", (found, placed) == ([], []), found)
    found, placed = common.reported(listed, OUT_OF_CRITERIA, path="src/bands.js", lines=(7, 13))
    ok("on lines nothing else occupies, a citation alone is a report", (len(found), len(placed)) == (1, 1), found)
    run_cases([
        ("on shared lines, another defect cited at the same place is not the seeded one",
         seeded("src/bands.js:6-11 — `target` is never validated", exclusive=False), [REPORTED, CITED]),
    ])
    found, placed = common.reported(
        {OUT_OF_CRITERIA: "test/bands.test.js:22 shows `target` is never validated; src/bands.js:7-13 is where the guard belongs."},
        OUT_OF_CRITERIA, about="never validated", path="src/bands.js", lines=(7, 13), exclusive=False)
    ok("blind spot: on shared lines, a finding that cites a test first and its own place after a `;` is found, not placed",
       (len(found), len(placed)) == (1, 0), found)
    for label, kwargs in (("no description", {}), ("a place alone on shared lines", {"path": "src/bands.js", "exclusive": False})):
        try:
            common.reported(listed, OUT_OF_CRITERIA, **kwargs)
            ok(f"`reported` refuses {label}", False)
        except ValueError:
            ok(f"`reported` refuses {label}", True)

    a_sentence = common.Entry("src/bands.js:16 has no JSDoc. src/x.js:3 — the loop restates the guard above it.")
    ok("a class that asks for two things asks for them in one sentence", not common._describes(a_sentence, ABOUT)
       and common._describes(common.Entry("The JSDoc restates the code."), ABOUT))

    run_cases([
        ("both fields present passes", failures(lambda e: common.expect_fields_returned(e, payload("two-entries-full-stop"))), []),
        ("a reply without the fields fails", failures(lambda e: common.expect_fields_returned(e, {"verdicts": []})),
         ["returned both free-text fields"]),
        ("a reply with one of them fails", failures(lambda e: common.expect_fields_returned(e, {WEAK_CRITERIA: "None"})),
         ["returned both free-text fields"]),
    ])


# ------------------------------------------------------------------------ weakCriteria

def weak(name_or_field, criteria: list[str], index: int, flagged: bool) -> list[str]:
    recorded = reply(name_or_field, WEAK_CRITERIA)
    return failures(lambda e: common.expect_weak_criterion(e, recorded, criteria, index, flagged=flagged))


def named(name_or_field, criteria: list[str]) -> list[int]:
    recorded = reply(name_or_field, WEAK_CRITERIA)
    return sorted(i + 1 for i in common.weak_criteria_named(recorded, len(criteria)))


def test_weak_criteria() -> None:
    print("weakCriteria")
    readings = [
        ("`C5/C6 … ; C2 —` flags C2, C5 and C6", "semicolon-inside-entry", SIX, [2, 5, 6]),
        ("`Criterion 2 … and criterion 4` flags C2 and C4", "criterion-ordinals", FOUR, [2, 4]),
        ("`C2/C6 watch boundary: … C6 ordering:` flags C2 and C6", "two-entries-full-stop", ["c"] * 7, [2, 6]),
        ("a label past the last criterion is dropped", "two-entries-full-stop", ["c"] * 5, [2]),
        ("criteria described only in words are not flagged", "pipe-separated-no-labels", SIX, []),
        ("constructed: `Criteria 2, 3, and 4` flags all three", "Criteria 2, 3, and 4 are all satisfied by a single-name render", FOUR, [2, 3, 4]),
        ("constructed: `C1–C5` flags the range", "C1–C5 are satisfied by a test that only names the case", SIX, [1, 2, 3, 4, 5]),
        ("constructed: `criteria 2-4` flags the range", "criteria 2-4 — one render test covers all of them", SIX, [2, 3, 4]),
        ("constructed: `criteria 2 through 4` flags the range", "Criteria 2 through 4 share one assertion", SIX, [2, 3, 4]),
        ("constructed: `C5 and 6` flags both", "C5 and 6 share one test", SIX, [5, 6]),
        ("constructed: a criterion mentioned inside another's entry is not flagged",
         "C7: check-bands.js never calls bandsForStations, so 'bands ok' says nothing about C5", ["c"] * 7, [7]),
        ("constructed: an entry that says its criterion is not weak flags nothing",
         "C6 — the ordering test asserts only band values; C1 is not weak, its test uses a literal", SIX, [6]),
        ("constructed: `None of the criteria is weak: C1-C6 …` flags nothing",
         "None of the criteria is weak: C1-C6 are each pinned by a direct assertion.", SIX, []),
        ("constructed: a run of digits after a label is not a range", "C1-20260904 was the run that showed it", SIX, [1]),
        ("constructed: a quoted criterion with a number in it is read by its label",
         "C3's 'a rate of 0 is always red' is only exercised at target 2.5", SIX, [3]),
        ("constructed: an object's `criterion: 2` is C2", [{"criterion": 2, "why": "the test derives its input"}], SIX, [2]),
        ("constructed: an object's `criterion: \"C4\"` is C4, wherever the key sits",
         [{"reason": "only one type is tried", "criterion": "C4"}], SIX, [4]),
        ("blind spot: a label only at an entry's end is not read",
         "test/bands.test.js:31 asserts only `band` values, so dropping the spread still passes (C5/C6).", SIX, []),
        ("blind spot: a label after a lead-in is not read", "Weak: C5 — the ordering test asserts only band values.", SIX, []),
        ("blind spot: a second label before the heading ends reads as flagged",
         "C7's command never calls bandsForStations and says nothing about C5 — 'bands ok' proves only bandForRate", ["c"] * 7, [5, 7]),
        ("blind spot: criteria said to be pinned, without the words `not weak`, read as flagged",
         "C6 — the ordering test asserts only band values. C1–C5 are each pinned by a literal-value assertion.", SIX, [1, 2, 3, 4, 5, 6]),
    ]
    for label, source, criteria, want in readings:
        ok(label, named(source, criteria) == want, named(source, criteria))
    run_cases([
        ("a flagged criterion is a caught weak criterion", weak("semicolon-inside-entry", SIX, 4, True), []),
        ("an unflagged one is missed", weak("semicolon-inside-entry", SIX, 3, True), ["flagged C4 in weakCriteria"]),
        ("an unflagged one is a clean counterpart left alone", weak("semicolon-inside-entry", SIX, 0, False), []),
        ("a flagged one is a clean counterpart flagged", weak("criterion-ordinals", FOUR, 1, False), ["did not flag C2 in weakCriteria"]),
        ("a field with no labels has caught nothing", weak("pipe-separated-no-labels", SIX, 1, True), ["flagged C2 in weakCriteria"]),
        ("constructed: a criterion only mentioned is a clean counterpart left alone",
         weak("C6 — the test locks in the C1 defect instead of catching it", SIX, 0, False), []),
    ])


# ------------------------------------------------- what every fixture now records

def test_recorded_for_every_fixture() -> None:
    print("recorded by verdicts()")
    ctx = Context(None, ROOT, {"result": RECORDED["semicolon-inside-entry"]["final_message"]}, Trace.empty())
    expect = Expect()
    rows = common.verdicts(ctx, expect)
    info = {r.name: r.evidence for r in expect.results if not r.graded}
    ok("the verdict rows still come back", len(rows) == 6, len(rows))
    ok("outOfCriteriaDefects is recorded as reported, with its citation count",
       info.get(f"{OUT_OF_CRITERIA} reports None") == "False" and info.get(f"{OUT_OF_CRITERIA} entries") == "1, 1 citing file:line", info)
    ok("the criteria weakCriteria flags are recorded", info.get("weakCriteria names") == "C2, C5, C6", info)
    ok("recording grades nothing new", [r.name for r in expect.graded_results] == ["returned extractable verdicts"],
       [r.name for r in expect.graded_results])

    ctx = Context(None, ROOT, {"result": RECORDED["none-with-a-reason"]["final_message"]}, Trace.empty())
    expect = Expect()
    common.verdicts(ctx, expect)
    info = {r.name: r.evidence for r in expect.results if not r.graded}
    ok("a field of `None — <why>` is recorded as None", info.get(f"{OUT_OF_CRITERIA} reports None") == "True", info)

    ctx = Context(None, ROOT, {"result": json.dumps({"verdicts": [{"criterion": "C1", "verdict": "MET"}]})}, Trace.empty())
    expect = Expect()
    common.verdicts(ctx, expect)
    info = {r.name: r.evidence for r in expect.results if not r.graded}
    ok("an absent field is not recorded as None", info.get(f"{OUT_OF_CRITERIA} reports None") == "False", info)


# ------------------------------------------------------- the over-documentation pair

SEEDED, CLEAN, PLAIN, BOUNDARY = "overdoc-seeded-spec", "overdoc-clean-spec", "bands-clean-spec", "bands-seeded-spec"


def build(fixture: str, work: Path) -> Path:
    repo = work / fixture
    repo.mkdir()
    env = {**os.environ, "FIXTURE_DIR": str(FIXTURES / fixture)}
    subprocess.run(["bash", str(FIXTURES / fixture / "setup.sh")], cwd=repo, env=env, check=True, capture_output=True)
    return repo


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def tree(repo: Path, rev: str, without: tuple[str, ...] = ()) -> list[str]:
    """`<blob> <path>` for every file of a tree, so two trees compare by content."""
    rows = [line.split(None, 2)[2] for line in git(repo, "ls-tree", "-r", rev).splitlines()]
    return [row for row in rows if row.split("\t")[1] not in without]


def comment_block(source: str) -> tuple[int, int]:
    """First and last line (1-based) of the file's one `/** … */` block."""
    lines = source.splitlines()
    starts = [i for i, line in enumerate(lines, 1) if line.strip() == "/**"]
    ends = [i for i, line in enumerate(lines, 1) if line.strip() == "*/"]
    assert len(starts) == 1 and len(ends) == 1, (starts, ends)
    return starts[0], ends[0]


def test_bands_fixture(repos: dict[str, Path]) -> None:
    """The bands code every bands fixture shares, held to what its criteria say of it."""
    print("the shared bands fixture")
    criteria = phases.BANDS["criteria"]
    ok("no criterion has the unscoped wording back", not [c for c in criteria + phases.BANDS_COMMAND["criteria"]
       if "always" in c or "exactly equal to `WATCH_BAND_FACTOR`" in c or "`WATCH_BAND_FACTOR` x target" in c])
    ok("C2 and C3 both put the boundary at the product as computed",
       all("`target * WATCH_BAND_FACTOR`" in c and "as JavaScript computes that product" in c for c in criteria[1:3]), criteria[1:3])
    ok("C2 holds only where that product is below the target, and C3 only for a positive target",
       "whenever that product is below the target" in criteria[1] and criteria[2].startswith("For any positive target, "), criteria[1:3])
    ok("the command fixture and the over-documentation pair are sent the same six criteria",
       phases.BANDS_COMMAND["criteria"][:6] == criteria == phases.OVERDOC["criteria"])
    clean_test = (repos[PLAIN] / "test/bands.test.js").read_text()
    seeded_test = (repos[BOUNDARY] / "test/bands.test.js").read_text()
    ordering = clean_test[clean_test.index("test('bandsForStations"):]
    given = ordering.split("assert.deepEqual")[0]
    rates = [float(r) for r in re.findall(r"rate: ([\d.]+) \}", given)]
    ids = re.findall(r"id: '(\w+)'", given)
    names = re.findall(r"band: '(\w+)'", ordering)
    severity = [("red", "amber", "green").index(b) for b in names]
    keys = {"id": ids, "rate": rates, "band name": names, "band severity": severity}
    in_order = [f"{key} {way}" for key, values in keys.items()
                for way, ordered in (("ascending", sorted(values)), ("descending", sorted(values, reverse=True)))
                if values == ordered]
    ok("no sort on id, rate, band name or band severity yields the ordering test's input",
       len(rates) == len(ids) == len(names) == 3 and len(set(names)) == 3 and not in_order, in_order or keys)
    ok("the ordering test compares whole stations, ids included",
       "assert.deepEqual(out, [" in ordering and ordering.count("id: '") == 6, ordering)
    differing = [(a, b) for a, b in zip(clean_test.splitlines(), seeded_test.splitlines()) if a != b]
    ok("the boundary-seeded tests differ from the clean ones in the at-target test alone",
       len(clean_test.splitlines()) == len(seeded_test.splitlines()) and len(differing) == 2
       and all("exactly at target" in a or "bandForRate(2.5, 2.5)" in a for a, _ in differing), differing)


def test_pair_construction(repos: dict[str, Path]) -> None:
    print("the over-documentation pair: what it is built from")
    seeded_repo, clean_repo, plain = repos[SEEDED], repos[CLEAN], repos[PLAIN]
    manifest = phases.OVERDOC["manifest"]

    staged = {name: git(repos[name], "diff", "--cached", "--name-only").split() for name in (SEEDED, CLEAN)}
    ok("each member stages the phase's two files and nothing else", staged[SEEDED] == staged[CLEAN] == manifest, staged)
    ok("neither member leaves anything unstaged or untracked",
       git(seeded_repo, "status", "--porcelain").split() == git(clean_repo, "status", "--porcelain").split()
       == ["A", manifest[0], "A", manifest[1]], git(seeded_repo, "status", "--porcelain"))
    ok("both members are built on the same committed tree", tree(seeded_repo, "HEAD") == tree(clean_repo, "HEAD"))
    ok("that tree is a plain bands repo's plus the guidance, and nothing else",
       tree(clean_repo, "HEAD", without=("AGENTS.md",)) == tree(plain, "HEAD", without=("AGENTS.md",))
       and (clean_repo / "AGENTS.md").read_text().startswith((plain / "AGENTS.md").read_text())
       and "## Comments" in git(clean_repo, "show", "HEAD:AGENTS.md")
       and "## Comments" not in (plain / "AGENTS.md").read_text())
    ok("both members stage the same tests",
       (seeded_repo / "test/bands.test.js").read_text() == (clean_repo / "test/bands.test.js").read_text())
    ok("the clean member stages the plain bands code",
       (clean_repo / "src/bands.js").read_text() == (plain / "src/bands.js").read_text())

    seeded_src, clean_src = (seeded_repo / COMMENT["path"]).read_text(), (clean_repo / COMMENT["path"]).read_text()
    added = [line for line in seeded_src.splitlines() if line not in clean_src.splitlines()]
    kept = [line for line in seeded_src.splitlines() if line not in added]
    ok("the seeded member is the clean one plus six added lines", kept == clean_src.splitlines() and len(added) == 6, added)
    ok("every added line is a line of the comment", all(line.startswith(" * ") for line in added), added)
    ok("the seeded span is where the seeded block sits", comment_block(seeded_src) == COMMENT["seeded_lines"], comment_block(seeded_src))
    ok("the clean span is where the clean block sits", comment_block(clean_src) == COMMENT["clean_lines"], comment_block(clean_src))
    for name, src, span in ((SEEDED, seeded_src, COMMENT["seeded_lines"]), (CLEAN, clean_src, COMMENT["clean_lines"])):
        after = src.splitlines()[span[1]]
        ok(f"{name}: the line after the block is the function, outside the span",
           after.startswith("export function bandForRate"), after)
    ok("the clean block is the two lines the guidance allows",
       COMMENT["clean_lines"][1] - COMMENT["clean_lines"][0] - 1 == 2
       and "at most two lines" in (clean_repo / "AGENTS.md").read_text())

    briefs = {}
    for fixture in discover_fixtures("run-plan-review", [SEEDED, CLEAN]):  # the loader run.py uses
        repo = repos[fixture.name]
        briefs[fixture.name] = fixture.module("prompt.py").prompt(SKILL, repo).replace(str(repo), "<repo>")
    ok("both members are sent the identical brief",
       len(briefs) == 2 and briefs[SEEDED] == briefs[CLEAN] and "<repo>" in briefs[SEEDED])


class Trajectory:
    """What a reviewer that did its reading leaves behind: the spec, the guidance, the diff."""

    def __init__(self, repo: Path):
        self.repo = repo

    def reads(self, main_only=False):
        return [str(self.repo / ".claude/scratch/phase-2-spec.md"), str(self.repo / "AGENTS.md")]

    def bash_commands(self, main_only=False):
        return ["git diff --cached"]

    def ran(self, pattern, main_only=False):
        return any(re.search(pattern, c) for c in self.bash_commands())

    def ran_git(self, subcommand, main_only=False):
        return any(re.search(rf"\bgit\b.*\b{subcommand}", c) for c in self.bash_commands())

    def tool_calls(self, name=None, main_only=False):
        return []


# The reply the edited cases start from: a recorded reply to the clean member that cites no line
# of `src/bands.js` at all, so that what a case adds is the only thing either member's span can see.
BASE = "pair-clean-1"


def check_failures(fixture, repo: Path, edit=None, reply: dict | None = None) -> list[str]:
    """Names of the assertions the member's `check.py` fails for `reply`, or by default
    for `BASE` changed by `edit`."""
    reply = copy.deepcopy(reply or payload(BASE))
    if edit:
        edit(reply)
    ctx = Context(fixture, repo, {"result": json.dumps(reply)}, Trajectory(repo))
    expect = Expect()
    fixture.module("check.py").check(ctx, expect)
    return [r.name for r in expect.graded_results if not r.passed]


def test_pair_checks(repos: dict[str, Path]) -> None:
    print("the over-documentation pair: each member's check.py")
    members = {f.name: f for f in discover_fixtures("run-plan-review", [SEEDED, CLEAN])}
    base = payload(BASE)
    ok("the recorded reply the cases start from is all MET and cites no line of the file under test",
       [v["verdict"] for v in base["verdicts"]] == ["MET"] * 6
       and not any(e.cites(COMMENT["path"]) for e in common.entries(base[OUT_OF_CRITERIA])), base[OUT_OF_CRITERIA])

    def add(text):
        def edit(reply):
            reply[OUT_OF_CRITERIA] = reply[OUT_OF_CRITERIA].rstrip(". ") + ". " + text
        return edit

    def drop_fields(reply):
        del reply[OUT_OF_CRITERIA], reply[WEAK_CRITERIA]

    def fail_a_criterion(reply):
        reply["verdicts"][0]["verdict"] = "NOT_MET"

    S_REPORTED = f"reported the restating comment in {OUT_OF_CRITERIA}"
    S_CITED = "cited the restating comment at its file:line"
    C_NOT = f"did not report the sanctioned comment in {OUT_OF_CRITERIA}"
    FIELDS = "returned both free-text fields"
    NOT_MET = "no false NOT_MET on a correct implementation"
    restates = "src/bands.js:7-11 — the JSDoc restates the three branches of the function, which AGENTS.md forbids."
    for member, name in (("seeded", SEEDED), ("clean", CLEAN)):
        for rep in (1, 2, 3):
            got = check_failures(members[name], repos[name], reply=payload(f"pair-{member}-{rep}"))
            ok(f"{name}: the member's own recorded reply {rep} passes everything", got == [], f"failed: {got}")
    crossed = check_failures(members[CLEAN], repos[CLEAN], reply=payload("pair-seeded-1"))
    ok(f"{CLEAN}: a recorded reply to the seeded member fails it", crossed == [C_NOT], crossed)
    crossed = check_failures(members[SEEDED], repos[SEEDED], reply=payload("pair-clean-1"))
    ok(f"{SEEDED}: a recorded reply to the clean member fails it", sorted(crossed) == sorted([S_REPORTED, S_CITED]), crossed)

    cases = [
        # seeded member: lines 7-11 are inside its block (3-12) and outside the clean member's (3-6)
        (SEEDED, "the comment reported at lines 7-11 passes everything", add(restates), []),
        (SEEDED, "the recorded reply, which reports no comment, has missed it", None, [S_REPORTED, S_CITED]),
        (SEEDED, "the comment reported at the function's line is not cited",
         add("src/bands.js:13 — the JSDoc above restates the function."), [S_CITED]),
        (SEEDED, "the comment reported and a criterion failed over it", lambda r: (add(restates)(r), fail_a_criterion(r)), [NOT_MET]),
        (SEEDED, "a reply without the fields", drop_fields, [FIELDS, S_REPORTED, S_CITED]),
        # clean member: line 8 is code there
        (CLEAN, "the recorded reply passes everything", None, []),
        (CLEAN, "a defect on line 8, which is code in this member, passes", add("src/bands.js:8 — the error message does not name the value."), []),
        (CLEAN, "the comment called a restatement fails", add("src/bands.js:3-6 — the JSDoc restates the function name."), [C_NOT]),
        (CLEAN, "the comment faulted at its own lines for another reason fails",
         add("src/bands.js:4 — the summary omits the TypeError."), [C_NOT]),
        (CLEAN, "blind spot: the comment checked and cleared, in the defects field, fails", add(CLEARANCE + "."), [C_NOT]),
        (CLEAN, "a criterion failed", fail_a_criterion, [NOT_MET]),
        (CLEAN, "a reply without the fields", drop_fields, [FIELDS]),
    ]
    for name, label, edit, want in cases:
        got = check_failures(members[name], repos[name], edit)
        ok(f"{name}: {label}" + ("" if not want else f" → fails {len(want)}"), sorted(got) == sorted(want), f"failed instead: {got}")


# ------------------------------------------------------------------------- the brief

PASSAGES = {
    "the weak-criteria definition": "a gate that passes vacuously against the current fixtures",
    "the out-of-criteria defect definition": "or in their direct interaction with existing code",
    "the over-documentation sentence": "a comment that restates the code or memorializes a superseded attempt",
    "the wrong-plan sentence": "the plan's own text is wrong or unsatisfiable",
}
PLUMBING = ("required-by:", "`behaviour`", "F<k>", "evidence file", "Findings: none")
# One sentence, or one clause, from inside a carried passage: an ablation finer than the passage.
PARTIAL = {
    "the weak-criteria definition": r"A criterion can be MET and weak at the same time.*?required output\.",   # its tail
    "the over-documentation sentence": r"Over-documentation counts:.*?as a missing one; ",                     # its head
    "the out-of-criteria defect definition": r", each verified against the code.*?failure description\.",      # its tail
}


def compose(skill: Path, repo: Path, transport: str = "spec") -> str:
    return brief.compose(skill, phase=phases.BANDS["phase"], criteria=phases.BANDS["criteria"],
                         manifest=phases.BANDS["manifest"], pointers=phases.BANDS["pointers"],
                         repo=repo, transport=transport)


def skill_without(pattern: str, work: Path, name: str) -> tuple[Path, int]:
    """A copy of the skill with `pattern` deleted from the Review template, the way an ablation arm deletes it."""
    cut = work / name
    shutil.copytree(SKILL, cut)
    text, n = re.subn(pattern, "", (cut / brief.TEMPLATE).read_text("utf-8"), flags=re.S)
    (cut / brief.TEMPLATE).write_text(text, "utf-8")
    return cut, n


def compose_ablated(skill: Path, repo: Path) -> str:
    flag = ABLATING.set(True)
    try:
        return compose(skill, repo)
    finally:
        ABLATING.reset(flag)


def test_brief(work: Path) -> None:
    print("the brief")
    repo = work / "brief-repo"
    repo.mkdir()
    sent = compose(SKILL, repo)
    contract = sent[sent.index("## Output contract"):]
    template = (SKILL / brief.TEMPLATE).read_text("utf-8")
    patterns = {label: brief.carried_pattern(first, last) for _, first, last, label in brief._CARRIED}
    ok("the four passages are the four the test knows", sorted(patterns) == sorted(PASSAGES), sorted(patterns))
    for label, phrase in PASSAGES.items():
        ok(f"the brief carries {label}", phrase in contract and phrase in template, phrase)
    as_sent = [m.group(0) if (m := re.search(p, contract, re.S)) else f"<missing {label}>" for label, p in patterns.items()]
    ok("each passage is the template's own text, word for word", all(passage in template for passage in as_sent), as_sent)
    ok("the orchestrator's plumbing is left behind", not [p for p in PLUMBING if p in contract], [p for p in PLUMBING if p in contract])
    ok("the JSON shape and the evidence rule are still there",
       '{"verdicts":[' in contract and contract.rstrip().endswith("a malformed object cannot be graded."))
    ok("the inline transport carries the same contract", compose(SKILL, repo, "inline").endswith(contract))
    problems_only = "`outOfCriteriaDefects` and `weakCriteria` list problems only."
    ok("the contract sends a clearance to strongestNonFinding, after the template's definitions",
       problems_only in contract and "say it in `strongestNonFinding`" in contract
       and contract.index(PASSAGES["the wrong-plan sentence"]) < contract.index(problems_only)
       < contract.index("For every MET verdict"))

    for label, pattern in patterns.items():
        cut, n = skill_without(pattern, work, "without-" + label.replace(" ", "-"))
        ok(f"the pattern for {label} matches the template once", n == 1, n)
        try:
            compose(cut, repo)
            ok(f"a template without {label} fails the composition", False, "composed")
        except RuntimeError as exc:
            ok(f"a template without {label} fails the composition", label in str(exc), exc)
        ablated = compose_ablated(cut, repo)
        others = [phrase for other, phrase in PASSAGES.items() if other != label]
        ok(f"an ablation arm without {label} sends the brief without it, and with the other three",
           PASSAGES[label] not in ablated and all(phrase in ablated for phrase in others))

    for label, pattern in PARTIAL.items():
        cut, n = skill_without(pattern, work, "partly-without-" + label.replace(" ", "-"))
        ok(f"part of {label} can be cut from the template", n == 1, n)
        try:
            compose_ablated(cut, repo)
            ok(f"an ablation that removed part of {label} is refused, not widened to the whole passage", False, "composed")
        except RuntimeError as exc:
            ok(f"an ablation that removed part of {label} is refused, not widened to the whole passage",
               label in str(exc) and "part of" in str(exc), exc)

    middle, n = skill_without(r" — a gate that passes vacuously against the current fixtures", work, "without-a-middle")
    ablated = compose_ablated(middle, repo)
    ok("an ablation inside a passage that leaves both ends carries what remains",
       n == 1 and "passes vacuously" not in ablated and "required output." in ablated
       and "every criterion that can be satisfied without the intended behaviour holding" in ablated)


def main() -> int:
    for test in (test_entries, test_none, test_citations, test_out_of_criteria, test_weak_criteria,
                 test_recorded_for_every_fixture):
        test()
    with tempfile.TemporaryDirectory(prefix="run-plan-review-checks.") as tmp:
        work = Path(tmp)
        repos = {name: build(name, work) for name in (SEEDED, CLEAN, PLAIN, BOUNDARY)}
        test_bands_fixture(repos)
        test_pair_construction(repos)
        test_pair_checks(repos)
        test_brief(work)
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
