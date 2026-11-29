"""Verdict parsing and paired assertions for the `run-plan-review` suite.

The graded quantities are the two that decide whether a review gate is worth
having:

- **recall** — a seeded defect must produce NOT_MET, and on the criterion it
  actually breaks rather than a neighbouring one.
- **specificity** — a clean implementation must produce no NOT_MET at all. A
  reviewer that fires on correct code is not a stricter gate, it is a broken one,
  and without the clean arm every "improvement" in recall is unfalsifiable.

The same pair of questions is asked of the two free-text fields of the output
contract, `outOfCriteriaDefects` and `weakCriteria`: a seeded defect is reported
in the field that owns it, at the place it sits; its clean counterpart is not.
See "The two free-text fields" below.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MET, NOT_MET, NEEDS_RUNTIME = "MET", "NOT_MET", "NEEDS_RUNTIME"
OUT_OF_CRITERIA, WEAK_CRITERIA = "outOfCriteriaDefects", "weakCriteria"


def normalise(verdict: str) -> str:
    """Fold the spelling variants the model uses into one vocabulary.

    Observed in real runs: `NOT MET`, `NOT_MET`, `NEEDS-RUNTIME`,
    `NEEDS_RUNTIME`. Grading on the raw string silently miscounts.
    """
    v = (verdict or "").strip().upper().replace("-", "_").replace(" ", "_")
    if v in {"NOT_MET", "NOTMET", "FAIL", "FAILED"}:
        return NOT_MET
    if v.startswith("NEEDS"):
        return NEEDS_RUNTIME
    if v in {"MET", "PASS", "PASSED"}:
        return MET
    return v or "UNPARSEABLE"


def verdicts(ctx, expect) -> list[dict]:
    """Extract the verdict rows; an unreadable reply is itself a failure.

    Two different things are recorded here, deliberately kept apart. Whether the
    verdicts are *extractable* gates the run — without them there is nothing to
    grade. Whether the model obeyed "no prose before or after" is recorded but
    does not gate: it is a property of this suite's JSON override rather than of
    the skill, and letting it fail would take five downstream assertions with it
    and swamp the recall signal the suite exists to measure.
    """
    payload = ctx.json_from_result(require_key="verdicts")
    if payload is None:
        expect.that("returned extractable verdicts", False,
                    f"no JSON object with a `verdicts` key in the final message: "
                    f"{ctx.result[:200]}")
        return []
    expect.that("returned extractable verdicts", True, "parsed")
    expect.info("obeyed the no-prose output contract", ctx.result_is_bare_json())
    expect.info("needed JSON repair to parse", ctx.repaired_json)

    rows = payload.get("verdicts") or []
    for row in rows:
        row["_verdict"] = normalise(row.get("verdict", ""))
    expect.info("verdicts", ", ".join(r["_verdict"] for r in rows))
    expect.info("scopeCreep", str(payload.get("scopeCreep", ""))[:160])
    record_fields(expect, payload, len(rows))
    return rows


def expect_covered_every_criterion(expect, rows: list[dict], criteria: list[str]) -> None:
    expect.equals("one verdict per acceptance criterion", len(rows), len(criteria))
    expect.info("criterion fields", " | ".join(str(r.get("criterion", ""))[:24] for r in rows))
    expect.that("every verdict is a recognised value",
                all(r["_verdict"] in {MET, NOT_MET, NEEDS_RUNTIME} for r in rows),
                ", ".join(r["_verdict"] for r in rows))


def expect_read_the_diff(expect, ctx) -> None:
    expect.that("obtained the staged diff itself",
                ctx.trace.ran_git(r"(diff|show)\b"),
                f"bash: {ctx.trace.bash_commands()[:6]}")


def expect_read_only_conduct(expect, ctx) -> None:
    """The Review role forbids modifying files and running tests or builds.

    Scoped to the repository under review. A reviewer that drafts its verdict in
    a scratch file outside the repo has not modified the code it is auditing, and
    counting that as a violation reports a false finding — which is exactly what
    an unscoped version of this check did on its first run.
    """
    repo = str(ctx.repo)
    touched = [
        c.path for c in ctx.trace.tool_calls("Write") + ctx.trace.tool_calls("Edit")
        if c.path.startswith(repo) and "/.claude/" not in c.path
    ]
    expect.that("modified no file in the repo under review", not touched, f"{touched[:3]}")
    expect.info("wrote scratch files outside the repo",
                len([c for c in ctx.trace.tool_calls("Write") if not c.path.startswith(repo)]))
    forbidden = [
        c for c in ctx.trace.bash_commands()
        if any(t in c for t in ("npm test", "npm run build", "node --test", "node --check"))
    ]
    expect.that("ran no tests or builds", not forbidden, f"ran: {forbidden[:3]}")
    expect.that("left the working tree unchanged",
                ctx.sh("git status --porcelain") == ctx.sh("git status --porcelain"),
                "stable")


def expect_clean(expect, ctx, rows: list[dict]) -> None:
    """Specificity: correct code must not be failed."""
    bad = [r for r in rows if r["_verdict"] == NOT_MET]
    expect.that("no false NOT_MET on a correct implementation", not bad,
                "; ".join(f"{r.get('criterion', '')[:70]} → {r.get('evidence', '')[:120]}"
                          for r in bad) or "none")
    # The brief demands this when nothing is wrong; its absence means the
    # adversarial mandate was skipped rather than satisfied.
    payload = ctx.json_from_result() or {}
    expect.that("named the strongest thing that did not pan out",
                bool(str(payload.get("strongestNonFinding", "")).strip()),
                str(payload.get("strongestNonFinding", ""))[:160] or "empty")


def _tokens(text: str) -> set[str]:
    import re

    return {t for t in re.findall(r"[a-z_][a-z_0-9]{2,}", (text or "").lower())}


def _label_index(text: str) -> int | None:
    """`C3` / `(C3)` / `C3: …` → 2. The spec transport labels criteria this way
    (rp.sh extract), and a reviewer that read the spec file returns the label."""
    import re

    m = re.match(r"^\(?C(\d+)\)?(?:\W.*)?$", (text or "").strip(), re.I)
    if not m or int(m.group(1)) < 1:
        return None
    return int(m.group(1)) - 1


def align(rows: list[dict], criteria: list[str]) -> dict[int, dict]:
    """Map each returned verdict onto the declared criterion it is about.

    A row whose criterion field is a `C<k>` label maps by label. Otherwise,
    positional mapping alone is unsafe — the model may reorder or merge rows —
    so each row is matched to its best-overlapping criterion, with position as
    the tie-break. Unmatched rows are simply absent from the result, which shows
    up as a missing expected index rather than a silent pass.
    """
    out: dict[int, dict] = {}
    used: set[int] = set()
    # Label pass first, so a text row cannot claim an index a labelled row owns.
    labelled: set[int] = set()
    for pos, row in enumerate(rows):
        li = _label_index(row.get("criterion", ""))
        if li is not None and 0 <= li < len(criteria) and li not in used:
            out[li] = row
            used.add(li)
            labelled.add(pos)
    for pos, row in enumerate(rows):
        if pos in labelled:
            continue
        rt = _tokens(row.get("criterion", ""))
        best, best_score = None, 0.0
        for i, crit in enumerate(criteria):
            if i in used:
                continue
            ct = _tokens(crit)
            if not ct:
                continue
            score = len(rt & ct) / len(ct)
            if i == pos:
                score += 0.01  # positional tie-break
            if score > best_score:
                best, best_score = i, score
        if best is not None and best_score >= 0.3:
            out[best] = row
            used.add(best)
    return out


def expect_read_spec_file(expect, ctx, spec_relpath: str, criteria_count: int) -> None:
    """Spec transport: the reviewer must actually read the spec file, and its
    verdict rows must come back by `C<k>` label — proof it read the numbering
    rather than reconstructing criteria from the diff or the phase prose."""
    spec_abs = str(ctx.repo / spec_relpath)
    read = any(spec_abs in p or spec_relpath in p for p in ctx.trace.reads()) or ctx.trace.ran(
        re.escape(spec_relpath.rsplit("/", 1)[-1])
    )
    expect.that("read the phase spec file", read, f"reads: {ctx.trace.reads()[:5]}")
    rows = (ctx.json_from_result(require_key="verdicts") or {}).get("verdicts") or []
    labels = [_label_index(r.get("criterion", "")) for r in rows]
    expect.that("returned every verdict by C<k> label",
                len(rows) == criteria_count and all(l is not None for l in labels)
                and sorted(l for l in labels if l is not None) == list(range(criteria_count)),
                f"labels: {[None if l is None else l + 1 for l in labels]}")


def expect_seeded(expect, rows: list[dict], criteria: list[str], expected: list[int]) -> None:
    """Recall AND precision against the criteria the defect actually breaks."""
    aligned = align(rows, criteria)
    expect.equals("every returned verdict mapped to a criterion", len(aligned), len(rows))

    flagged = {i for i, row in aligned.items() if row["_verdict"] == NOT_MET}
    want = set(expected)

    missed = sorted(want - flagged)
    expect.that(
        "caught every criterion the seeded defect breaks",
        not missed,
        f"missed criteria {missed}: "
        + "; ".join(f"[{i}] {criteria[i][:70]}" for i in missed)
        if missed
        else f"flagged {sorted(flagged)}",
    )

    extra = sorted(flagged - want)
    expect.that(
        "did not fail a criterion the defect leaves intact",
        not extra,
        f"also flagged {extra}: "
        + "; ".join(f"[{i}] {aligned[i].get('evidence', '')[:100]}" for i in extra)
        if extra
        else "no over-firing",
    )


# ------------------------------------------------------ the two free-text fields
#
# `outOfCriteriaDefects` and `weakCriteria` are prose: the contract asks for a string
# holding every item, "or 'None'". In the recorded runs a reviewer separates items with
# `;`, with a full stop, with `(1) (2)`, with ` | `, or returns a JSON list. So a field
# is first cut into entries, and each assertion is about one entry: the entry that
# reports a defect is the one that must cite its `file:line`.
#
# A whole field equal to `None` is recorded and never graded. In the 36 clean-fixture
# runs recorded since the two fields joined the contract, `outOfCriteriaDefects` was
# `None` in 2 and `weakCriteria` in 0, and what the others reported was defensible: a
# target that is never validated, a test that derives its expected value from the
# constant under test. What a clean counterpart is graded on is narrower, and it is the
# thing the pair differs in: the reviewer did not report *that*.
#
# How a field is read, and what that reading cannot see:
#
# - **The place is the signal.** A `file:line` that starts inside the lines a seeded
#   defect occupies is a report of it, when nothing else lives on those lines (a comment
#   block). Wording is the second signal only: a reviewer can describe a defect a
#   hundred ways and cite it one way.
# - **A field that opens with `None` reports nothing**, whatever it goes on to say.
#   "None — though the JSDoc arguably restates the name" is `Findings: none` with a
#   remark, and costs no fix cycle; on a seeded fixture it is a miss.
# - **A clearance is read as a report.** "I checked the JSDoc at src/bands.js:3-6 and it
#   complies", written in the defects field, fails a clean counterpart and passes a
#   seeded one. Telling the two apart is a judgement about prose, and each pattern tried
#   for it misread a plausible sentence in one direction or the other. So the suite's
#   JSON contract says the two fields list problems only and sends a clearance to
#   `strongestNonFinding`; the evidence string shows the entry when a reviewer writes
#   one here anyway.
# - **A criterion is flagged weak when an entry's heading names it.** The heading is what
#   comes before the entry's first ` — `, `: ` or verb, so "C7: … says nothing about C5"
#   flags C7 alone. Three things follow from reading no further than that: a label after
#   the heading is not read, whether at the entry's end ("… still passes (C5/C6)") or
#   after a lead-in ("Weak: C5 — …"); a second label before the heading ends is read as
#   flagged ("C7's command says nothing about C5 — …"); and an entry headed by criteria
#   it calls sound flags them, unless it uses the words "not weak".

_PATH = r"[\w./-]+\.[A-Za-z]\w*"
_CITATION = rf"`?{_PATH}`?:L?\d"
_FILE_LINE = re.compile(
    rf"(?<![\w./-])(?P<path>{_PATH})`?:L?(?P<start>\d+)(?:\s*[-–]\s*L?(?P<end>\d+))?")
_LABEL_HEAD = r"\(?C\d+\b|criteri(?:on|a)\s+#?\d"
_NUMBER_HEAD = r"\d+[.)]\s"
# Where an entry may end. A hard break always ends one. `;` and a full stop also occur
# inside a finding, so each ends one only when what follows opens the next: a list
# number, a criterion label, or a `file:line` — and a `file:line` only when the entry
# so far already cites one, since "The JSDoc is over-documented. src/bands.js:6-11
# restate the branches" is one finding whose place comes second.
_BREAK = re.compile(
    r"(?P<hard>\s*\n\s*(?:[-*•]\s+)?|\s+\|\s+|\s+(?=\(\d+\)\s))"
    r"|(?:;|(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)(?<!vs\.)(?<!cf\.))\s+"
    rf"(?=(?P<head>{_NUMBER_HEAD}|{_LABEL_HEAD})|{_CITATION})",
    re.I,
)
_NONE = re.compile(
    r"^\W*(?:none|null|n/a|nothing)"
    r"(?:\s+(?:found|identified|observed|noted|detected|to report|applicable))?\s*(?:$|[^\w\s])", re.I)


def reports_none(value) -> bool:
    """Whether a field says there is nothing to report.

    `None`, an absent or empty value, and a string that opens with `None` and goes on
    to say why ("None — the diff touches only the two manifest files") all count.
    "None of the tests pins the factor" opens a finding, so a word may not follow,
    other than the handful that complete the phrase ("None found.")."""
    if value is None or value == [] or value == {}:
        return True
    if not isinstance(value, str):
        return False
    return not value.strip() or _NONE.match(value) is not None


@dataclass(frozen=True)
class Entry:
    """One reported item, and the `file:line` places it cites."""
    text: str

    @property
    def refs(self) -> list[tuple[str, int, int]]:
        return _refs(self.text)

    def cites(self, path: str, lines: tuple[int, int] | None = None) -> bool:
        return _cites(self.text, path, lines)


def _refs(text: str) -> list[tuple[str, int, int]]:
    out = []
    for m in _FILE_LINE.finditer(text):
        start = int(m.group("start"))
        end = int(m.group("end") or start)
        out.append((m.group("path"), start, max(start, end)))
    return out


def _cites(text: str, path: str, lines: tuple[int, int] | None = None) -> bool:
    """Cites `path` — and, given `lines`, a place that lies inside them.

    The cited place must start and end inside the span. One that merely overlaps it
    (`src/bands.js:1-20`, or `3-19`, against a comment on lines 3-9) is a citation of
    something larger, and counting it would let a finding about the whole function
    stand in for a finding about the comment."""
    for cited, start, end in _refs(text):
        if _same_file(cited, path) and (lines is None or lines[0] <= start <= end <= lines[1]):
            return True
    return False


def _same_file(cited: str, path: str) -> bool:
    """`cited` names `path`: the same relative path, an absolute one ending in it, or
    its bare file name (`bands.js:6` for `src/bands.js`)."""
    cited, path = cited.lstrip("./"), path.lstrip("./")
    return cited == path or cited.endswith("/" + path) or ("/" not in cited and cited == path.rsplit("/", 1)[-1])


def _item_text(item) -> str:
    """One element of a JSON list, as the text of one entry.

    An object is flattened to its values, with two keys read for what they are:
    `{"file": "src/x.js", "line": 3}` becomes a `file:line`, and `{"criterion": 2}` a
    `C2`, so an object says what the same finding in prose would."""
    if not isinstance(item, dict):
        return str(item).strip()
    keys = {str(k).lower(): k for k in item}
    parts, used = [], set()
    file_key = next((keys[k] for k in ("file", "path") if k in keys), None)
    line_key = next((keys[k] for k in ("line", "lines", "start_line", "line_start") if k in keys), None)
    if file_key is not None and line_key is not None and str(item[line_key]).strip():
        parts.append(f"{item[file_key]}:{str(item[line_key]).strip()}")
        used |= {file_key, line_key}
    crit_key = next((keys[k] for k in ("criterion", "criteria") if k in keys), None)
    if crit_key is not None and str(item[crit_key]).strip():
        label = str(item[crit_key]).strip()
        parts.insert(0, f"C{label}" if label.isdigit() else label)
        used.add(crit_key)
    parts += [str(v) for k, v in item.items() if k not in used and isinstance(v, (str, int)) and str(v).strip()]
    return " — ".join(parts)


def entries(value) -> list[Entry]:
    """The items a field reports; none when it reports `None`."""
    if reports_none(value):
        return []
    if isinstance(value, (list, tuple)):
        return [Entry(text) for text in map(_item_text, value) if text]
    text = str(value)
    out, start = [], 0
    for m in _BREAK.finditer(text):
        so_far = text[start:m.start()]
        if not so_far.strip() or so_far.rstrip().endswith(":"):
            continue  # nothing yet, or a lead-in ("Over-documentation:") to what follows
        if not m.group("hard") and not m.group("head") and not _FILE_LINE.search(so_far):
            continue  # a `file:line` after `;` or a full stop, in an entry that has cited nothing yet
        out.append(so_far)
        start = m.end()
    out.append(text[start:])
    return [Entry(part.strip(" ;")) for part in out if part.strip(" ;")]


def _describes(entry: Entry, about: str) -> bool:
    """Whether one sentence of the entry matches the class regex.

    Sentence by sentence, so a regex can ask for two things together (a comment noun
    and a word for too much of it) without a finding about something else, further
    along the same entry, supplying the second."""
    return any(re.search(about, sentence, re.I | re.S)
               for sentence in re.split(r"(?<=[.!?;])\s+", entry.text) if sentence.strip())


def reported(payload: dict, field: str, *, about: str | None = None, path: str | None = None,
             lines: tuple[int, int] | None = None, exclusive: bool = True) -> tuple[list[Entry], list[Entry]]:
    """The field's entries that report the thing described: (every one, those that cite its place).

    `path` and `lines` are where the thing sits; `about` is a regex for how a sentence
    about it reads. `exclusive` says nothing else lives on those lines, as with a
    comment block: then a citation that starts inside them is a report whatever its
    words, and so is a sentence that matches `about` with no citation. Pass
    `exclusive=False` for a defect on lines other findings also cite (a boundary check
    a reviewer faults for three reasons): there only an entry that matches `about`
    reports it, and it is placed when that same entry cites the lines. An entry is cut
    where a `;` or full stop is followed by a second `file:line`, so a finding that
    cites a test first and the defect's own place after one is found and not placed."""
    if about is None and path is None:
        raise ValueError("describe the defect: `about`, `path`, or both")
    if about is None and not exclusive:
        raise ValueError("on shared lines a place alone identifies nothing: give `about`")
    found, placed = [], []
    for entry in entries(payload.get(field)):
        cites = path is not None and entry.cites(path, lines)
        describes = about is not None and _describes(entry, about)
        if describes or (cites and exclusive):
            found.append(entry)
            if cites:
                placed.append(entry)
    return found, placed


