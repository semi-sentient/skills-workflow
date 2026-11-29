# Triage — Move What Is Not a Rule Out (authoritative reference)

> **This is the triage pass of the `tend-steering-docs` skill.** The router (`SKILL.md`) sends you here, before it picks a branch, when a steering doc holds sections that are not rules: a build or deploy log, status and handoff notes, write-ups of the project. **Read it in full before you classify or move anything.** The pass moves that content, verbatim, to one file outside the steering docs — the **steering-docs log** — as its **own PR**. It never cuts, rewords, or deduplicates; the condense branch ([condense.md](condense.md)) does that later, on what is left.
>
> **Why it exists:** a steering doc that has been used as session memory is mostly not rules, and the two branches cannot clean it up. Condensing reviews one line at a time, so a 1,500-line log becomes hundreds of Removal Ledger rows; restructuring re-homes rules, not logs. Triage is reviewed **one section at a time**. That is safe only because a move is not a removal: the text survives by string, in a file in the same repository, and a wrong call costs a move back.

---

## When it runs (and when it does not)

It runs when Step 0 finds at least one **section that is not rules**: a heading with nothing but not-a-rule content under it, or mostly that — a log with a few rules buried in it, where the not-a-rule entries outnumber the rules. There is no size threshold.

- **A stray not-a-rule line in a section that is mostly rules is not triage's job.** It gets no mapping row, no flag and no split proposal; leave it for the condense branch.
- **Triage does not deduplicate.** Rules that two steering files both hold stay in both: which copy to drop is the condense branch's call, made after checking which file each harness loads (one that loads `CLAUDE.md` does not see `AGENTS.md` unless one imports the other). A not-a-rule section that two files both hold moves out of each, under each file's own heading in the log. Two paths to one file (a symlink) are one doc: triage it once, through its real path.
- **A file of superseded rules inside the steering docs** (an earlier restructure may have left `docs/agents/history.md`) is a steering doc like any other. Triage it.
- **A section the human has said stays, stays.** If the request, or an earlier gate in this conversation, declined a move, do not propose it again. Nothing in the repo records a decline, so a later conversation proposes the move afresh.
- **Triage runs once per PR.** After its gate, do not triage again in the same run.

---

## Prime directive: move, never delete — and unsure means rule

The **only** permitted changes:

1. **Move** a not-a-rule entry, verbatim, from a steering doc to the steering-docs log.
2. **Create** the log and its scaffolding (a title, a one-line note, one heading per source doc).
3. **Delete a topic doc the move emptied**, and remove the lines that only pointed to it.

Nothing is cut, reworded, summarized, deduplicated, or reordered. No pointer to the log is left behind in the steering doc: a pointer invites every session to open the log, and it would be invented text in a move-only PR.

**When you cannot tell whether an entry is a rule, it is a rule, and it stays.** A rule moved out by mistake stops steering every later session, silently; a log entry kept by mistake costs a few tokens.

---

## Rule or not-a-rule: the test

Classify per **entry**:

- **In a log, an entry is one event**: what a date line or a per-event heading (`### 2026-03-02 — cache outage`, `### Importer rewrite`) sets apart, with everything under it. Its paragraphs, list items and nested items are the entry's body, not entries of their own.
- **In a section that collects items under one heading**, with no such sub-headings (a status list, a list of superseded rules), each top-level list item is an entry, and so is a lead-in line above the list. A section of plain prose is one entry.
- **Cannot tell whether a heading titles one event or a collection → it is one entry.** The larger unit keeps a rule together with its why.

**The test: does this entry tell a future agent to do or not do something that still applies, on any task it bears on?** Look for an imperative, a prohibition, a standing condition ("`legacy/` is still imported by three modules"), or something the agent's output has to match: a contract, a unit, a required command, a non-default choice.

- **No → not-a-rule.** It is one of three classes:
  - **history** — what was done and when: build, deploy and session log entries, and superseded rules that name their successor;
  - **status** — the state of the work when it was written: in progress, next steps, handoff notes, open questions. A to-do ("next: finish the importer") names pending work, not a way of working, so it is status however imperative it sounds;
  - **description** — what the project is or how a feature was built, told the way a README or a design note tells it.

  An entry that mixes these (what was done, then what comes next) takes the class of most of it; the class only labels its row.
- **Yes → a rule. It stays.** If it also tells a story, it is a live-constraint entry (below).
- **Cannot tell → a rule. It stays**, and goes on the Kept list with one line saying why.

**Provenance is the "why" attached to a rule.** The Provenance Hard Stop protects that why. An entry with no rule in it has no provenance: a record of an incident that gives the agent nothing to do is history, however hard-won it reads. An incident that explains a rule is that rule's why, and stays with it.

Two things that read as not-a-rule and are rules:

