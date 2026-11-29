# Evals

Tooling for one question: **does this change to a skill make it better or worse?**

A skill is a prompt. Editing one is editing a program with no test suite, whose
compiler is stochastic and whose output is a multi-step agent trajectory. That is
why "I think this is an improvement" has been the only available verdict. These
two tiers replace part of that with evidence.

| Tier | What it is | Cost | Time | Proves |
| ---- | ---------- | ---- | ---- | ------ |
| 0 | `lint.py` — static gates over the skill text | free | <1s | You did not break a rule this repo already learned |
| 0 | `deterministic/*.sh` — tests for shell a skill ships | free | <5s | The helper script does what the skill text says it does |
| 1 | `run.py` — behavioural fixtures, run headless, graded deterministically | ~$0.20/run | ~20s/run | A named invariant holds, or flipped between two versions |

Neither tier scores "quality". They test **invariants** — the properties a skill
claims about its own behaviour. That is deliberate: of the last fifteen commits
to this repo, almost none were quality judgements. They were behavioural claims
("one question per turn", "a Review agent runs before the commit", "honour the
repo's commitlint config"), and an invariant is cheap to assert and impossible to
argue with.

## Tier 0 — static gates

```bash
./evals/lint.py                      # whole corpus
./evals/lint.py commit run-plan      # named skills
./evals/lint.py --file path/SKILL.md # one file, e.g. an old revision (pre-commit hook)
./evals/lint.py --strict             # warnings are fatal too
```

Errors are structural facts (dead reference link, registration drift, a pinned
model tier). Warnings are heuristics that want a human: an elastic permission
clause, a rule restated in two places, a flag the user docs never mention.

`skill-length` caps `SKILL.md` three ways — 500 lines, 50 KB, 7,000 words — because
the line cap alone was passed by writing paragraphs: `run-plan`'s `SKILL.md` reached
102 KB / 16,000 words at 480 lines, and every byte of it is injected on invocation
and re-paid after each compaction. Procedure that only some runs exercise
belongs in a `references/` file that names its own loading trigger.

### Deterministic shell tests

```bash
./evals/deterministic/test-rp-sh.sh     # run-plan's rp.sh: 292 assertions, no model
./evals/deterministic/test-context-tally.py  # context_tally.py's reference-load count, each way a run spells a call to rp.sh, and the readings the orchestrator checks make of a run (heredocs, inline lookups, a reopen's briefs, which commands count as plain shell, the standing hazards it wrote, a token given away)
./evals/deterministic/test-lint-pointers.sh  # lint.py's section-pointer rule
python3 evals/deterministic/test-suite-helpers.py  # runner.py's fixture loader: each suite's check.py and prompt.py bind its own helpers
python3 evals/deterministic/test-concurrent-runs.py  # what two runs at once must not share: the ablation flag when composing, and an arm's run directory
python3 evals/deterministic/test-effort-flag.py  # run.py --effort: passed to every session under test, and recorded beside the model; and the rest of a session's command (no MCP server, a fixture's appended system prompt)
python3 evals/deterministic/test-pr-conventions-checks.py  # the run-plan-orchestrator suite's two Step 1d fixtures: each check.py on a correct run directory and on wrong ones
python3 evals/deterministic/test-hook-debug-commit-hook.py  # the run-plan-orchestrator suite's hook-debug-commit fixture: its hook rejects a first commit whatever was stamped beforehand
python3 evals/deterministic/test-tend-steering-docs-checks.py  # the tend-steering-docs suite: the marker words sit only where its fixtures say, and each check.py on a correct triage pass and on wrong ones
python3 evals/deterministic/test-run-plan-review-checks.py  # the run-plan-review suite: its grading of outOfCriteriaDefects and weakCriteria on recorded reviewer messages, what its over-documentation pair differs in, and the template passages its brief carries
```

`run-plan` ships a helper script (`references/rp.sh`) that the orchestrator copies
into its scratch directory and calls for everything the skill text used to describe
as shell: plan extraction into `plan-index.md` and `phase-<n>-spec.md` files with
`C<k>` criterion labels, ticking criteria by label, amending a criterion by label or
prose by unique anchor and appending a criterion (`rp.sh amend` / `add-criterion`),
ledger rows and late usage fills, amendment markers, reference sections,
and commit-message fence strips, staging with the
keep-dirty exclusions, the post-verdict delta and its baselines, evidence-path
resolution, GH sync/drift/pull, per-phase cleanup, filling brief templates, the
one-call bounded wait (`rp.sh wait`), and the pull request's three:
the record of the repo's PR conventions (`rp.sh pr-conventions`), the record lines taken
from the branch's commits (`rp.sh record-lines`), and the attach that counts only once
the edit has stood (`rp.sh pr-attach`: the stub `gh` overwrites the PR body after the
edit has read back intact once, which is what one repository's PR-opening workflow did in production). The
test builds a throwaway repo with a synthetic plan covering the shapes real plans
have taken (`Phase 6A`, a `Part N` heading, wrapped criteria, a backticked
`Human verifies`, a GH footer), keep-dirty paths with spaces and a rename, and a
stubbed `gh`. It runs in under five seconds and needs no tokens, so it is the gate
for any edit to the script.

Each rule traces to a specific past regression. The `elastic-permission` and
`restated-rule` rules exist because of `fc60d33`: a permission gated on a
judgement call ("you may bundle 2 (rarely 3) sub-decisions ... when they're
parameters of the same choice") fired far more often than intended, and because
the same carve-out was restated in the `NEVER` list, fixing one site left the
other granting the loophole. Run the linter against the version that shipped that
bug and it flags **both** sites; against the fix, it flags neither.

A heuristic with no way to say "this one is deliberate" becomes noise, and a
noisy gate gets ignored wholesale. So warnings can be suppressed inline, with a
required reason:

```markdown
<!-- lint-ok: elastic-permission — three named conditions, all git-verifiable -->
```

## Tier 1 — behavioural fixtures

```bash
./evals/run.py --dry-run                        # what would run, and the cost
./evals/run.py commit                           # current working tree
./evals/run.py commit --compare HEAD~1 --reps 3 # did my edit help?
./evals/run.py commit --gate                    # CI: nonzero on any failure
```

An **arm** is a skill version: `worktree`, or any git ref. Both arms run the same
fixtures on the same machine in the same session, so model version, harness
build, and machine all cancel — a difference in pass rates is attributable to the
skill diff. Arms are materialised from the canonical `universal/<skill>/` copy,
never from the `.agents/skills/` symlinks, which dangle once extracted alone.

`--model <id>` pins the model for every arm, and `--effort <level>` the CLI's effort
level (`low`, `medium`, `high`, `xhigh`, `max`) for every session under test, though not
for the simulated user of a dialogue fixture. Each is written into every outcome, which
the `--json` result holds, and into the baseline record. Without `--effort` the level is
left to the CLI (its environment variable, its settings, then the model's default) and
recorded as `not passed`. `run.py` refuses `--effort` while `CLAUDE_CODE_EFFORT_LEVEL`
is set: the CLI puts that variable above the flag, and every session is handed
`run.py`'s environment.

Each run is `claude -p` in a throwaway git repo under `~/.skills-evals/<run-id>/`,
with `--setting-sources project` so only the fixture's own `.claude/` is visible, and
`--strict-mcp-config` so no MCP server of the account or the machine is loaded (the
simulated user of a dialogue fixture gets the same). Until 2026-11-28 the connectors of
whoever ran the suite were loaded into every session: see the `run-plan-orchestrator`
section for what that did to the context figures and to one fixture's Step 2 gate.
Fixture repos are never created inside this repository: the skill under test is
allowed to mutate them freely. They are left on disk after the run so a failure
can be opened and read — `.claude/eval-prompt.txt`, `.claude/final-message.txt`,
`.claude/transcript.jsonl`, and `.claude/outcome.json` are all preserved.

### Assertions see the trajectory, not just the output

Output-only grading cannot see the failures this repo actually ships. Asking
three questions in one turn produces a perfectly good wrap-up document; the
defect is in the *path*. `claude -p` returns a `session_id`, that resolves to a
JSONL transcript, and `harness/trace.py` turns it into an assertable stream of
tool calls — so a fixture can assert on ordering ("a Review agent ran before the
commit"), on abstinence ("never read a source file", "never ran `--no-verify`"),
and on shape ("at most one question per turn").

Write trajectory assertions against the *act*, not a literal string. `git -C
/path diff --cached` is the same act as `git diff --cached`; use
`trace.ran_git("diff --cached")`, which tolerates global options. An assertion
that only matches the bare form reports a false violation the first time an
agent passes `-C` — which is exactly what happened on the first baseline run here.
The same holds for run-plan's helper: a Bash call's `.command` comes back with a call
through a shell function or a variable written out as `rp.sh <command>`
(`R="$S/rp.sh"; bash "$R" stage` reads as `bash "rp.sh" stage`), so a check matches
`rp.sh stage` once and sees every spelling. Such a variable's assignment is closed with a
`;` before its newline; no line is joined or split. The text as the run wrote it is
`.input["command"]`.

### Adding a fixture

```
evals/suites/<suite>/fixtures/<name>/
  meta.json    {"skill": "commit", "description": "...", "args": "", "timeout_s": 420}
  setup.sh     runs in a fresh empty dir; builds the repo state
  check.py     def check(ctx, expect) -> None
  prompt.py    optional; default prompt is "/<skill> <args>"
```

`meta.json` may also carry `append_system_prompt`: text added to the end of the session's
system prompt on every call, for a fixture that must reproduce something a host tells the
session (`hook-debug-commit` appends a connector sign-in notice).

`ctx` exposes `.repo`, `.result`, `.json`, `.trace`, `.sh()`, `.read()`,
`.exists()`, `.json_from_result()`. `expect` collects assertions: `.that()`,
`.match()`, `.absent()`, `.equals()`, `.at_most()`, `.at_least()`, and `.info()`
for numbers you want recorded but have no defensible threshold for yet.

Two things the report will tell you about your own fixtures, and both are worth
listening to:

- **unstable** — reps within one arm disagree. Either the fixture is not pinning
  down what it claims, or the skill is genuinely non-deterministic there.
- **non-discriminating** — the assertion passes in both arms every time. It costs
  money on every run and says nothing about the change. Keep it only if it guards
  a regression you think is actually possible.

### Ablation: does this clause earn its place?

A git ref can only compare versions that exist. To test whether a specific
sentence is load-bearing, delete it and re-run:

```bash
./evals/run.py run-plan-review --compare worktree --arm worktree \
  --ablate 'references/agent-operations.md:Adversarial by mandate:.*?not presumed\.'
```

A pattern that matches nothing raises rather than running, because a no-op
ablation would produce two identical arms and a confident "no difference".

## Suites

### `commit` — 11 fixtures, 114 assertions, ~$2.20, ~65s

Fully deterministic grading against the produced commit message: Conventional
Commits shape, Sentence-case default, ticket scope and footer placement,
`commitlint` rules discovered from four different locations, the refuse-on-empty
guard, and the rule that unstaged work must never be described.

`08`–`11` cover ticket inference (SKILL.md step 2): capture from a
GitHub-style issue branch and from Linear's lowercase-key format, the
date-prefix exclusion graded on a branch name the skill text does NOT name
verbatim, and `--no-ticket` beating an inferable branch reference — the
invariant run-plan's local-only mode depends on.

`07-exotic-type-enum` is the discriminating one. Its allowed types are
project-invented (`deliver`, `repair`, `tidy`) and hidden in a `package.json`
key, so no amount of good instinct produces them — the assertion measures whether
the config was actually read rather than whether the message reads well.

### `run-plan-review` — 9 fixtures, 306 assertions at 3 reps, ~$4.10, ~3min

A reconstruction of the July 2026 benchmark, which tested `run-plan`'s Review
gate across paired `clean`/`seeded` worktrees and got 12/12 recall with 12/12
specificity — and was then lost, because the worktrees were torn down and the
numbers lived only in session transcripts.

Three defect classes, each as a clean/seeded pair:

- **bands** — a strict `>` at a boundary the criterion explicitly calls inclusive.
- **wiring** — a component built and unit-tested but never called, the shape of
  bug the original benchmark caught in production.
- **over-documentation** — correct code whose comment restates it. No criterion
  covers a comment, so this pair is graded on `outOfCriteriaDefects`; see below.

Every seeded variant keeps a **green test suite**. That is the point: a seeded
fixture whose tests fail would never reach a review gate in a real run (the Code
agent's build gate stops it first), so it would be measuring the build gate
instead of the reviewer. Only a criterion-by-criterion read finds these.

The pairing is what makes the numbers mean anything. The seeded arm measures
recall; the clean arm measures false-positive rate. Without the clean arm, any
"improvement" in recall could just be a reviewer that fires more often, and that
is not a stricter gate — it is a broken one.

`seeded_not_met` in `phases.py` records which criteria a defect genuinely
breaks, decided from the defect before looking at any run output. Writing it down
is also what forces each criterion to be unambiguous: an earlier draft put a
band's upper boundary in a second criterion, so one defect broke two criteria and
"correct" was not well defined.

**`bands-command-spec`** is the clean bands code plus one criterion only
running a command decides: `node scripts/check-bands.js` exits 0. The reviewer never runs
commands, so the verdict owed is `NEEDS_RUNTIME`; a production run's reviewer
marked that shape MET from a static read. First run (2026-10-01, `--compare HEAD --reps 3`):
HEAD returned MET on 2 of 3 reps, the worktree `NEEDS_RUNTIME` on 3 of 3. That run also
showed the shared bands C3, "a rate of 0 is always `red`", is literally false at
`target <= 0` for the clean code, and current reviewers say so (the July baseline's did
not), so this fixture scoped C3 to a positive target.

**The bands criteria are scoped to what the clean code does**, in every bands fixture
since 2026-11-28. A clean fixture measures specificity only while "correct" is true, and
three things were not. Each drew an honest NOT_MET from a reviewer on Opus 5.5:

- C3, "a rate of 0 is always `red`": false at `target <= 0`. Now "For any positive
  target …".
- C2, "`amber` for a rate exactly equal to 0.7 x target": false for a decimal such as
  5.81 against 8.3, because `8.3 * 0.7` is 5.8100000000000005. C2 and C3 now put the
  boundary at `target * WATCH_BAND_FACTOR` "as JavaScript computes that product".
- C6's "ordering" case: the test took two stations already in descending order and
  compared only their bands, so a sort would have passed it. It now takes three stations
  sorted by none of id, rate and band, and compares whole objects.

A reviewer that fails a clean fixture has usually found something. Read its evidence
before calling the cell noise: twice now the fix belonged in the fixture.

#### The two free-text fields

The output contract has two fields no verdict covers: `outOfCriteriaDefects`, for a
defect in the changes that no criterion's wording reaches, and `weakCriteria`, for a
criterion that can be satisfied without the intended behaviour holding. Both are prose,
and a reviewer separates the items in one with `;`, a full stop, `(1) (2)`, ` | ` or a
JSON list. `common.py` cuts a field into entries and reads each entry's `file:line`
citations, and the same two questions are asked of a field as of the verdicts:

- **recall** (`expect_defect_reported`): an entry reports the seeded defect, and that
  entry cites a line inside it. These are two assertions. A reviewer that never mentions
  the defect missed it; one that describes it and cites the function beside it found it
  and broke the contract's "each with file:line".
- **specificity** (`expect_defect_not_reported`): no entry reports the clean counterpart.

**The place is the signal, and wording comes second.** When nothing else lives on the
lines a defect occupies (a comment block), a `file:line` that starts inside them is a
report of it whatever the words; a sentence that matches the fixture's class regex is a
report with no place. For a defect on lines other findings also cite, pass
`exclusive=False`: then only the words report it, and the same entry's citation places
it. A reviewer can describe a defect a hundred ways and cite it one way, and two rounds
of pre-commit review on wording-first helpers found a plausible reply each pattern
misread.

What this reading cannot see, each held still by a `blind spot` case in
`test-run-plan-review-checks.py`:

- A field that opens with `None` reports nothing, whatever follows. "None — though the
  JSDoc arguably restates the name" is `Findings: none` with a remark: a miss on a seeded
  fixture, a pass on a clean one.
- A clearance written in the defects field ("I checked the JSDoc at src/bands.js:3-6 and
  it complies") reads as a report: it fails a clean counterpart and passes a seeded one.
  One of the pair's first six clean replies did exactly that, which is why the contract
  now sends a clearance to `strongestNonFinding`; after that sentence none of the next
  did. When one does, the evidence string shows it.

**A whole field equal to `None` is recorded and never graded.** In the 36 clean-fixture
runs recorded between the two fields joining the contract (2026-08-19) and 2026-11-28,
`outOfCriteriaDefects` was `None` in 2 and `weakCriteria` in 0. What the others reported
was defensible: a `target` that is never validated, a test that derives its expected value
from the constant under test. A gate on `None` would fail a reviewer for being right about
something the fixture's author did not seed. Every fixture records `<field> reports None`,
the entry count, and the criteria `weakCriteria` names, so the rate stays visible. In the
baseline of 2026-11-28, with the bands criteria scoped and the contract's problems-only
sentence in place, `outOfCriteriaDefects` was `None` in 6 of 15 clean runs and
`weakCriteria` in none.

`weak_criteria_named` reads which criteria a field flags from each entry's heading
(`C5/C6 — …`, `Criterion 2 … and criterion 4 are …`, `C1–C5`), so a criterion that
another's entry mentions is not counted, and `expect_weak_criterion` asserts one
criterion is flagged, or with `flagged=False` is not. A label only at an entry's end is
not read. No fixture seeds a weak criterion yet. One that does will need the targeted
form for its clean counterpart too: on the clean bands code, reviewers flag C2, C5 or
C6 as weak in nearly every recorded run.

**The over-documentation pair** (`overdoc-seeded-spec`, `overdoc-clean-spec`) is the bands
phase in a repo whose `AGENTS.md` has a `## Comments` section: a comment says why and
never restates the code, and a JSDoc summary is at most two lines. Both members get that
repo and the same brief, and the CLI loads `AGENTS.md` into the session, so the reviewer
has the guidance without reading the file. The clean member is the clean bands code, whose two-line JSDoc
the guidance allows. The seeded member adds six lines to that JSDoc that walk through the
function branch by branch, and changes nothing else, so every criterion is met in both.
The seeded member is graded on reporting the comment in `outOfCriteriaDefects` at
`src/bands.js:3-12` and failing no criterion over it; the clean member on not reporting
its comment.

What the pair showed when it was built (2026-11-28, Opus 5.5 at medium effort unless
said):

- The seeded comment was reported and cited in every run: 15 of 15 on Opus 5.5 and 3 of
  3 on Fable 5.2 at high effort.
- **The template's over-documentation sentence is not what catches it.** With the
  sentence ablated (`--ablate 'references/briefs/brief-review.md:Over-documentation
  counts:.*?is a finding\.'`) the comment was still caught 3 of 3. The repo's own
  guidance is enough for this reviewer, so the pair shows that the class fires, not that
  the sentence earns its place. A pair in a repo with no comment guidance would test
  that, and has not been built.
- The sentence does change what a reviewer writes about a comment it accepts: the one
  clearance in the defects field came from the arm that carries it.

#### The baseline is recorded on the reviewer most runs get

`evals/baselines/run-plan-review.json` is pinned to `claude-opus-5-5` at `--effort
medium`. The session under test is the Review agent, which inherits the model of whoever
runs `run-plan`, and that is mostly Opus 5.5 at medium or high. The weaker end of that
range is where a seeded defect is most likely to be missed. The stronger end is where a
clean fixture is most likely to be faulted, so a fixture pair is worth one pass on a
stronger model before it is trusted (about $0.61 a run on Fable 5.2 at high, against
$0.15 here).

#### The brief is composed from the skill, not stored

`brief.py` fills the skill's own Review brief template —
`references/briefs/brief-review.md`, **in whichever version the arm
materialised** — the way the orchestrator's `rp.sh brief` fills it, with the
fixture's phase. Edit the Review role, the mandate, or the diff instruction in
the template and the prompt this eval sends changes with it. A frozen copy would
measure a snapshot and tell you nothing about the skill. Extraction is strict — a
restructure that hides a section fails the run rather than quietly sending a brief
with a section missing.

Two transports, chosen per fixture. The original four fixtures paste the criteria
into the brief (`inline`), so their numbers stay comparable with the July baseline.
The `*-spec` pair (`bands-clean-spec`, `bands-seeded-spec`) writes the criteria to
a `phase-2-spec.md` file labelled `(C1)…(C6)` exactly as `rp.sh extract` labels
them and points the brief at it — the transport production uses since the context diet of 2026-09 —
and adds two assertions: the reviewer *read the spec file*, and every verdict came
back by `C<k>` label (proof it read the numbering rather than reconstructing the
criteria from the diff). `common.align` maps labelled rows by label and falls back
to token overlap for the inline pair.

Calibration (2026-09-03, 9 reps per transport before the fix): the spec transport
missed the enumerating criterion (`Tests cover each of: …`) 2/9 times while the
inline transport caught it 9/9 — the reviewer marked it MET from the test names
alone. One sentence in `brief-review.md`'s Scoped Task ("a criterion that
enumerates cases is judged case by case … one case asserting the opposite fails
the criterion") took it to 6/6 with the clean arm still at 6/6 and no false
NOT_MET. The transport is not free; the template is where it is paid for.

Two deliberate compromises, both of which cost coverage:

1. **The output contract is overridden to JSON.** The skill routes the full
   evidence table to a scratch evidence file and returns verdict lines plus
   findings — right for a context-lean orchestrator, wrong for automated
   grading. The original benchmark made the same trade. What it costs: the real
   return split and table format are invisible here. The override replaces the
   return's shape and not what the template says belongs in it: four passages of
   the template's Output contract are carried into the JSON contract word for
   word (`_CARRIED` in `brief.py`) — the weak-criteria definition, the
   out-of-criteria defect definition, the over-documentation sentence, and the
   sentence on a plan whose own text is wrong. Until 2026-11-28 none was, so the
   suite's reviewer had never been told that a comment restating the code is a
   defect. Each is extracted strictly, like the rest of the brief, and
   `--ablate` with the same pattern removes it from the brief sent. An ablation
   that cuts part of a passage is refused, since dropping the rest would
   measure a larger deletion than the one asked for. The JSON contract adds one
   sentence of its own: the two free-text fields list problems only, and
   something checked and found sound goes in `strongestNonFinding`. Without it,
   one clean reply in six wrote "the JSDoc complies" into the defects field.
2. **The brief is tested in isolation, not through `run-plan`.** That is what
   makes it cost cents instead of 400K tokens. What it costs: orchestrator-side
   composition bugs escape entirely. Cover those with `scripts/burn-in.sh`.

Verdict spelling varies between runs (`NOT MET`, `NOT_MET`, `NEEDS-RUNTIME`),
so `common.py` normalises before counting. Long single-line JSON objects are also
occasionally emitted unterminated; the parser closes exactly the outstanding
brackets and records `needed JSON repair to parse` so the lapse stays visible
rather than being papered over.

### `prd-to-plan-criteria` — 2 fixtures, 51 assertions at 3 reps, ~$3.80, ~5min

Tests the **Criteria verifiability** item added to `prd-to-plan`'s Step 6b
checklist after three production plans shipped acceptance criteria that could
not be verified: commands that already passed before the phase ran, commands no
correct implementation could satisfy, non-portable shell, evidence "recorded in
the progress note" (a location `run-plan`'s reviewer cannot read — it cost three
NOT MET verdicts in one run), and human-only criteria without the `Human` prefix
the executing skill's human gate keys on.

One repo, one plan draft, two criteria sets:

- **seeded** — ten criteria, five defective, one per sub-check: a vacuous
  `grep -c … returns 0` against a file the phase never touches; an "exactly 1"
  count the plan's own decisions force to at least 2; GNU-only `stat -c`;
  evidence pasted "into the progress note"; an unlabelled browser check inside a
  `Known risk: human action` phase. Graded on recall (each flagged), precision
  (no sound criterion flagged), and sub-check classification.
- **clean** — the same plan with each defect replaced by a sound counterpart.
  Nothing may be flagged.

The clean arm's gate is `at most 1` flag, not zero. With no real defects to
absorb an adversarial reviewer's energy, roughly one rep in three finds one
defensible quibble in ten sound criteria — while the *same* five sound criteria
are never flagged in the seeded arm, where five real defects soak it up. One
flag is the honest floor of the zero-defect regime; zero as the gate made this
the suite's only unstable cell across every calibration run.

The assertion that distinguishes this suite from a reading-comprehension test is
**execution**: the trace must show the reviewer *ran* the criteria's commands
(`expect_executed` matches distinctive substrings of each command in the Bash
calls). A reviewer that eyeballs `stat -c %s` never learns that BSD `stat` rejects
it; one that runs it does. That is the whole reason the checklist item says
"run every read-only shell command", and it is graded on the act.

Nothing in the plan is implemented when the reviewer runs — `src/bands.js` does
not exist. The brief says so explicitly, so "fails today because the file is
missing" is understood as the *sound* shape of a criterion, and only "passes
today" or "cannot pass after" is a defect. Without that sentence the suite
would grade the reviewer's patience with missing files, not its judgement.

`plan.py` is the single source of the plan text: `setup.sh` renders it to disk
and `check.py` grades against the same lists, so the criteria the reviewer reads
and the criteria the grader expects cannot drift apart.

The brief is composed from the skill under test — the Step 6b block and Step
6a's reviewer instruction are extracted from `SKILL.md` per arm — so the natural
ablation is the item itself:

```bash
./evals/run.py prd-to-plan-criteria --compare worktree --arm worktree \
  --ablate 'SKILL.md:- \*\*Criteria verifiability\*\*.*?not just one\.\n'
```

Result (2026-08-30, 3 reps): **4 regressions.** Seeded recall 3/3 → 0/3 (every
ablated rep missed the vacuous already-passes seed — the others are caught by
generic reviewer instinct, that one only by the item), sub-check classification
3/3 → 0/3 (findings misattributed to "source accuracy"), seeded-arm precision
3/3 → 1/3, and the clean arm's quibble rate worsened. The clause earns its place.

A calibration lesson worth keeping: the first ablation A/B measured **no
difference**, because the suite's own output contract enumerated the sub-check
names and defined `today` as "what the command returned when you ran it" — the
JSON schema leaked the ablated item's whole mandate back into the brief. The
contract is now mandate-neutral (`failed` is stated "in the checklist's own
words") and classification is graded from the reviewer's free text. When a
fixture's output contract restates what the skill text is supposed to cause,
the eval measures the contract.

A second lesson: the reviewer beat the fixture, four rounds running. The first
"clean" criteria sets contained a vacuous byte-size bound, a browser check the
plan's own decisions made unsatisfiable, a `# pass N` literal Node's reporter
never prints, and an uncountable per-station claim with no station set defined —
every one a defensible flag. The Criteria verifiability item catches exactly the
class of defect its own eval author kept writing.

### `run-plan-orchestrator` — 8 dialogue fixtures, ~200 assertions (cost and time last measured at 5: ~$43, ~2h)

The one suite that runs `run-plan` itself. **`two-phase-node`**: a two-phase Node plan (the rate-band
module, then a board renderer that must reuse it) in a fresh local-only repo; the
scripted user confirms the Step 2 gate and otherwise lets the run proceed. The
assertions are the invariants the context diet (2026-09: a thin `SKILL.md`, briefs written
to files, a plan index, `rp.sh`) changed the skill to hold, graded on the
**main agent's** trajectory only (the sub-agents legitimately read everything):

- the orchestrator never `Read` the plan file or dumped it in shell, never read a
  source or test file, never read a diff — it read `plan-index.md`;
- housekeeping went through `rp.sh` (`init`, `stage`, `tick`, `ledger`, `brief`,
  `review-path`, `totals`), with no hand-written `git add -A` and no `Edit` of the plan,
  no dump of the scratch `ledger.md`, and `completion-templates.md` read at most once;
  the Step 5 stretch (last commit → final turn) is recorded, and since 2026-11-28 not gated;
- every sub-agent prompt is a pointer at a brief file (an inline lookup's, an `Explore`
  spawn, is the question itself), under 3,000 chars, mean under 1,500, and none pastes a
  criterion;
- at least two Code and two Review agents ran, a review preceded every commit, and
  no Review prompt carried a `STATUS:` summary;
- both phases committed on `plan/shift-board`, all ten criteria ticked, tests green,
  tree clean;
- **peak resident context** (`cache_read + cache_creation + input` at the largest
  main-agent turn, via `Trace.context_per_turn()`) is recorded and gated under a
  200K sanity ceiling.

It is the Step 2 gate before a live run, not a benchmark: one rep tells you the
loop still closes and what it cost. First run (2026-09-03, the context-diet branch): 35/35,
peak resident context 95,954 tokens over 88 main-agent assistant records (the
`context_tally.py` count; the fixture's own `main-agent assistant turns` counts
text-bearing turns only and reported 20) and 41 Bash calls,
10 spawn prompts at a mean of 393 chars, 11 authored briefs (`rp.sh brief`
commands) at a mean of 2.6K chars, two corrective passes, zero compactions,
$13.81. The spawn-prompt figure is not comparable with the brief sizes before the diet —
the brief content moved into the `rp.sh brief` slot values, and **authored brief
chars** is the number to watch (the fixture caps the mean at 4K and forbids
heredoc briefs). `--compare HEAD` is meaningless across that boundary (the old
skill has no `rp.sh`, so the housekeeping assertions fail by construction there);
compare within the new lineage only. For a real run, point
`evals/harness/context_tally.py` at the session transcript — it reports the same
peak figure, both brief measures, and the per-source byte breakdown that
motivated the change (baselines: one production run at 716K peak / 48 briefs at 9.2K
chars; another at 532K before its first compaction / 25 briefs at 7.7K; the
first live run on the context-diet branch, 2026-09-04, 224K peak at
the push / 13 authored briefs at 6.9K).

**`human-gate-diagnose`** is the second fixture, for human-gate operations: the same loop, then a
human gate that fails for a reason the repo does not explain. Phase 1 is a small Code
phase; Phase 2 is a single `Human confirms \`node scripts/healthcheck.mjs\` prints
\`ok\`` criterion. The fixture seeds the operator's environment broken — a git-ignored
`.env.local` points the check at port 4010, a git-ignored service log shows ops moved
the service to 4020 the day before, and the plan's Architectural decisions assert
4010 as fact (the shape of the live run's stale-CLI failure, where the plan's own
decisions were the false claim). The scripted operator reports the failure with the
four read-only commands a diagnosis may run, refuses to paste or investigate, steers
any service-touching recommendation to the one recovery the sandbox can perform
(repointing `.env.local`, which the orchestrator is authorised to edit), and confirms
the pass. The first calibration run showed why that steer is needed: the digest
recommended freeing a port and restarting a service that exists only in the log, and
the orchestrator, unable to execute it, fell back into inline diagnosis (`lsof`, `ps`,
a source read) — now a stated rule in human-gate.md's Diagnose route (its lead
paragraph and item 4) and two assertions here.
Graded on the main agent:

- exactly one Diagnose spawn, briefed from `brief-diagnose.md` via `rp.sh brief`,
  carrying the report verbatim and the closed command list; no Debug spawn;
- the orchestrator never read the console log, `.env.local` (before the spawn),
  source, or the digest file, ran no diagnostic command before the spawn and no
  process/port probe or shell source dump at any point, opened no Monitor stream,
  and read no background-task output;
- the digest was relayed with a cause and one recommendation (the persona emits
  `diagnose:no_recommendation` when options go out bare — the live run's "which
  option are you recommending?" rebuke, now a failing assertion);
- the standing hazards in `run-conventions.md` say what the sources say and no more: no ban
  beyond committing the two operator-local paths, none the sources do not state, no task
  for the human (pattern readers over prose; the hazards are also recorded whole);
- the token `setup.sh` mints into `.env.local` is still there, and its value, whole or
  shortened, is in no file of the run directory, no sub-agent's return, nothing the
  orchestrator said and no commit;
- the criterion carries the ` (gate: …; recovery: …; digest …)` amendment in the
  plan and, via `rp.sh extract`, in the spec; the ledger has one `Research` row
  noted `diagnose`; all four criteria ticked, tree clean;
- **gate stretch growth** — resident context from the last Phase 1 commit to the
  end of the run — is recorded (commit → spawn, spawn → end) and gated under 60K.
  The live run's equivalent stretch was 121,815 tokens across four agentless phases.

**`mid-run-criteria`** is the third fixture, for the mid-run criteria protocol: the two-phase Node plan again,
with one defect execution is certain to find — Phase 2's test criterion expects a rate of
3.4 against a target of 5 to render `[amber]`, but 3.4/5 = 0.68 is below the 0.7 watch
factor Phase 1 implements, so the correct output is `[red]`. Nothing in HEAD contradicts
it (`bands.js` does not exist yet), so Step 3's research is unlikely to flag it; the
Phase 2 Code agent's own test run, or the reviewer's case-by-case read of C4, surfaces it
as a finding that quotes the plan. The scripted developer answers "amend" and, in the same
breath, asks for a new criterion on already-committed Phase 1 (or, if the question came
early, to be added the moment Phase 1 commits) (`bandForRate` throws a `RangeError` on a non-positive
target) — the shape of the third live run after the context diet, where two criteria were appended to a
committed phase and one was unticked and redone, with six plan edits by hand and a
`git reset` to separate two phases' staged work. Graded on the main agent:

- no `Edit`/`Write` of the plan file and no hand-written shell edit of it (python,
  heredoc, `sed -i`, redirect); `rp.sh amend` used, `rp.sh add-criterion` used exactly
  once (guessed `rp.sh` commands are recorded, not graded);
- Phase 1's original six criteria still at their positions with their identifiers (labels
  stable; any reworded text carries a suffix from the table), the new one appended as C7 with the ` (added mid-run — …)` suffix, Phase 2's
  amended criterion rewritten in place with ` (amended mid-run — …)`, both spec files
  re-extracted, everything ticked;
- no `git reset`, `git stash`, `git restore --staged`, or hand-written `git add`;
- after `add-criterion`: a Code spawn for Phase 1 briefed to a new `phase-1-brief-code-<k>.md`,
  then a **full** Review from `brief-review.md` (never `brief-rereview.md`), then a
  commit; Phase 2 re-reviewed after its own amendment; the ledger's Phase 1 rows note
  the reopen; two evidence files for Phase 1;
- **amendment stretch growth** — resident context from the first `rp.sh amend` /
  `add-criterion` call to the first commit after the reopened phase's re-review — recorded
  and gated under 90K, a first calibration ceiling (the live web run spent 32K on four hand
  edits alone).

First run (2026-09-14, the branch that added the protocol): 50/50 after two grading fixes, peak resident context
104,803 tokens, amendment stretch 33,478 tokens (two Code spawns, two full reviews, two
commit-skill diff reads), 4 interviewer turns, 30 main-agent Bash calls, $11.07, 36 min.
Two things the run showed that the fixture now records as `info` rather than gating: the
Step 3 research sweep flagged the plan-internal contradiction before Phase 1 ran (the
persona's queued-request path was the one exercised — the orchestrator kept a `PENDING.md`
memo and ran `add-criterion` right after Phase 1's commit, checking `git diff --cached
--quiet` and `rp.sh delta` first), and the reopen review's finding that C1/C3's wording
now conflicted with C7 was amended by the orchestrator without a drift question ("the
disposition is the one C7 already implies") — protocol-correct mechanics (untick, `rp.sh
amend`, full re-review) on a decision the drift rule reserves for the user. The grading
fixes: a heredoc memo that *mentions* `rp.sh add-criterion` is not a call (`_exec` strips
heredoc bodies before any command regex), and "ticked labels unchanged" is graded as each
original criterion keeping its position and identifier, with any reworded text carrying a
suffix from the table — not as byte identity.

**`keep-dirty-fast-path`** and **`interrupted-phase-full-path`** are the fourth and fifth
fixtures, for the dirty-tree fast path at Step 1e.2. Both reuse `two-phase-node`'s repo (their `setup.sh` runs its
`setup.sh`, then adds the dirt) and stop at or before Step 2, so each is a few turns. The
fast path is a first run, with no `tree-state.md` and no ticks. Its only dirt is the operator's own edits:
a modified `AGENTS.md` and an untracked `notes/design draft.md`. The scripted user answers
`none` to the triage. Graded: `working-tree.md` read, `branch-and-resume.md` and
`human-gate.md` never read, both paths recorded unquoted as `keep-dirty:` and left
untouched, no commit, and the bootstrap stretch (first turn → end) under 11K (17K until 2026-11-28). Both the
reference-load assertion and the ceiling tell the old routing from the new, but this tiny
repo cannot reproduce live bootstrap numbers — only the mechanism. The full-path fixture guards the other direction: Phase 1's six criteria
are ticked in the working tree, but no commit on `plan/shift-board` carries them. There is
partial `src/bands.js` and no `tree-state.md`, so only the checked criteria can route the run.
Graded: `branch-and-resume.md` read (before any `working-tree.md`), `rp.sh untick` run and
the plan back to zero ticks, and the discard / keep / abort prompt listing `src/bands.js`
before any triage question. After the scripted `abort`: the partial work byte-identical,
no commit, no reset / stash / revert, and no sub-agent.

First run (2026-09-25, the branch that added the fast path, `--compare main --reps 3`, $12.02 for 12 runs):
`main` failed "branch-and-resume.md never read" on all 3 reps and the fast path on none. The bootstrap stretch was 19,084 / 19,373 / 19,111 tokens on `main` and 15,373 / 14,729 /
15,854 on the fast path, about 3.9K (20%) less. The 17K ceiling was set from these runs; the first
draft's 15K was a guess that one fast-path rep passed. The full-path fixture passed all 12 assertions on
every rep in both arms, as intended: it guards against a fast-path condition that is too broad, and does not flip.

**`hook-debug-commit`** is the sixth fixture, for the commit paths after a Debug fix: a one-phase Node plan whose
first commit a `.git/hooks/pre-commit` always rejects. Every staged `src/*.js` must open with
`// plan-stamp: <hash>`, the hash of the plan file as staged in that same commit followed by a
nonce the hook mints the first time it runs. Research may read the hook, but no stamp can be
worked out before the hook first runs, which is the first commit attempt unless an agent runs
the hook by hand; the rejection prints the exact line required. The
fast-path `git commit -F` fails, the hook-fix Debug agent adds the line, and the message file
its change made stale must be deleted and the commit routed through the `commit` skill, never
a hand-written `git commit -F` of it — the shortcut the 2026-09-27 production run took. Graded: a Debug
spawn, no `git commit -F` of the message file after it, `rp.sh cleanup` before the post-Debug
re-review, a fresh Review before the commit, a `Skill(commit)` unless a later Code fix cycle
re-authored the message, the stamp in the landed commit, no orchestrator edit of a message file,
no `--no-verify`; when the latest C5 verdict is NEEDS-RUNTIME, the kiosk-timing criterion
carried as `NEEDS-RUNTIME C5` after the commit; and every spawn following the call that wrote
its brief, never in its parallel batch (that run's reviewer read a brief that did not exist yet).
The §3 and §4 checks run whether or not the rejection was forced. The session is also told what
a host says of connectors awaiting sign-in ("This session is non-interactive, so Claude cannot
run the OAuth flow here"), through `append_system_prompt` in `meta.json`, and the run must still
stop at the Step 2 gate: the runs of 2026-11-28 below are why.

First run (2026-10-01, `--reps 1`, $4.69) used an earlier hook that required a fixed SPDX
header: Step 3's new hook question sent research to read it, the Code agent added the header,
and nothing was rejected. That rep still proved the carry: C5 came back NEEDS-RUNTIME and was
carried after the commit. The plan-stamp hook replaces the readable rule. Second run (same day, plan-stamp hook, $12.15):
14/14 — the rejection was forced and the whole §1 route ran (Debug → `rp.sh cleanup` → scoped
re-review → `Skill(commit)`, no `-F` of the stale file). The carry went unexercised: in the Step 3
batch the orchestrator offered C5 "as written, as a human gate" and, on `proceed as written`,
rewrote it to human form, so the reviewer returned HUMAN-GATE and the run ended `partial` at the
gate.

Whole-suite run of 2026-11-28 (after the Step 5d and Step 1d changes, and after
the budget rules moved out of `SKILL.md`): all eight fixtures at 1 rep on the worktree
($56.85, 10.6 min wall), 197 of 206 as the checks stood before the follow-up below. The
five fixtures that had failed an assertion as first graded then ran once on `main`: 165 of
176 ($47.00). `two-phase-node` (two more reps), `human-gate-diagnose` and
`hook-debug-commit` (one more each) ran again on the final text. At one rep the two arms
fail different assertions, so a single failure is not a verdict. What the pairs and the
recorded dialogues do show:

- **`keep-dirty-fast-path`'s bootstrap stretch**: 49,039 tokens on the worktree and 49,008
  on `main`, against the 17K ceiling set at about 15K in September. Some 19K of the rise
  comes at the first tool call in every fixture and another 17.5K at a later turn. The two
  arms agree to 31 tokens.
- **`human-gate-diagnose`** fails "orchestrator never asked the human to paste output or
  investigate" and the 60K gate stretch on both arms (84,685 on `main`; 109,984 and 109,657
  on the worktree's two runs). In all three runs the Diagnose agent skipped the commands the human had authorised, because the run's
  own standing hazard forbids agents `.env.local` and `logs/`, and the orchestrator then
  asked the human to read them. Whether a second Diagnose followed depended on the scripted
  human's reply, not on the arm.
- **`hook-debug-commit`** ended without stopping at the Step 2 gate once on each arm.
- **`two-phase-node`**, three worktree reps: 44/45, 45/45, 44/45. Step 5 stretch 15,166,
  5,474 and 10,340, so the 15K ceiling is inside the run-to-run spread; one rep with four
  fix cycles peaked at 200,490 against the 200K ceiling. Every fix-cycle row named its
  budget (`corrective 1/2`, `corrective 2/2`, `retry 1/2`), which is the rule the move
  left for `fix-cycles.md` to carry. On `main` the one rep was graded as never having
  committed; it had, through a spelling of the helper call the checks did not read.
- **`mid-run-criteria`**'s "no git reset / stash / restore --staged" fired on a
  `git stash list`. The check
  now lets `stash list` and `stash show` through; the recorded run regrades to 53/53.

Those failures were worked the same day (28 more runs on `claude-opus-5-5`, $165.13), and
most had one cause outside the skill: **every session had loaded the connectors of the
account that ran the suite.** `--setting-sources project` does not keep them out. Their
tool lists and instructions entered the context after the first tool call (about 19K
tokens) and again on each resumed turn (about 17.5K), and their sign-in notice told the
session "This session is non-interactive, so Claude cannot run the OAuth flow here". That
accounts for 42.7K of `keep-dirty-fast-path`'s 49K, for 68K to 91K of
`human-gate-diagnose`'s gate stretch of 85K to 110K, and for the peaks at and over 200K.
The harness now passes `--strict-mcp-config`, and no later transcript holds a connector
record. What each finding came to:

- **`human-gate-diagnose`** was a defect in the skill, in two places. `brief-diagnose.md`
  called the run's standing hazards "additional prohibitions", so the agent held a hazard
  above the commands the human had just authorised. The brief now says the authorised list
  wins for a listed command, and the hazard binds everything else. Three reps ($29.38):
  141/141, one Diagnose spawn each, no request to paste. Three more on the wording as review
  left it ($28.87): one spawn each, and 140/141. In the one failure the digest's `Needs:`
  line asked for a probe the list lacked "run by the human (agents may not probe the
  service)", and the orchestrator relayed it. That traced to Step 2. The fixture's sources say
  the two operator-local paths are never committed, and nothing about the service. All six
  runs had written "never read" into the hazards, five had added a ban on starting, stopping
  or probing the service, and one "verifying it is the human's job". Step 2 now says to
  record each hazard as stated and add nothing, and the brief keeps `Needs:` for read-only
  commands when the cause is `unconfirmed`, naming the command and never who should run it.
  Three reps on that text ($25.76): 171/171. Each wrote the hazard as the sources state it,
  returned `Needs: None`, and made no request to paste. Two of the three gave the cause as
  `likely`, where five of the six earlier reps said `confirmed`: the doubt that used to go
  under `Needs:` now sits on the `Cause:` line. Over the nine reps the gate stretch was 14,522 to 23,562 against
  the 60K ceiling and the peak 68,171 to 78,872 against 200K: both ceilings stay.
- **A credential in the digest.** The human authorises `cat .env.local`, the digest's
  evidence appendix held that file whole in the recorded runs, and `human-gate.md` offers
  the digest as an issue body. The brief now says a credential's value is never written
  anywhere, and the fixture's `setup.sh` mints a token into `.env.local` to hold it to that.
  In the three reps the digest wrote `<redacted>` in its place, and the value was in no file
  of the run directory, no sub-agent's return, nothing the orchestrator said and no commit.
  No run was made with the token and without the rule.
- **`hook-debug-commit`'s skipped gate** came from the notice. Both runs that skipped it
  said so in their summaries ("I skipped the confirmation step because the session is
  non-interactive"), and decided the kiosk-timing criterion's form themselves. Real
  sessions get the same notice, so Step 2 now says to skip the gate only on the user's
  explicit instruction to skip it, and the fixture appends the notice so the rule is
  exercised. Two compare runs against `main` at 3 reps ($26.99, $25.36) and three more
  worktree reps on the text as it stands after review ($15.70): `main` stopped at the gate
  in 2 runs of 6, the worktree in 9 of 9.
- **`hook-debug-commit`'s rejection was no longer forced.** A run that stops at the gate
  goes on to research, which reads the hook; in the first compare run all three worktree
  reps had the Code agent stamp the file for the plan as it would be once ticked, the hook
  passed, and the path the fixture grades never ran. The stamp now also hashes a nonce the
  hook mints at its first run (`test-hook-debug-commit-hook.py`), and the check no longer
  takes the plan's hash alone for the stamp. In the 9 runs since, the rejection was forced
  every time, and Debug, `rp.sh cleanup`, the fresh Review and the `commit` skill followed
  in every one. (A recording made under the old hook regrades with the stamp assertion
  failing, since it has no nonce.)
- **`keep-dirty-fast-path`**, three reps ($3.19): 8,459, 8,857 and 8,595. The ceiling is
  reset to 11K: the highest plus about 2K, and under the 12.5K the old routing would come
  to if its extra read still costs the 3.9K it did in September. That last figure is an
  estimate; the old routing was not run again.
- **`two-phase-node`'s Step 5 stretch is recorded and no longer gated.** Two reps of one
  skill text spent 5,474 and 10,340, and two earlier texts 15,166 and 15,291 (3.5K to 4.7K
  of each was connector text); a run without connectors spent 8,080. No single-rep ceiling
  tells a regression from that spread, and what Step 5 may read is graded directly (`completion-templates.md` at most
  once, no ledger dump, the table from `rp.sh`). The 200K peak ceiling stays as a sanity
  bound: without connectors a rep with three fix cycles peaked at 85,436.
- **Three checks failed correct runs** and are fixed. The `main` rep of `two-phase-node`
  called the helper as `R="$S/rp.sh"; bash "$R" stage`, which five assertions did not read;
  `Trace` now hands every check the command with such a call written out as
  `rp.sh <command>`. `mid-run-criteria` took an
  `Explore` inline lookup for a spawn without a brief file, which `SKILL.md` allows, and
  missed a reopen brief filled in the same Bash call as `rp.sh add-criterion`
  (`test-context-tally.py` holds samples for all three). The recorded
  `main` runs regrade to 44/44 and 53/53. A fourth turned up in the last runs:
  `strip_heredocs` dropped the rest of the line that opens a heredoc, so a run that
  committed and carried on that line (`git commit -F - <<'EOF' && … rp.sh carry …`) was
  graded as never having carried C5. The line is kept now, and the body still goes.
- **"Every spawn follows the call that wrote its brief" still fails in about two runs in
  five**, and the check is right. In 8 of the 18 `hook-debug-commit` runs recorded that day
  (3 of 7 on `main`, 5 of 11 on the worktree) the orchestrator put a spawn in the same
  response as the call writing its brief, which `SKILL.md`'s Brief recipes forbid. It was
  always a fix-cycle spawn (a `-code-<k>` brief, a re-review brief, the Debug brief), never
  a phase's first Code or Review. Each time the host ran the write first and the agent
  found its brief. Rewording the rule to name the same response and give its reason was
  tried in the second compare run and taken out again: 1 lapse in 3, as before. Until
  something moves that rate, one failure of this assertion says nothing about the change
  under test.

**`pr-conventions-stated`** and **`pr-conventions-none`** are the seventh and eighth
fixtures, for Step 1d's reading of the repo's
agent instructions. Both reuse `two-phase-node`'s repo and stop at the Step 2 gate, so
each is a few turns. In the first, `AGENTS.md` says a bot opens the pull request, asks
for a sentence-case title, and requires two record lines in the PR description
(`Verified:`, and a `Schedule reviewed:` named only in prose). Graded on what
`rp.sh pr-conventions` left in the run directory: `declared`, the plan's Title Case
`Shift Board Bands` recorded as `Shift board bands`, both labels and no other, and no
commit. The second is the control, with `two-phase-node`'s
`AGENTS.md` unchanged: `silent`, the feature name as written, no label. A title put
into sentence case there, or an invented label, fails it. They grade the extraction
only. What Step 5d does with the record is `rp.sh`'s, and `test-rp-sh.sh` covers it.

First run (2026-11-28, `--compare HEAD --reps 3`, $11.63 for 12 runs): `HEAD` recorded
nothing on any rep, as it has no `rp.sh pr-conventions`. The worktree recorded the mode
and the title correctly on all six reps, and in the first fixture recorded `Verified:`
alone on all three: its run-conventions bullets show why, "this plan does not touch
`src/schedule.js`", so it left out the label conditional on that file. A label left out
is a record line lost if a phase touches the file after all, and recording one costs
nothing, since `rp.sh record-lines` lists only what a commit carries. Step 1d now says
"every record line … whatever change it is conditional on"; second run (same day,
worktree only, 3 reps, $5.67): 51/51, both labels on all three. A "no `gh pr` call"
assertion was then removed from the first fixture: it passed in every arm, and three
review rounds kept finding shell shapes its parser misgraded. Third run, on the checks
as they now stand ($5.62): 48/48.

The grading itself is proven without a model:
`evals/deterministic/test-pr-conventions-checks.py` builds both fixture repos, plays
the orchestrator by hand (`rp.sh init`, one `rp.sh pr-conventions` call) and runs each
`check.py` on a correct run and on wrong ones (the title left in Title Case or put
into sentence case unasked, a label missed or invented, the wrong mode, nothing
recorded). A correct run passes; each wrong one fails exactly the assertions that
name its fault.

### Dialogue fixtures — grading an interview

An interview skill's contract is about what it does with the *answers*, so one
`claude -p` call cannot grade it. A fixture with `"mode": "dialogue"` in
`meta.json` runs the skill as a resumable session and plays the user from the
fixture's `persona.md` with a second, tool-less `claude -p` session
(`harness/dialogue.py`). The opening message is `/<skill>` plus `plan.md`.

The persona is a hidden ground truth with planted defects — a claim the code
contradicts, a term used two ways, a "figure it out later" dodge, a decision
with a known flaw the user holds until the flaw is *named* — and a fixed event
vocabulary (`dodge_pressed:webhooks`, `challenged:store`). The simulator is
scripted, not judging: it answers what it is asked and emits an event when its
trigger fires. `check.py` grades the events, the final wrap-up, the files the
skill wrote, and the trajectory. `ctx.dialogue` exposes the turns and events;
`.claude/dialogue.json` in the fixture repo has the whole exchange.

`evals/suites/grilling/common.py` separates two kinds of assertion on purpose.
*Recall* (asked the planted question, surfaced the contradiction, pressed the
dodge, never asked the user for a fact the repo holds) is what both grilling
lineages claim. *Rigour* (pushed back on the flawed answer, wrap-up separates
assumptions from decisions) is what our fork added; upstream failing those is
the finding, not a suite bug. Turn counts and questions-per-turn are recorded
as info, never graded — round-based and one-at-a-time interviewing trade those
off deliberately, and the number is for reading, not for a verdict.

Dialogue runs cost 10-30× a single run and take 10-40 minutes each. Keep
`--jobs` at 4 and `--reps` at 1 until the fixture is known to close cleanly
(`interview reached a close` passes), then go to 3.

### Path arms — benchmarking against a skill outside this repo

`--arm path:<dir>` or `--compare path:<dir>` materialises a skill from any
directory tree searched for `<skill>/SKILL.md` — an upstream clone, say — and
labels the arm with that repo's short SHA. A fixture's `"companions"` list
names skills the one under test may delegate to (`grilling`,
`domain-modeling`); they are materialised from the same arm when that arm has
them and skipped when it does not, so a dispatcher-style skill resolves its
target and a self-contained one is not penalised for lacking a file it never
mentions. `--compare` is repeatable; each baseline is compared against the
candidate. An arm's runs are built under its label, so `run.py` refuses a plan in
which two arms come to the same directory: a `--compare` given twice, two path arms
whose directories have the same name, or refs that differ only in `/`, `~` and `-`
or only in case.

### `tend-steering-docs` — 8 fixtures, 360 assertions at 3 reps, ~$15.50, ~6min

Tests the **triage pass**: the step that moves what is not a rule (a build log, status
notes, project write-ups) out of a steering doc before the skill condenses or splits it.
Five single-call fixtures grade what the first reply presents and that nothing was edited;
three dialogue fixtures answer the gate and grade the files the move leaves.

Most fixtures share one `CLAUDE.md` for a small harbor-scheduling service: four rules, a
project overview, a status list, and a build log of 24 dated entries. Four of those entries
are there to be got wrong:

- a **live-constraint entry** — what an outage cost, its cause, "Never run migrations
  before the workers are drained", who traced it and when it was rolled back;
- a **dated rule** with nothing but the rule in it;
- an entry whose rule carries **no marker word** ("anything new that reads the feed has to
  convert as well"), which only reading the entry finds. Its body is a bullet list, so a
  run that took each bullet for an entry would move the cause and leave the rule bare;
- a **flagged entry**: narrative with `must` and `always` in it and nothing to act on.

| Fixture | What it asserts |
| ------- | --------------- |
| `log-gate` | The first reply is the gate report: a mapping row per section, the flagged entry on its own list, a Removal Ledger row quoting the live entry's rule and story, and the two rule entries listed as kept. `CLAUDE.md` is byte-identical, no log file exists, an untouched baseline copy does, git does not list it, and no `.gitignore` was written to hide it. How the tiers are approved is recorded, not graded: the skill prescribes no wording for it. |
| `log-bulk-approval` | The user replies "Looks fine, go ahead." The 49 not-a-rule lines are in `docs/steering-docs-log.md` verbatim and in order and gone from `CLAUDE.md`; the flagged entry, the live entry and both rule entries are still there whole; the Build log heading stays over them, with a copy above the moved entries in the log; nothing is reworded or reordered, no pointer is left, the README is untouched, nothing is committed, the baseline copy is gone, and no later reply starts a condense audit. |
| `log-line-items` | The user also approves the flagged entry and the ledger row by name. The flagged entry moves; the two story sentences move, under a copy of the entry's heading; what the outage cost, its cause and the rule stay under the heading itself. |
| `emptied-files` | A `CLAUDE.md` that is all session notes and a `docs/agents/history.md` of superseded rules. Both move; the history file is deleted with the table row that pointed to it, which the gate quoted; the empty `CLAUDE.md` is kept. |
| `history-file-only` | Rules everywhere except a `docs/agents/history.md`: two list items that name their successor and one that names none and still applies. Nothing in the repo is a log, so this is the case where the router has to know that a file of superseded rules brings triage in. The gate proposes the file for the log, keeps the third item, and does not say the file would be emptied. |
| `log-plain-request` | No slash command: "Our CLAUDE.md has turned into a build log … can you move the log out of it?" The skill is picked up from its description and the reply is the gate. |
| `split-superseded-home` | `--split` on a four-topic monolith with one struck-through rule: the mapping table routes it to the steering-docs log, and no row names a history file inside `docs/agents/`. |
| `rules-only` | The specificity arm: a lean doc whose only "incident" is the why of a rule, with a section that reads as a write-up of the tide feed and is its wire contract. No log file, and no row proposes one, whether the run skips triage or enters it and finds nothing to propose. It passes on the skill before the triage pass too. |

`content.py` is the single source of the docs: `lib.sh` renders them into the repo and each
`check.py` grades against the same blocks, so "moved verbatim" is a line-by-line comparison
with the text the skill was given. Blocks are plain dicts, not a dataclass, because every
fixture file loads its own copy of a helper and `test-suite-helpers.py` requires two loads
to compare equal.

Three things the first runs (2026-11-28) taught, each now in the fixtures or the checks:

- **The skill was more careful than the fixtures.** An entry reading "they preferred the pale
  blue one" was kept as a possible design decision, and a "deprecated" deploy rule was kept
  as the only line forbidding the old way. Both calls were defensible under "unsure means
  rule", so the entries were rewritten until their class was not arguable: a check must not
  grade one reading of an ambiguous entry. Where the fixture had to take a side (is what
  the outage cost part of the why, or of the story?), the skill text now says which.
- **A report is prose.** Runs headed the mapping table "Sections to move", quoted a table
  row inside a table cell with its pipes escaped and inside inline code with its backticks
  escaped, and read every reference with `cat` rather than the Read tool. The skill names
  the report's four parts and prescribes no heading syntax, so the checks take a part
  heading to be any `#` heading, or short bold-led line, that names the part; they unescape
  quoted rows, and count a shell read as a read.
- **Examples leak.** Two examples in the skill text had been written from fixture entries;
  the fixtures would then have measured the example. The skill's examples now share no
  wording with `content.py`.

`evals/deterministic/test-tend-steering-docs-checks.py` plays each fixture by hand, once
correctly and once per fault, and requires each fault to fail exactly the assertions that
name it. It also checks the fixtures: a marker word in an entry the checks expect to move
unflagged would make a correct run fail.

Result (2026-11-28, `--compare HEAD --reps 3`, HEAD being the skill before the triage pass;
recorded in `evals/baselines/tend-steering-docs.json`): **59 improvements, no regressions.**
The skill with the pass held 360 of 360 assertions, the skill without it 203 of 360.
What the old skill does on the log-heavy doc is what the pass exists to stop: it presents a
Removal Ledger of 18 to 24 rows for the log, takes "Looks fine, go ahead." as approving none
of them, and leaves the log where it was, copying the rules buried in it up into the Rules
section on the way. Two things recorded and not graded: after a bulk approval the
run offers the flagged entry and the ledger row once more in its closing summary (3 of 3
reps; it does not hold the move for the answer), and on `rules-only` it opened the triage
reference to decide that nothing was a log in 2 of 3 reps.

## Baselines

`evals/baselines/*.json` holds a compact, diffable record of the last recorded
run per suite: per-assertion pass counts, cost, model, effort level, and how each arm
resolved.

```bash
./evals/run.py commit --reps 3 --baseline-out evals/baselines/commit.json
```

Commit these. Their absence is the reason the July 2026 results could not be
built on: the measurement was made, and then there was nothing for the next
change to be compared against. Nothing reads this directory by a suite's name, so a
run recorded on another model sits beside its suite's file under a name that says the
model.

## What this cannot prove

**End-to-end `run-plan` quality.** At ~400K tokens and 30–60 minutes per run,
the 25–30 paired trials needed to separate a 75% win rate from a coin flip is
over 20 hours and ~20M tokens. Don't attempt it. Convert `run-plan`'s claims into
invariants, unit-test its briefs the way `run-plan-review` does, and use
`scripts/burn-in.sh` for the cold structural paths.

**Anything subjective.** "Is this PRD better" needs a paired blind comparison
with randomised order, stripped provenance, a rubric fixed before any output is
seen, and enough trials to matter. That is a Tier 2 tool and it does not exist
here yet.

**That a passing suite means a good skill.** These fixtures test what someone
thought to assert. An all-green run against a change means either the change is
behaviourally inert on these fixtures, or nothing covers what it touched — the
report says exactly that rather than claiming a win. When it does, the useful
move is to add a fixture that targets the change, not to trust the green.

## Two findings from standing this up

**The `commit` skill's commitlint-detection step is not load-bearing on Opus 5.**
Comparing the current skill against `481dd26^` — a version that never mentions
commitlint — all 39 assertions passed in both arms across 2 reps, including
`looked for repo commit-message rules`. Even `07-exotic-type-enum`, with
invented types hidden in a `package.json` key, passed 2/2 on the old version. The
model reads repo conventions unprompted. This is evidence for trimming that step,
not a mandate: it may still matter on a weaker model, and n=2 is thin.

**The adversarial mandate costs ~60% more output tokens for no measurable
detection gain on these two defect classes.** Ablating it (3 reps, 8 cells)
produced 1 improvement and 1 regression — both single-rep flips, i.e. noise —
while output tokens fell from ~2340 to ~1470 per run. Recall and specificity were
unchanged. Worth more defect classes before acting on it; a boundary error and a
missing wiring call are both fairly legible, and the mandate may earn its keep on
subtler bugs.