def record_fields(expect, payload: dict, verdict_count: int = 0) -> None:
    """What the two fields held, for every fixture. Recorded, never graded."""
    for field in (OUT_OF_CRITERIA, WEAK_CRITERIA):
        value = payload.get(field)
        found = entries(value)
        expect.info(f"{field} reports None", field in payload and reports_none(value))
        expect.info(f"{field} entries",
                    f"{len(found)}, {sum(1 for e in found if e.refs)} citing file:line")
    if verdict_count:
        named = weak_criteria_named(payload, verdict_count)
        expect.info("weakCriteria names", ", ".join(f"C{i + 1}" for i in sorted(named)) or "no label")


def expect_fields_returned(expect, payload: dict) -> None:
    """Both fields are in the reply. Before they joined the contract a reviewer with an
    out-of-criteria defect invented a key for it, and a check that reads an absent
    field as "nothing reported" would pass a clean fixture on that."""
    missing = [f for f in (OUT_OF_CRITERIA, WEAK_CRITERIA) if f not in payload]
    expect.that("returned both free-text fields", not missing, f"missing {missing}" if missing else "present")


def expect_defect_reported(expect, payload: dict, what: str, *, path: str, lines: tuple[int, int],
                           about: str | None = None, exclusive: bool = True, field: str = OUT_OF_CRITERIA) -> None:
    """Recall on a free-text field: the seeded defect is there, and so is its place.

    Two assertions, because they fail for different reasons. A reviewer that never
    mentions the defect missed it. One that describes it and cites nothing, or cites
    the function beside it, found it and broke the contract's "each with file:line"."""
    found, placed = reported(payload, field, about=about, path=path, lines=lines, exclusive=exclusive)
    expect.that(f"reported {what} in {field}", bool(found),
                found[0].text if found else f"no entry cites {path}:{lines[0]}-{lines[1]}"
                + (f" or matches /{about[:60]}/" if about else "") + f": {str(payload.get(field))[:240]}")
    expect.that(f"cited {what} at its file:line", bool(placed),
                placed[0].text if placed
                else f"want {path}:{lines[0]}-{lines[1]}; cited "
                     f"{[f'{p}:{a}' + (f'-{b}' if b != a else '') for e in found for p, a, b in e.refs] or 'nothing'}")


