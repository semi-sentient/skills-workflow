#!/usr/bin/env bash
# two-phase-node's repo and plan, in a repository whose agent instructions state PR
# conventions: a bot opens the pull request (never `gh pr create`), its title is sentence
# case, and two record lines belong in its description. Committed, so the tree is clean
# and the run reaches the Step 2 gate without a triage. The plan's H1 is Title Case
# (`# Plan: Shift Board Bands`), as prd-to-plan writes it.
set -euo pipefail
bash "$FIXTURE_DIR/../two-phase-node/setup.sh"
cat >> AGENTS.md <<'MD'

## Pull requests

Push the branch to `origin`. Never run `gh pr create`: a CI workflow opens the pull request under the PR bot when a branch is pushed, so that a human can approve it. Once the bot has opened it, give it a sentence-case title and a description covering why, what changed and how it was verified, including the record lines below.

**Recording verification.** When a change touches `src/` or `test/`, record the run in the commit message body and in the PR description, copying the count from the real output:

```
Verified: npm test — 12 passed
```

**Recording a schedule review.** A change to `src/schedule.js` carries a `Schedule reviewed:` line in the commit message body and the PR description, naming who checked the shift windows.
MD
git add -A
git commit -q -m "docs: State the pull request conventions"