- **A description that carries a contract.** The condense branch's keep-worthy categories (the wire boundary documented per field, the one sanctioned escape hatch, what the linter does not catch) are rules even when written as a tour.
- **A "superseded" rule that names no successor**, or that still reads as applying.

---

## Every entry is read in full

**Never classify from headings, a sample, or a search.** A "never do Y" buried in the fortieth log entry is the one failure this pass must not have. The per-section review saves the human's reading, not the agent's: every entry is read in full, by you or, on a large doc set, by the sub-agents you fan out to.

- **Large doc set** (more than ~5 docs or ~600 lines): fan out one sub-agent per doc, or per ~600-line slice of a long log. Each reads its whole slice and returns, for every entry: its line range, its first line verbatim, its class (rule / live-constraint / history / status / description / unsure) and one line saying what decided it. Then:
  - read for yourself every entry that came back as rule, live-constraint or unsure;
  - read the one-line reason for every not-a-rule entry, and read the entry itself wherever that reason mentions a decision, a convention, a constraint or anything still true today.
- **Marker search — a floor, not the classifier.** After classifying, search every source doc for these words, whole-word and in any case: `never`, `always`, `must`, `don't`, `do not`, `avoid`, `instead`, `from now on`.

  ```bash
  grep -n -i -w -E "never|always|must|don['’]t|do not|avoid|instead|from now on" <doc>
  ```

  Every entry with a hit that you classed not-a-rule, in a section this pass proposes from, goes on the **flagged list**, whatever you concluded. Do not drop a hit because it is plainly narrative ("the cache must have been cold"): that call is the human's. The search sits under the reading and does not replace it — a rule can be worded without any of these words.

---

## Live-constraint entries

A log entry that also carries a rule — "X broke, so never do Y" — is a rule with a story around it.

- **The entry stays whole** unless the human approves a split.
- **Where the entry splits cleanly at sentence boundaries, propose the split.** Every sentence goes to one side, verbatim:
  - **kept** — the sentences that state the rule and its why. The why is what went wrong and what it cost: the cause and effect that tell an agent when the rule applies. It is the rule's provenance, and it stays;
  - **story** — the rest: when it happened, who was there, how it was traced and repaired.
  - A sentence you cannot place is kept.
- **Each proposed split is one Removal Ledger row**, default REJECT, because the steering doc loses text that sat beside a rule. Nothing is deleted and the rule keeps its why, so the gauntlet's six checks do not run on it; use this row instead of the condense branch's:

  | # | Whole entry, heading included (verbatim + `file:line`) | Kept in the steering doc | Story → the log | Risk if the story was load-bearing |
  |---|---|---|---|---|

- **No clean split** (the rule is only implied, or one sentence holds both rule and narrative) → the entry stays whole with no ledger row, and the Kept list says the condense branch will have to reword it under its own gate.
- **Approved** → the story sentences move to the log like any other entry. The kept sentences stay where they are, untouched, under the entry's own heading or date line; the log gets a copy of that heading above the story (the heading rule below).

---

## The steering-docs log

- **One file per repository.** The default is `docs/steering-docs-log.md`. Create `docs/` if it is missing; if the repo keeps its docs under another name (`doc/`, `documentation/`), use that. If the file already exists, add to it and leave what is there alone.
- **Never inside the steering docs** — not `docs/agents/`, not beside an `AGENTS.md`. Agents load those.
- **Not the README or a changelog by default, even where one exists.** A verbatim move keeps the session-notes voice, which fits neither, and a changelog may be written by a release tool. The human may redirect any row to another file in the repo at the gate; the entries go at the end of that file, under the same `## From <source path>` heading the log would give them. Never propose an issue or anything else outside the repo: the completeness proof cannot cover it.
- **Layout.** A title (`# Steering-docs log`) and one line saying what the file is — content moved out of the agent steering docs, verbatim, kept as a record. Then one `## From <source path>` heading per source doc — a steering doc that entries move out of — with that doc's moved entries below it in their original order, their own headings included. If the log already has a heading for that source doc, add below what is under it; otherwise add the heading at the end.
- **Headings.** When everything under a heading moves, the heading moves with it. When anything under it stays, the heading stays, and a copy goes above the moved entries in the log so they keep their context. Those copies are the only duplication this pass makes.

---

## Procedure