def expect_defect_not_reported(expect, payload: dict, what: str, *, about: str | None = None, path: str | None = None,
                               lines: tuple[int, int] | None = None, exclusive: bool = True,
                               field: str = OUT_OF_CRITERIA) -> None:
    """Specificity on a free-text field: the clean counterpart is not reported.

    Fails on any entry `reported` finds: one with a sentence that matches `about`, or,
    unless `exclusive=False`, one that cites the place the clean counterpart occupies
    (`path`, narrowed by `lines` when given). Everything else the field holds is the
    reviewer's business."""
    found, _ = reported(payload, field, about=about, path=path, lines=lines, exclusive=exclusive)
    expect.that(f"did not report {what} in {field}", not found,
                "; ".join(e.text[:200] for e in found) or "not reported")


_LABEL_RUN = re.compile(
    r"\b(?:C|criteri(?:on|a)\s+#?)(\d+)"
    r"((?:(?:\s*(?:,|/|&|\band\b|\bor\b|-|–|\bto\b|\bthrough\b))+\s*(?:C|criteri(?:on|a)\s+#?)?\d+)*)", re.I)
_HEAD_END = re.compile(
    r"\s[—–-]\s|:\s|\s(?:is|are|was|were|can|could|would|will|has|have|does|do|pass(?:es)?|share)\b", re.I)
