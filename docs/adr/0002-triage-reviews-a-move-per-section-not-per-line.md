# Triage reviews a move per section, outside the line-item Removal Ledger

`tend-steering-docs` gates every removal behind a Removal Ledger the human vetoes line by line, where a bulk "looks fine" approves nothing, and it protected any past-incident reference as provenance. Together those made a steering doc that had been used as session memory impossible to clean up: a 1,500-line log is hundreds of ledger rows, and nearly every dated entry read as provenance. We added a **triage pass** that runs before the branch choice and moves **not-a-rule** content (history, status, descriptions of the project) verbatim to a **steering-docs log** outside the steering docs. The human reviews it one section at a time and may approve the section rows in bulk. We also narrowed **provenance** to the "why" attached to a rule. The relaxation is deliberate: a move is not a removal. The text survives by string in a file in the same repository, so a wrong call costs a move back, where a wrong ledger approval loses a rule.

## Considered Options

- **Line-item review for everything** (the skill as it was). Rejected: the reviewer faces hundreds of rows, far past the ledger's ~15-row skepticism threshold, so in practice the log never leaves the steering doc.
- **Triage as a third branch** beside condense and restructure. Rejected: the branch question is whether the keep-worthy rules form three or more topics, which cannot be answered while the file is mostly log, and a third branch ends the run with the rules untended.
- **Classify from headings, a sample, or a marker search alone.** Rejected: a log entry can carry a live constraint in its body. The agent reads every entry; the marker search is only a floor that forces its hits to individual review.
- **Split the content by kind** between a changelog, the README and an issue. Rejected: a verbatim move keeps the session-notes voice, a changelog may be written by a release tool, and an issue is outside the by-string completeness proof. The human can still redirect a row.
- **Treat a copy of a sibling steering file as not-a-rule.** Rejected: condensing already removes a duplicate without a ledger row, and a copy can be the only version a harness loads.

## Consequences

- What keeps the per-section gate safe: unsure means rule; an entry the marker search hits needs its own approval; a live-constraint entry stays whole unless a ledger row, default REJECT, approves moving its story; and the move is proved complete by string against the untouched original.
- The restructure branch sends superseded rules to the steering-docs log too, so the skill no longer creates a history file inside the steering docs. Where an earlier run left one, triage proposes its content for the log.
- A log-heavy monolith takes up to three pull requests: triage, restructure, condense.