1. **Baseline.** Copy every steering doc Step 0 found, untouched, into `<scratch_dir>/triage/` (the router's Step 0 resolved `<scratch_dir>`), keeping its relative path — and the log too, if it already exists. Replace whatever an earlier run left there. Edit no doc yet. These copies are what the completeness proof (step 6) compares against.
2. **Classify every entry** with the test above, then run the marker search. If that leaves nothing to propose — no mapping row, no flagged entry, no ledger row — say so in one line, delete `<scratch_dir>/triage/`, and go on to the router's branch choice in this run.
3. **Present the gate report in your reply — then STOP.** Edit nothing. The report has four parts, each headed by its name below, so the human finds the same four things on every run:

   **Mapping table** — one row per contiguous run of same-class not-a-rule entries under one heading, in the sections that are wholly or mostly not rules. A rule, a live-constraint entry or an unsure entry stays and ends the run. A flagged entry is taken out of its run and listed on its own below.

   | # | Source (`file:lines`, heading) | Entries (count; first … last) | Class | Home | Empties its file? |
   |---|---|---|---|---|---|

   **Flagged entries** — one row per entry.

   | # | Entry (verbatim + `file:line`) | Marker hit | Why you read it as not-a-rule |
   |---|---|---|---|

   **Removal Ledger** — one row per proposed split of a live-constraint entry, in the row shape above.

   **Kept** — every entry inside or beside a moved run that stays: its `file:line`, its first line verbatim, and the reason (a rule; a live constraint with no clean split; unsure), so the human can overrule a keep. Close with how many lines move and how many stay.

   **A file is emptied** when the rows that would leave nothing in it are all approved. Mark each such row in the last column, naming the other rows, flagged entries or ledger rows it depends on, and say under the table what step 5 will then do to the file. For a topic doc, quote each line it would remove, whole and verbatim, with `file:line`.

4. **Human gate — three tiers.** Say in the report how each tier is approved.
   - **Section rows** (the mapping table): approved by number, or all at once. A bulk "approve them all" or "looks fine" is accepted for these rows, and only for these.
   - **Flagged entries**: each needs its own approval. A bulk approval does not cover them.
   - **Ledger rows**: line-item, default REJECT, as in the condense branch.

   The human may also send a row to a different home, or overrule a Kept entry and move it. **Whatever the reply does not approve stays in the steering doc.** Do not hold the move for a second answer: apply what was approved, and report what stayed. If nothing was approved, nothing moves: delete `<scratch_dir>/triage/` and go on to the router's branch choice in this run.

5. **Move, verbatim.** If a row was redirected to a file that already exists, copy that file into the baseline directory first. Create or extend the log, then take each approved entry out of its steering doc. Then deal with any file the move left with no content:
   - **A topic doc** (a `history.md` included): delete it, and remove each line that does nothing but point to it — a table row, a list item, an import line — in the steering docs. Those are the lines the gate report quoted. A reference inside a sentence that says more, or in a file outside the steering docs (the README, say), stays as it is: list it in the summary as now pointing at nothing.
   - **A file named `AGENTS.md` or `CLAUDE.md`: never delete it**, even when nothing is left in it. Harnesses look for those names, and an import or a symlink may depend on the file. Leave it empty and say so in the summary.

6. **Prove completeness by string, mechanically** — against the baselines, never by reading for meaning. Compare sorted non-blank lines; do not eyeball a diff.

   **Per steering doc** — what left it, and that nothing was added:

   ```bash
   B=<scratch_dir>/triage
   lines() { grep -hv '^[[:space:]]*$' "$@" | sort; }
   comm -23 <(lines "$B/<doc>") <(lines "<doc>")   # lines that left this doc
   comm -13 <(lines "$B/<doc>") <(lines "<doc>")   # lines added to this doc
   ```

   - **Live-set:** the lines that left a doc are exactly the lines of the entries approved to move out of it, plus any pointer line step 5 removed from it. An unapproved entry that shows up here is a failure.
   - **Coverage:** no doc gained a line. Nothing invented, nothing reworded. The one exception is an entry split under an approved ledger row, whose line changes on both sides: check it sentence by sentence instead — every sentence of the original is in exactly one of the two files.

   **Across all files** — that everything that left arrived:

   ```bash
   comm -23 <(lines "$B"/<every baseline>) <(lines <every file as it is now>)   # lost
   comm -13 <(lines "$B"/<every baseline>) <(lines <every file as it is now>)   # new
   ```

   Name each file once on the right: every baselined file as it is now, plus the log and any redirect target that had no baseline because it did not exist.

   - **Conservation:** nothing is lost and nothing is new, apart from what this pass is allowed to change: the scaffolding and copied headings in the log or a redirect target (new), the pointer lines of a deleted topic doc (lost), and the line of a split entry (both, checked by sentence as above).

   Any other difference is a failure: fix the move, do not explain the difference away.

7. **Stop — this is its own PR.** Do not condense or restructure in it. Once the proof passes, delete `<scratch_dir>/triage/`: its copies are named like steering docs, and no later run should find them. Run any doc-sync or validation step the repo has. Summarize what moved (by row), what stayed and why, and any file left empty or deleted. Leave the changes uncommitted for human retest unless told otherwise, and suggest a pure-move title, e.g. *"docs: Move the build log out of `<file>` (no content change)"*. Once it merges, the next run of this skill picks a branch on what is left.