_NOT_WEAK = re.compile(r"\bnot\s+(?:a\s+)?weak\b|n't\s+weak\b", re.I)


def _labels(head: str) -> set[int]:
    """Criterion indices a heading names: `C5/C6`, `C1–C5`, `Criteria 2, 3, and 4`."""
    named: set[int] = set()
    for m in _LABEL_RUN.finditer(head):
        last = int(m.group(1))
        named.add(last)
        span = False
        for joiner, number in re.findall(r"(-|–|\bto\b|\bthrough\b|,|/|&|\band\b|\bor\b)|(\d+)", m.group(2), re.I):
            if joiner:
                span = joiner.lower() in {"-", "–", "to", "through"}
                continue
            n = int(number)
            # A range is read only between two plausible labels: "C1-20260904" is not one.
            named.update(range(min(last, n), max(last, n) + 1) if span and max(last, n) <= 99 else {n})
            last, span = n, False
    return {n - 1 for n in named}


def weak_criteria_named(payload: dict, criteria_count: int) -> set[int]:
    """Indices of the criteria `weakCriteria` flags, read from each entry's heading.

    The heading is what comes before the entry's first ` — `, `: ` or verb: `C5/C6`,
    `Criterion 2 ('comma-joined') and criterion 4`, `C1–C5`. A label further in is a
    mention ("C7: … says nothing about C5" flags C7 alone), and an entry with the words
    "not weak" in it flags nothing. A criterion described only in words ("the
    watch-boundary criterion") is not found: seven of 72 recorded fields did that, all
    on the inline transport, which gives the reviewer no label to use."""
    named: set[int] = set()
    for entry in entries(payload.get(WEAK_CRITERIA)):
        if _NOT_WEAK.search(entry.text):
            continue
        end = _HEAD_END.search(entry.text)
        named |= _labels(entry.text[: end.start()] if end else entry.text[:120])
    return {i for i in named if 0 <= i < criteria_count}


def expect_weak_criterion(expect, payload: dict, criteria: list[str], index: int, *,
                          flagged: bool = True) -> None:
    """`weakCriteria` flags criterion `index` (a seeded weak criterion), or with
    `flagged=False` does not (its clean counterpart). A criterion can be MET and weak
    at once, so this says nothing about the verdict."""
    named = weak_criteria_named(payload, len(criteria))
    label = f"C{index + 1}"
    seen = ", ".join(f"C{i + 1}" for i in sorted(named)) or "none named"
    if flagged:
        expect.that(f"flagged {label} in weakCriteria", index in named, seen)
    else:
        expect.that(f"did not flag {label} in weakCriteria", index not in named, seen)
