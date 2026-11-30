#!/usr/bin/env bash
# Deterministic tests for run-plan's rp.sh helper. No model, no network: a throwaway
# git repo, a synthetic plan covering the shapes real plans have taken (Phase 6A, a
# `Part N` heading, wrapped criteria, checked criteria, Known-risk lines, backticked
# `Human verifies`, a GH footer), keep-dirty paths with spaces and a rename, and a
# stubbed `gh` for the sync/drift paths.
#
#   ./evals/deterministic/test-rp-sh.sh          # exit 0 = all passed
set -u

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
SKILL="$REPO/universal/run-plan"
RP="$SKILL/references/rp.sh"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/rp-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
pass=0; fail=0
ok()   { pass=$((pass + 1)); printf '  ok   %s\n' "$1"; }
bad()  { fail=$((fail + 1)); printf '  FAIL %s\n       %s\n' "$1" "${2:-}"; }
check() { # name, condition-exit-code, evidence
  if [ "$2" -eq 0 ]; then ok "$1"; else bad "$1" "$3"; fi
}
eq() { # name expected actual
  if [ "$2" = "$3" ]; then ok "$1"; else bad "$1" "expected: $(printf '%s' "$2" | head -c 300) | actual: $(printf '%s' "$3" | head -c 300)"; fi
}

# ------------------------------------------------------------------ fixture repo
cd "$WORK"
git init -q repo && cd repo
git config user.email t@example.com; git config user.name t; git config commit.gpgsign false
mkdir -p .agents/plans src docs
cat > .agents/plans/demo-plan.md <<'PLAN'
# Plan: Demo Feature

> Source PRD: #7 — https://github.com/o/r/issues/7 ("Demo")

## Architectural decisions

- **Routes**: keep `/api/v1`
- **Schema**: no migrations

---

## Phase 1: Bootstrap

**User stories**: US-1

### What to build

Set up the module.

- [ ] this checkbox is prose, not a criterion

### Acceptance criteria

- [x] (already done) `src/a.js` exists
- [ ] `bandForRate` returns green at target; a rate equal to the target is green,
      never amber
- [ ] Tests cover the boundary

---

## Phase 2: Wire it

### What to build

Wire the module into the board.

### Acceptance criteria

- [ ] `renderBoard` includes the strip
- [ ] `Human verifies` the strip is visible in the browser
- [ ] Human confirms the deploy succeeded

## Phase 6A: Alarm on failure

**Known risk**: requires a human apply. (human-form set confirmed)

### What to build

Add the alarm.

### Acceptance criteria

- [ ] `grep -c alarm infra.tf` returns 1
- [ ] **Human applied** the change

## Part 7 — Cleanup

- [ ] Remove the flag
- [ ] Update the README

## Not a phase

- [ ] stray checkbox after the phases

<!-- gh-sub-issue: 42 -->
PLAN
echo 'a' > src/a.js; echo 'b' > src/b.js; echo 'x' > "docs/design draft.md"; echo 'old' > docs/old.md
git add -A && git commit -qm init
echo '.agents/scratch/' >> "$(git rev-parse --git-path info/exclude)"
SCRATCH="$(pwd -P)/.agents/scratch/run-plan/demo"

echo "rp.sh syntax"
bash -n "$RP"; check "bash -n passes" $? ""

echo "init"
out="$(bash "$RP" init "$SKILL" "$SCRATCH" .agents/plans/demo-plan.md 42 2>"$WORK/err.txt")"; rc=$?
check "init exits 0" $rc "$(cat "$WORK/err.txt")"
check "init copied rp.sh" $([ -f "$SCRATCH/rp.sh" ] && echo 0 || echo 1) ""
check "init copied templates" $([ -f "$SCRATCH/briefs/brief-code.md" ] && [ -f "$SCRATCH/briefs/run-conventions.md" ] && [ -f "$SCRATCH/briefs/brief-diagnose.md" ] && echo 0 || echo 1) ""
check "init wrote ledger header" $(grep -q '^| Phase | Mode' "$SCRATCH/ledger.md" && echo 0 || echo 1) ""
check "init summary names phases" $(printf '%s' "$out" | grep -q '^### Phase 6A' && echo 0 || echo 1) "$out"
check "init prints the call form: the directory in a variable, not the command" $(printf '%s' "$out" | grep -qF "call helpers as: S='$(cd "$SCRATCH" && pwd -P)'; bash \"\$S/rp.sh\" <command>" && echo 0 || echo 1) "$out"
check "init warned about the prose checkbox" $(grep -q 'warning: phase 1 has a checkbox line outside' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "init did NOT warn about the post-phase stray checkbox" $(grep -q 'stray' "$WORK/err.txt" && echo 1 || echo 0) "$(cat "$WORK/err.txt")"
RPS="$SCRATCH/rp.sh"

echo "extract"
eq "phases" $'1\n2\n6A\n7' "$(bash "$RPS" phases)"
eq "phase 1 criteria labelled, wrapped line kept" $'- [x] (C1) (already done) `src/a.js` exists\n- [ ] (C2) `bandForRate` returns green at target; a rate equal to the target is green,\n      never amber\n- [ ] (C3) Tests cover the boundary' "$(bash "$RPS" criteria 1)"
eq "Part heading without AC heading uses all checkboxes" $'- [ ] (C1) Remove the flag\n- [ ] (C2) Update the README' "$(bash "$RPS" criteria 7)"
check "spec 6A exists" $([ -f "$SCRATCH/phase-6A-spec.md" ] && echo 0 || echo 1) ""
check "spec 7 excludes the footer and the non-phase section" $(grep -q 'gh-sub-issue\|Not a phase\|stray' "$SCRATCH/phase-7-spec.md" && echo 1 || echo 0) "$(cat "$SCRATCH/phase-7-spec.md")"
check "spec 1 excludes phase 2 text" $(grep -q 'Wire the module' "$SCRATCH/phase-1-spec.md" && echo 1 || echo 0) ""
check "spec 1 keeps What to build prose" $(grep -q 'Set up the module' "$SCRATCH/phase-1-spec.md" && echo 0 || echo 1) ""
check "spec 1 keeps the prose checkbox unlabelled" $(grep -q '^- \[ \] this checkbox is prose' "$SCRATCH/phase-1-spec.md" && echo 0 || echo 1) "$(cat "$SCRATCH/phase-1-spec.md")"
check "spec has no trailing separator" $([ "$(tail -1 "$SCRATCH/phase-1-spec.md")" != "---" ] && echo 0 || echo 1) ""
idx="$SCRATCH/plan-index.md"
check "index has H1" $(head -1 "$idx" | grep -q '^# Plan: Demo Feature' && echo 0 || echo 1) "$(head -3 "$idx")"
check "index has source line" $(grep -q '^> Source PRD: #7' "$idx" && echo 0 || echo 1) ""
check "index counts" $(grep -q 'Phases: 4 · Criteria: 10 (1 checked)' "$idx" && echo 0 || echo 1) "$(grep '^Plan file' "$idx")"
check "index has decisions, not What-to-build prose" $(grep -q 'keep `/api/v1`' "$idx" && ! grep -q 'Set up the module' "$idx" && echo 0 || echo 1) ""
check "index flags human-form incl. backticked and bold" $(grep -q '^Human-form criteria: C2 C3$' "$idx" && grep -q '^Human-form criteria: C2$' "$idx" && echo 0 || echo 1) "$(grep 'Human-form' "$idx")"
check "index reports confirmed literal on 6A" $(grep -q '^Human-gate literal: confirmed' "$idx" && echo 0 || echo 1) "$(grep 'literal' "$idx")"
check "index shows Known risk line" $(grep -q '^\*\*Known risk\*\*: requires a human apply' "$idx" && echo 0 || echo 1) ""
check "index has per-phase headings with counts" $(grep -q '^### Phase 2: Wire it — 3 criteria (0 checked) — spec: phase-2-spec.md' "$idx" && echo 0 || echo 1) "$(grep '^###' "$idx")"

echo "tick / untick"
bash "$RPS" tick 1 2 3 >/dev/null 2>&1; rc=$?
check "tick exits 0" $rc ""
eq "tick changed exactly the named criteria" "3" "$(grep -c '^- \[x\]' .agents/plans/demo-plan.md)"
check "tick left the prose checkbox alone" $(grep -q '^- \[ \] this checkbox is prose' .agents/plans/demo-plan.md && echo 0 || echo 1) ""
check "tick re-extracted the index" $(grep -q 'Criteria: 10 (3 checked)' "$idx" && echo 0 || echo 1) ""
bash "$RPS" untick 1 3 >/dev/null 2>&1
eq "untick reverted one" "2" "$(grep -c '^- \[x\]' .agents/plans/demo-plan.md)"
bash "$RPS" tick 1 9 >/dev/null 2>"$WORK/err.txt"; rc=$?
check "tick of a missing criterion fails" $([ $rc -ne 0 ] && echo 0 || echo 1) ""
check "…and names it" $(grep -q 'no criterion C9' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
eq "…and leaves the plan unchanged" "2" "$(grep -c '^- \[x\]' .agents/plans/demo-plan.md)"
bash "$RPS" tick 6A 1 >/dev/null 2>&1
check "tick works on an alphanumeric phase id" $(grep -q '^- \[x\] `grep -c alarm' .agents/plans/demo-plan.md && echo 0 || echo 1) ""
check "footer survives ticks" $(tail -1 .agents/plans/demo-plan.md | grep -q 'gh-sub-issue: 42' && echo 0 || echo 1) ""

# The run is GH-backed (issue 42) and amend/add-criterion chain sync, so the gh stub is needed from here on.
mkdir -p "$WORK/bin"
cat > "$WORK/bin/gh" <<'GH'
#!/usr/bin/env bash
# stub: `gh issue view N --json body --jq .body` prints $GH_BODY_FILE; `gh issue edit N --body-file F` copies F there;
# `gh pr list …` prints nothing for its first two calls, then a PR number (counter in $GH_PR_CTR).
# The PR is two files under $GH_PR_DIR. Its one write is the REST call,
# `gh api [--hostname H] -X PATCH repos/O/R/pulls/N -f title=T -F body=@F [-f base=B] [--jq .html_url]` (counted in
# `edits`, its host and endpoint kept in `endpoint`). As in gh: {owner}/{repo} is the current repository (o/r), the
# host is gh's default (github.com here) unless --hostname names another, -f sends its value as written and -F reads
# @file, and a failed call prints the error body on stdout; a PR that is not at that host and endpoint is a 404.
# `gh pr edit` fails as an older gh does, on the classic-Projects field GitHub retired (and counts itself in
# $GH_PR_EDIT_CALLS). `gh pr view N --json url --jq .url` prints $GH_PR_URL;
# `gh pr view N --json title,body --jq …` prints the title line, then the body (and counts
# itself in `views`). Before a view prints, the repo's auto-open workflow may write the body over the run's own, as
# $GH_PR_REWRITE says: `once` (title and body, before the second view, so the run's edit has already been read back
# intact once, as when a bot's second write lands after the edit succeeded), `always`, or unset
# for never. $GH_PR_VIEW_SLEEP makes each view that slow; $GH_PR_VIEW_WARN adds a stderr line to a successful one.
pr_url="${GH_PR_URL:-https://github.com/o/r/pull/57}"
if [ "$1" = api ]; then
  shift; host=github.com; method=GET; ep=; jq=; title=; body=; base=
  while [ $# -gt 0 ]; do
    case "$1" in
      --hostname) host="$2"; shift 2 ;;
      -X) method="$2"; shift 2 ;;
      --jq) jq="$2"; shift 2 ;;
      -f) case "$2" in
            title=*) title="${2#title=}" ;;
            base=*) base="${2#base=}" ;;
            body=*) body="$GH_PR_DIR/.raw-body"; printf '%s' "${2#body=}" > "$body" ;;
            *) echo "stub gh: unexpected api field -f $2" >&2; exit 2 ;;
          esac; shift 2 ;;
      -F) case "$2" in
            body=@*) body="${2#body=@}" ;;
            *) echo "stub gh: unexpected api field -F $2" >&2; exit 2 ;;
          esac; shift 2 ;;
      -*) echo "stub gh: unexpected api argument $1" >&2; exit 2 ;;
      *) ep="$(printf '%s' "$1" | sed 's|{owner}/{repo}|o/r|')"; shift ;;
    esac
  done
  if [ -n "${GH_PR_EDIT_FAIL:-}" ]; then echo '{"message":"Resource not accessible by integration","status":"403"}'; echo "gh: Resource not accessible by integration (HTTP 403)" >&2; exit 1; fi
  if [ "$method https://$host/$(printf '%s' "${ep#repos/}" | sed 's|/pulls/|/pull/|')" != "PATCH $pr_url" ] || [ -z "$title" ] || [ ! -f "$body" ]; then
    echo '{"message":"Not Found","status":"404"}'; echo "gh: Not Found (HTTP 404)" >&2; exit 1
  fi
  printf '%s\n' "$title" > "$GH_PR_DIR/title"; cp "$body" "$GH_PR_DIR/body"
  [ -z "$base" ] || printf '%s\n' "$base" > "$GH_PR_DIR/base"
  printf '%s %s\n' "$host" "$ep" > "$GH_PR_DIR/endpoint"; echo x >> "$GH_PR_DIR/edits"
  if [ "$jq" = .html_url ]; then echo "$pr_url"; else printf '{"number":57,"html_url":"%s"}\n' "$pr_url"; fi
  exit 0
fi
case "$1 $2" in
  "issue view") cat "$GH_BODY_FILE" ;;
  "issue edit") if [ -n "${GH_FAIL:-}" ]; then echo "boom" >&2; exit 1; fi; shift 3; cp "$2" "$GH_BODY_FILE" ;;
  "pr list") n=$(cat "$GH_PR_CTR"); echo $((n + 1)) > "$GH_PR_CTR"; if [ "$n" -ge 2 ]; then echo 57; fi ;;
  "pr edit")
    echo x >> "$GH_PR_EDIT_CALLS"
    echo "GraphQL: Projects (classic) is being deprecated in favor of the new Projects experience, see: https://github.blog/changelog/2024-05-23-sunset-notice-projects-classic/. (repository.pullRequest.projectCards)" >&2; exit 1 ;;
  "pr view")
    if [ "$5" = url ]; then
      if [ -n "${GH_PR_URL_FAIL:-}" ]; then echo "GraphQL: Could not resolve to a PullRequest with the number of $3. (repository.pullRequest)" >&2; exit 1; fi
      [ -z "${GH_PR_VIEW_WARN:-}" ] || echo "A new release of gh is available" >&2
      echo "$pr_url"; exit 0
    fi
    if [ -n "${GH_PR_VIEW_FAIL:-}" ]; then echo "HTTP 502: Bad Gateway" >&2; exit 1; fi
    v=$(( $(cat "$GH_PR_DIR/views" 2>/dev/null || echo 0) + 1 )); echo "$v" > "$GH_PR_DIR/views"
    case "${GH_PR_REWRITE:-}" in
      once) [ "$v" -ne 2 ] || { printf 'feat: Wire it\n' > "$GH_PR_DIR/title"; printf -- '- **feat: Wire it**\n\n---\nOpened automatically by the bot.\n' > "$GH_PR_DIR/body"; } ;;
      always) printf 'auto-generated\n' > "$GH_PR_DIR/body" ;;
    esac
    [ -z "${GH_PR_VIEW_SLEEP:-}" ] || sleep "$GH_PR_VIEW_SLEEP"
    [ -z "${GH_PR_VIEW_WARN:-}" ] || echo "A new release of gh is available" >&2
    cat "$GH_PR_DIR/title"; printf '%s\r\n\n' "$(cat "$GH_PR_DIR/body")" ;;
  *) exit 2 ;;
esac
GH
chmod +x "$WORK/bin/gh"
export PATH="$WORK/bin:$PATH" GH_BODY_FILE="$WORK/gh-body.txt" GH_PR_CTR="$WORK/pr-ctr" GH_PR_DIR="$WORK/pr" GH_PR_EDIT_CALLS="$WORK/pr-edit-calls"
mkdir -p "$GH_PR_DIR"
echo "amend / add-criterion"
# Plan state here: Phase 1 C1 [x], C2 [x] (wrapped), C3 [ ]; Phase 6A C1 [x]; three [x] in all.
check "the plan carries no (C<k>) labels — a label regex over the plan is the 2026-09-14 failure" $(grep -q '(C2)' .agents/plans/demo-plan.md && echo 1 || echo 0) ""
cp .agents/plans/demo-plan.md "$WORK/before.md"
bash "$RPS" amend 1 2 '`bandForRate` returns green at or above target (amended after commit — target equality was ambiguous)' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend by label exits 0 on a ticked criterion (a '- [ ]' anchor would have missed it)" $rc "$(cat "$WORK/err.txt")"
check "amend kept the tick and replaced the wrapped line too" $(grep -q '^- \[x\] `bandForRate` returns green at or above target (amended after commit' .agents/plans/demo-plan.md && ! grep -q 'never amber' .agents/plans/demo-plan.md && echo 0 || echo 1) "$(grep -n 'bandForRate\|never amber' .agents/plans/demo-plan.md)"
eq "amend changed nothing else (one line replaced, one wrapped line dropped)" "3" "$(diff "$WORK/before.md" .agents/plans/demo-plan.md | grep -c '^[<>]')"
eq "amend re-extracted: criteria 1 shows the new C2 text under its label" $'- [x] (C1) (already done) `src/a.js` exists\n- [x] (C2) `bandForRate` returns green at or above target (amended after commit — target equality was ambiguous)\n- [ ] (C3) Tests cover the boundary' "$(bash "$RPS" criteria 1)"
eq "ticks unchanged by amend" "3" "$(grep -c '^- \[x\]' .agents/plans/demo-plan.md)"
bash "$RPS" amend 1 3 'Tests cover both boundaries' >/dev/null 2>&1
check "amend on an unticked criterion keeps it unticked" $(grep -q '^- \[ \] Tests cover both boundaries$' .agents/plans/demo-plan.md && echo 0 || echo 1) ""
cp .agents/plans/demo-plan.md "$WORK/before.md"
bash "$RPS" amend 1 9 'nope' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend of a missing criterion fails and names it" $([ $rc -ne 0 ] && grep -q 'no criterion C9' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" amend 1 2 '- [ ] with a checkbox' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend refuses text that carries its own checkbox" $([ $rc -ne 0 ] && grep -q 'text only' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" amend 1 x 'nope' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend rejects a non-numeric k" $([ $rc -ne 0 ] && echo 0 || echo 1) ""
check "…and every refusal left the plan unchanged" $(cmp -s "$WORK/before.md" .agents/plans/demo-plan.md && echo 0 || echo 1) "$(diff "$WORK/before.md" .agents/plans/demo-plan.md)"
bash "$RPS" amend --text 'keep `/api/v1`' 'keep `/api/v2` (accepted as written — HEAD already serves v2)' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend --text replaces prose outside a criterion" $([ $rc -eq 0 ] && grep -q 'keep `/api/v2` (accepted as written' .agents/plans/demo-plan.md && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "…and re-extracted the index" $(grep -q 'keep `/api/v2`' "$idx" && echo 0 || echo 1) ""
cp .agents/plans/demo-plan.md "$WORK/before.md"
bash "$RPS" amend --text 'no such anchor anywhere' 'x' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend --text refuses an anchor with 0 matches" $([ $rc -ne 0 ] && grep -q 'anchor not found' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" amend --text 'Acceptance criteria' 'x' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend --text refuses an anchor with >1 matches" $([ $rc -ne 0 ] && grep -q 'more than once' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "…and both refusals left the plan unchanged" $(cmp -s "$WORK/before.md" .agents/plans/demo-plan.md && echo 0 || echo 1) ""
printf 'Set up the module.\n' > "$WORK/old.txt"; printf 'Set up the module (amended mid-run — it is a package now).\n' > "$WORK/new.txt"
bash "$RPS" amend --text @"$WORK/old.txt" @"$WORK/new.txt" >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend --text accepts @file values (multi-line anchors need no shell quoting)" $([ $rc -eq 0 ] && grep -q '^Set up the module (amended mid-run' .agents/plans/demo-plan.md && grep -q 'it is a package now' "$SCRATCH/phase-1-spec.md" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
eq "amend --text changed exactly one line (whole-file diff)" "2" "$(diff "$WORK/before.md" .agents/plans/demo-plan.md | grep -c '^[<>]')"
cp .agents/plans/demo-plan.md "$WORK/before.md"
bash "$RPS" amend --text '- [ ] Tests cover both boundaries' '- [x] Tests cover both boundaries' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend --text refuses to touch a checkbox line (ticking goes through tick/untick)" $([ $rc -ne 0 ] && grep -q 'checkbox line is a criterion' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" amend 1 3 $'two\nlines' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend refuses a multi-line criterion text" $([ $rc -ne 0 ] && grep -q 'one line' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" add-criterion 1 $'two\nlines' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "add-criterion refuses a multi-line criterion text" $([ $rc -ne 0 ] && grep -q 'one line' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "…and those refusals left the plan unchanged" $(cmp -s "$WORK/before.md" .agents/plans/demo-plan.md && echo 0 || echo 1) ""
out="$(bash "$RPS" add-criterion 1 '`bandForRate` throws a `RangeError` on a non-positive target (added mid-run — found by execution)' 2>"$WORK/err.txt")"; rc=$?
check "add-criterion exits 0, prints the new label, and synced" $([ $rc -eq 0 ] && [ "$out" = $'phase 1: added C4\nsynced #42' ] && echo 0 || echo 1) "out=$out $(cat "$WORK/err.txt")"
eq "add-criterion appended after the last criterion, unticked, labels C1–C3 unchanged" $'- [x] (C1) (already done) `src/a.js` exists\n- [x] (C2) `bandForRate` returns green at or above target (amended after commit — target equality was ambiguous)\n- [ ] (C3) Tests cover both boundaries\n- [ ] (C4) `bandForRate` throws a `RangeError` on a non-positive target (added mid-run — found by execution)' "$(bash "$RPS" criteria 1)"
check "add-criterion landed inside Phase 1, before the separator" $(awk '/^- \[ \] `bandForRate` throws/ { f = NR } f && NR == f + 1 { print ($0 == "" ? 0 : 1); exit }' .agents/plans/demo-plan.md | grep -q 0 && grep -q 'Criteria: 11 (3 checked)' "$idx" && echo 0 || echo 1) "$(grep -n -A2 'RangeError' .agents/plans/demo-plan.md; grep '^Plan file' "$idx")"
bash "$RPS" add-criterion 7 'Archive the flag docs' >/dev/null 2>&1
eq "add-criterion works on a Part heading with no AC heading" $'- [ ] (C1) Remove the flag\n- [ ] (C2) Update the README\n- [ ] (C3) Archive the flag docs' "$(bash "$RPS" criteria 7)"
bash "$RPS" add-criterion 1 '- [ ] boxed' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "add-criterion refuses text that carries its own checkbox" $([ $rc -ne 0 ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
printf '# Plan: E\n\n## Architectural decisions\n\n- none\n\n## Phase 1: Empty\n\n### Acceptance criteria\n\n## Phase 2: Bare\n\nprose only\n' > "$WORK/empty-ac.md"
bash "$RP" init "$SKILL" "$WORK/sce" "$WORK/empty-ac.md" >/dev/null 2>&1
bash "$WORK/sce/rp.sh" add-criterion 1 'first ever' >/dev/null 2>&1; rc=$?
check "add-criterion on a phase with an empty AC section places the criterion under the heading" $([ $rc -eq 0 ] && [ "$(bash "$WORK/sce/rp.sh" criteria 1)" = '- [ ] (C1) first ever' ] && echo 0 || echo 1) "$(cat "$WORK/empty-ac.md")"
bash "$WORK/sce/rp.sh" add-criterion 2 'nowhere to go' 2>"$WORK/err.txt"; rc=$?
check "add-criterion on a phase with neither criteria nor an AC heading fails with guidance" $([ $rc -ne 0 ] && grep -q 'no Acceptance criteria heading' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
# Reopen sequence: untick, amend with the suffix, and review-path gives the next suffix.
touch "$SCRATCH/phase-1-review.md"
bash "$RPS" untick 1 2 >/dev/null 2>&1 && bash "$RPS" amend 1 2 '`bandForRate` returns green strictly above target (reopened — equality is amber after all)' >/dev/null 2>&1
check "reopen: untick then amend leaves the criterion unticked with its suffix" $(grep -q '^- \[ \] `bandForRate` returns green strictly above target (reopened' .agents/plans/demo-plan.md && echo 0 || echo 1) "$(grep -n bandForRate .agents/plans/demo-plan.md)"
eq "reopen: review-path hands out the next evidence suffix" "$SCRATCH/phase-1-review-2.md" "$(bash "$RPS" review-path 1)"
rm -f "$SCRATCH/phase-1-review.md"
bash "$RPS" tick 1 2 >/dev/null 2>&1   # restore the earlier tick count for the tests below
printf 'Archive the flag docs (amended mid-run — docs moved to the wiki)\n' > "$WORK/crit.txt"
bash "$RPS" amend 7 3 @"$WORK/crit.txt" >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend <n> <k> accepts an @file value" $([ $rc -eq 0 ] && [ "$(bash "$RPS" criteria 7 | tail -1)" = '- [ ] (C3) Archive the flag docs (amended mid-run — docs moved to the wiki)' ] && echo 0 || echo 1) "$(cat "$WORK/err.txt"; bash "$RPS" criteria 7)"

echo "markers"
eq "markers lists every amendment marker: prose by phase or plan, criteria by label" "plan prose: - **Routes**: keep \`/api/v2\` (accepted as written — HEAD already serves v2)
phase 1 prose: Set up the module (amended mid-run — it is a package now).
phase 1 C2: \`bandForRate\` returns green strictly above target (reopened — equality is amber after all)
phase 1 C4: \`bandForRate\` throws a \`RangeError\` on a non-positive target (added mid-run — found by execution)
phase 7 C3: Archive the flag docs (amended mid-run — docs moved to the wiki)" "$(bash "$RPS" markers)"
eq "markers on a plan with none says so" "no amendment markers" "$(bash "$WORK/sce/rp.sh" markers)"
printf '# Plan: M\n\n## Architectural decisions\n\n- none\n\n## Phase 1: Wrap\n\n### Acceptance criteria\n\n- [ ] first line\n      second line (gate: VPN down; recovery: reconnect; digest d.md)\n- [x] plain (amended after commit — renamed)\n' > "$WORK/markers.md"
bash "$RP" init "$SKILL" "$WORK/scm" "$WORK/markers.md" >/dev/null 2>&1
eq "markers joins a wrapped criterion, so a marker on its continuation line keeps the label" $'phase 1 C1: first line second line (gate: VPN down; recovery: reconnect; digest d.md)\nphase 1 C2: plain (amended after commit — renamed)' "$(bash "$WORK/scm/rp.sh" markers)"

echo "ledger / phase-cost"
bash "$RPS" ledger 1 Research 68217 41 113266 R1 "shared layer"
bash "$RPS" ledger 3 Research 59404 36 98112 R1 "api client"
bash "$RPS" ledger 1 Code 151579 84 3057245
bash "$RPS" ledger 1 Review 78097 32 350528 "" "all MET"
bash "$RPS" ledger 2 Code 353900 202 4323000
bash "$RPS" ledger 2 Code 113200 96 1361000 "" "retry 1/2"
bash "$RPS" ledger 2 Review 124600 44 1012000
bash "$RPS" ledger 2 Review 119300 38 860000 "" "re-review"
bash "$RPS" ledger 2 Debug n/a n/a n/a "" "death"
eq "ledger rows appended" "11" "$(wc -l < "$SCRATCH/ledger.md" | tr -d ' ')"
eq "phase-cost phase 1 (a one-member group gets no aside)" "| 68.2K | 151.6K | 78.1K | 297.9K | 0:58:41 |" "$(bash "$RPS" phase-cost 1)"
eq "phase-cost phase 2 (multi-value cells, n/a kept)" "| — | 354K·113K·n/a | 125K·119K | 711.0K | 2:05:56 |" "$(bash "$RPS" phase-cost 2)"
eq "phase-cost unknown phase" "| — | — | — | — | — |" "$(bash "$RPS" phase-cost 9)"
bash "$RPS" ledger 4 Research 1000 1 60000 R2 a; bash "$RPS" ledger 4 Research 1000 1 120000 R2 b; bash "$RPS" ledger 4 Code 2000 2 30000
eq "phase-cost parallel group counted at max" "| 1K·1K | 2.0K | — | 4.0K | 0:02:30 (Σ 0:03:30, 1 parallel group) |" "$(bash "$RPS" phase-cost 4)"
# Every Review return owes a ledger row: evidence files are the count of returns.
touch "$SCRATCH/phase-1-review.md" "$SCRATCH/phase-1-review-2.md"
out="$(bash "$RPS" phase-cost 1 2>"$WORK/err.txt")"
check "phase-cost warns when evidence files outnumber Review rows" $(grep -q 'phase 1 has 2 review evidence file(s) but 1 Review ledger row(s)' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
eq "…and still prints the cells" "| 68.2K | 151.6K | 78.1K | 297.9K | 0:58:41 |" "$out"
touch "$SCRATCH/phase-2-review.md" "$SCRATCH/phase-2-review-2.md"
bash "$RPS" phase-cost 2 2>"$WORK/err.txt" >/dev/null
check "phase-cost is silent when every evidence file has its Review row" $([ -s "$WORK/err.txt" ] && echo 1 || echo 0) "$(cat "$WORK/err.txt")"

echo "ledger-fill"
L="$WORK/sce/rp.sh"; LG="$WORK/sce/ledger.md"
bash "$L" ledger 1 Code n/a n/a n/a "" "first"
bash "$L" ledger 1 Code n/a n/a n/a "" "retry 1/2"
bash "$L" ledger 1 Review 5000 5 5000
cp "$LG" "$WORK/before.md"
bash "$L" ledger-fill 1 Code 100000 20 300000 2>"$WORK/err.txt"; rc=$?
check "ledger-fill without a note refuses when the n/a rows carry different notes, naming them (review 3 F4)" $([ $rc -ne 0 ] && grep -q 'different notes' "$WORK/err.txt" && grep -q '"retry 1/2"' "$WORK/err.txt" && cmp -s "$WORK/before.md" "$LG" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
out="$(bash "$L" ledger-fill 1 Code 100000 20 300000 'retry 1/2' 2>"$WORK/err.txt")"; rc=$?
check "ledger-fill with a note exits 0 and names the row" $([ $rc -eq 0 ] && [ "$out" = "filled ledger row 2: phase 1 Code" ] && echo 0 || echo 1) "out=$out $(cat "$WORK/err.txt")"
eq "ledger-fill filled the row with that note, keeping group and note" '| 1 | Code | n/a | n/a | n/a |  | first |
| 1 | Code | 100000 | 20 | 300000 |  | retry 1/2 |
| 1 | Review | 5000 | 5 | 5000 |  |  |' "$(tail -3 "$LG")"
bash "$L" ledger-fill 1 Code 90000 18 200000 >/dev/null
bash "$L" ledger setup Research n/a n/a n/a R1 "inline lookup"; bash "$L" ledger setup Research n/a n/a n/a R1 "shared layer"
bash "$L" ledger-fill setup Research 7000 7 70000 'shared layer' >/dev/null
check "ledger-fill by note leaves a permanently n/a row of the same batch alone" $(grep -q '^| setup | Research | n/a | n/a | n/a | R1 | inline lookup |$' "$LG" && grep -q '^| setup | Research | 7000 | 7 | 70000 | R1 | shared layer |$' "$LG" && echo 0 || echo 1) "$(tail -2 "$LG")"
bash "$L" ledger-fill setup Research 1 1 1 'no such topic' 2>"$WORK/err.txt"; rc=$?
check "ledger-fill with an unmatched note fails" $([ $rc -ne 0 ] && grep -q 'with note "no such topic"' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
eq "a second fill takes the remaining n/a row" "| 1 | Code | 90000 | 18 | 200000 |  | first |" "$(sed -n 3p "$LG")"
eq "phase-cost reads the filled figures" "| — | 90K·100K | 5.0K | 195.0K | 0:08:25 |" "$(bash "$L" phase-cost 1)"
cp "$LG" "$WORK/before.md"
bash "$L" ledger-fill 1 Review 1 1 1 2>"$WORK/err.txt"; rc=$?
check "ledger-fill on an already-filled row lists it and does not offer a new row (2026-10-17 run)" $([ $rc -ne 0 ] && grep -q 'no Review row of phase 1 holds an n/a figure' "$WORK/err.txt" && grep -q 'row 3: 5000 | 5 | 5000 | group "" | note ""' "$WORK/err.txt" && ! grep -q 'rp.sh ledger 1 Review' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$L" ledger-fill setup Research 1 1 1 'no such topic' 2>"$WORK/err.txt"
check "…and a note miss lists the n/a row under the other note" $(grep -q 'row 4: n/a | n/a | n/a | group "R1" | note "inline lookup"' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$L" ledger-fill 9 Code 1 1 1 2>"$WORK/err.txt"; rc=$?
check "ledger-fill with no row of that phase and mode gives the ledger command to use" $([ $rc -ne 0 ] && grep -q 'record the return with: rp.sh ledger 9 Code' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$L" ledger-fill 1 Code 1 1 2>"$WORK/err.txt"; rc=$?
check "ledger-fill refuses a short argument list" $([ $rc -ne 0 ] && grep -q 'usage: rp.sh ledger-fill' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$L" ledger 8 Code n/a n/a n/a 'corrective 1/2' 2>"$WORK/err.txt"; rc=$?
check "ledger refuses a note in the group slot and names the seventh argument (2026-10-17 run)" $([ $rc -ne 0 ] && grep -q "rp.sh ledger 8 Code n/a n/a n/a '' 'corrective 1/2'" "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$L" ledger 8 Code n/a n/a n/a death 2>"$WORK/err.txt"; rc=$?
check "…a one-word note in the group slot too (review round 1)" $([ $rc -ne 0 ] && grep -q "'' 'death'" "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$L" ledger 8 Code n/a n/a n/a retry-1 2>/dev/null; rc1=$?; bash "$L" ledger 8 Code n/a n/a n/a 2 2>/dev/null; rc2=$?
check "…and a hyphenated or digits-only value: a group is letters then a number (review round 2)" $([ $rc1 -ne 0 ] && [ $rc2 -ne 0 ] && echo 0 || echo 1) "rc1=$rc1 rc2=$rc2"
bash "$L" ledger 8 Code n/a n/a n/a "don't retry" 2>"$WORK/err.txt"
check "…its suggested command quotes an apostrophe (review round 1)" $(grep -qF "'' 'don'\\''t retry'" "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$L" ledger 8 Code n/a n/a n/a 'corrective 1/2' 'x' 2>"$WORK/err.txt"; rc=$?
check "…and with a seventh argument it suggests no command that would drop it (review round 1)" $([ $rc -ne 0 ] && grep -q 'one note, as the seventh argument' "$WORK/err.txt" && ! grep -q "rp.sh ledger 8" "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "…and every refusal left the ledger unchanged" $(cmp -s "$WORK/before.md" "$LG" && echo 0 || echo 1) "$(diff "$WORK/before.md" "$LG")"
bash "$L" ledger 7 Code n/a n/a n/a '' 'fix a\b path' && bash "$L" ledger-fill 7 Code 1 2 3 'fix a\b path' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "ledger-fill matches a note holding a backslash (awk -v would expand it)" $([ $rc -eq 0 ] && grep -qF '| 7 | Code | 1 | 2 | 3 |  | fix a\b path |' "$LG" && echo 0 || echo 1) "$(cat "$WORK/err.txt"; tail -1 "$LG")"

echo "totals / carry"
# Phases in ledger order (first appearance), Agent = Mode + Note, subtotal per phase with the
# Status passed for it, parallel group at its max with the Σ aside, n/a kept, Totals row.
expected='| Phase | Agent | Tokens | Tool uses | Active time |
| ----- | ----- | -----: | --------: | ----------: |
| 1 | Research (shared layer) | 68.2K | 41 | 0:01:53 |
| 1 | Code | 151.6K | 84 | 0:50:57 |
| 1 | Review (all MET) | 78.1K | 32 | 0:05:50 |
| 1 | *subtotal* — ✓ Complete | 297.9K | — | 0:58:41 |
| 3 | Research (api client) | 59.4K | 36 | 0:01:38 |
| 3 | *subtotal* | 59.4K | — | 0:01:38 |
| 2 | Code | 353.9K | 202 | 1:12:03 |
| 2 | Code (retry 1/2) | 113.2K | 96 | 0:22:41 |
| 2 | Review | 124.6K | 44 | 0:16:52 |
| 2 | Review (re-review) | 119.3K | 38 | 0:14:20 |
| 2 | Debug (death) | n/a | n/a | n/a |
| 2 | *subtotal* — ✓ Complete (↻ retry 1/2) | 711.0K | — | 2:05:56 |
| 4 | Research (a) | 1.0K | 1 | 0:01:00 |
| 4 | Research (b) | 1.0K | 1 | 0:02:00 |
| 4 | Code | 2.0K | 2 | 0:00:30 |
| 4 | *subtotal* — ▶ Current | 4.0K | — | 0:02:30 (Σ 0:03:30, 1 parallel group) |
| — | **Totals** — 12 sub-agents | **1072.3K** | — | **3:08:45 (Σ 3:09:45, 1 parallel group)** |'
out="$(bash "$RPS" totals 1='✓ Complete' 2='✓ Complete (↻ retry 1/2)' 4='▶ Current' 2>"$WORK/err.txt")"; rc=$?
eq "totals renders the completion table from the ledger" "$expected" "$out"
check "totals is silent when no setup rows lack a group" $([ $rc -eq 0 ] && [ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "totals subtotal Active time equals phase-cost's" $([ "$(printf '%s\n' "$out" | grep '^| 2 | \*subtotal\*' | awk -F'|' '{gsub(/^ +| +$/, "", $6); print $6}')" = "$(bash "$RPS" phase-cost 2 | awk -F'|' '{gsub(/^ +| +$/, "", $6); print $6}')" ] && echo 0 || echo 1) "$out"
out="$(bash "$RPS" totals 6A='⚠ human gate — deferred' 1= 2>"$WORK/err.txt")"
check "totals prints a dashes line for a status whose phase has no rows, and treats an empty status as none" $(printf '%s\n' "$out" | grep -Fq '| 6A | *subtotal* — ⚠ human gate — deferred | — | — | — |' && printf '%s\n' "$out" | grep -Fq '| 1 | *subtotal* | 297.9K |' && echo 0 || echo 1) "$out"
bash "$RPS" totals 'not-a-pair' 2>"$WORK/err.txt"; rc=$?
check "totals refuses an argument that is not <phase>=<status>" $([ $rc -ne 0 ] && grep -q 'expected <phase>=<status>' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
# The concurrency column is the only record of concurrency: two setup rows without one warn.
bash "$RPS" ledger setup Research 44376 14 226640 "" "modules"
bash "$RPS" totals >/dev/null 2>"$WORK/err.txt"
check "one ungrouped setup row does not warn (a solo spawn is legitimate)" $([ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" ledger setup Research 39810 12 201004 "" "consumers"
bash "$RPS" totals >/dev/null 2>"$WORK/err.txt"
check "totals warns when two setup rows carry no Parallel group" $(grep -q '2 of 2 setup rows carry no Parallel group' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" phase-cost setup >/dev/null 2>"$WORK/err.txt"
check "phase-cost setup warns the same way" $(grep -q 'setup rows carry no Parallel group' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" phase-cost 2 >/dev/null 2>"$WORK/err.txt"
check "phase-cost for another phase does not carry the setup warning" $([ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
sed 's/^| setup | Research | \([0-9]*\) | \([0-9]*\) | \([0-9]*\) |  |/| setup | Research | \1 | \2 | \3 | R0 |/' "$SCRATCH/ledger.md" > "$WORK/t" && mv "$WORK/t" "$SCRATCH/ledger.md"
out="$(bash "$RPS" totals setup='✓' 2>"$WORK/err.txt")"
check "…and is silent once both carry a group, counting the batch at its max" $([ ! -s "$WORK/err.txt" ] && printf '%s\n' "$out" | grep -Fq '| setup | *subtotal* — ✓ | 84.2K | — | 0:03:46 (Σ 0:07:07, 1 parallel group) |' && echo 0 || echo 1) "$(cat "$WORK/err.txt"; printf '%s\n' "$out" | grep setup)"
bash "$RPS" carry 1 'F3 — `src/a.js:12` comment restates the code (documentation)'
printf 'F1 — `src/b.js:4` unclamped index (behaviour, budget exhausted)' > "$WORK/cf.txt"
bash "$RPS" carry 2 @"$WORK/cf.txt"
eq "carry appends one line per finding to carried-findings.md" $'- Phase 1: F3 — `src/a.js:12` comment restates the code (documentation)\n- Phase 2: F1 — `src/b.js:4` unclamped index (behaviour, budget exhausted)' "$(cat "$SCRATCH/carried-findings.md")"
bash "$RPS" carry 1 'F3 — `src/a.js:12` comment restates the code (documentation)'
eq "carry skips a line already in carried-findings.md" 2 "$(wc -l < "$SCRATCH/carried-findings.md" | tr -d ' ')"
bash "$RPS" carry 1 'NEEDS-RUNTIME C5 — kiosk timing under 50 ms'
bash "$RPS" carry 1 'NEEDS-RUNTIME C5 — 100k stations in 50 ms on the kiosk'
bash "$RPS" carry 1 'NEEDS-RUNTIME C50 — another criterion'
eq "carry dedups a NEEDS-RUNTIME criterion on its label, not its gist (C5 once, C50 kept)" 4 "$(wc -l < "$SCRATCH/carried-findings.md" | tr -d ' ')"
bash "$RPS" carry 1 'F3 — `src/a.js:12`'
eq "carry keeps an ordinary finding that is only a prefix of a carried one" 5 "$(wc -l < "$SCRATCH/carried-findings.md" | tr -d ' ')"
bash "$RPS" carry 1 'F4 — `src/c.js:2` regex /\d+/ misses signs' 2>"$WORK/err.txt"
bash "$RPS" carry 1 'F4 — `src/c.js:2` regex /\d+/ misses signs' 2>>"$WORK/err.txt"
check "carry dedups a line holding a backslash, silently" $([ "$(wc -l < "$SCRATCH/carried-findings.md" | tr -d ' ')" = 6 ] && [ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" carry 2 '' 2>"$WORK/err.txt"; rc=$?
check "carry refuses an empty finding" $([ $rc -ne 0 ] && grep -q 'carry' "$WORK/err.txt" && [ "$(wc -l < "$SCRATCH/carried-findings.md" | tr -d ' ')" = 6 ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"

echo "summary-inputs"
out="$(bash "$RPS" summary-inputs 1='✓ Complete' 2>"$WORK/err.txt")"; rc=$?
expected="### Completion table

$(bash "$RPS" totals 1='✓ Complete' 2>/dev/null)

### Amendment markers

$(bash "$RPS" markers | sed 's/^/- /')

### NEEDS-RUNTIME criteria (caveats and Test-plan entries)

- Phase 1: NEEDS-RUNTIME C5 — kiosk timing under 50 ms
- Phase 1: NEEDS-RUNTIME C50 — another criterion

### Other carried findings (Review notes)

- Phase 1: F3 — \`src/a.js:12\` comment restates the code (documentation)
- Phase 2: F1 — \`src/b.js:4\` unclamped index (behaviour, budget exhausted)
- Phase 1: F3 — \`src/a.js:12\`
- Phase 1: F4 — \`src/c.js:2\` regex /\\d+/ misses signs"
eq "summary-inputs prints the totals table, the markers as a list, then the carried findings, NEEDS-RUNTIME lines first" "$expected" "$out"
check "summary-inputs exits 0" $([ $rc -eq 0 ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
out="$(bash "$WORK/sce/rp.sh" summary-inputs 2>/dev/null)"
check "summary-inputs prints none for each empty section (no markers, no carried-findings.md)" $([ "$(printf '%s\n' "$out" | grep -c '^none$')" = 3 ] && echo 0 || echo 1) "$out"
bash "$WORK/sce/rp.sh" carry 1 'NEEDS-RUNTIME C2 — kiosk timing'
out="$(bash "$WORK/sce/rp.sh" summary-inputs 2>/dev/null)"
check "summary-inputs splits a file holding only NEEDS-RUNTIME lines: that section lists it, the other prints none" $(printf '%s\n' "$out" | sed -n '/^### NEEDS-RUNTIME/,/^### Other/p' | grep -qxF -- '- Phase 1: NEEDS-RUNTIME C2 — kiosk timing' && [ "$(printf '%s\n' "$out" | sed -n '/^### Other/,$p' | grep -cv '^###\|^$')" = 1 ] && [ "$(printf '%s\n' "$out" | tail -1)" = none ] && echo 0 || echo 1) "$out"
out="$(bash "$RPS" summary-inputs 'not-a-pair' 2>"$WORK/err.txt")"; rc=$?
check "summary-inputs refuses a bad totals argument and prints nothing" $([ $rc -ne 0 ] && [ -z "$out" ] && grep -q 'expected <phase>=<status>' "$WORK/err.txt" && echo 0 || echo 1) "$out $(cat "$WORK/err.txt")"
rm -f "$SCRATCH/phase-1-review.md" "$SCRATCH/phase-1-review-2.md" "$SCRATCH/phase-2-review.md" "$SCRATCH/phase-2-review-2.md"

echo "stage / delta / baselines with keep-dirty paths"
out="$(bash "$RPS" baselines 2>"$WORK/err.txt")"
check "baselines with no delta warns and saves nothing" $([ -z "$out" ] && grep -q 'no delta since the last staging' "$WORK/err.txt" && ! ls "$SCRATCH"/baseline-* >/dev/null 2>&1 && echo 0 || echo 1) "$out $(cat "$WORK/err.txt")"
printf 'keep-dirty: docs/design draft.md\nkeep-dirty: docs/old.md\nkeep-dirty: docs/new.md\n' > "$SCRATCH/tree-state.md"
echo 'edited' >> "docs/design draft.md"; git mv docs/old.md docs/new.md; echo 'phase work' >> src/a.js; echo 'new' > src/c.js
git add .agents/plans/demo-plan.md   # the plan's tick edits are already staged, as after item 5
eq "delta lists phase files only (no plan file, no keep-dirty paths)" $'src/a.js\nsrc/c.js' "$(bash "$RPS" delta | sort)"
out="$(bash "$RPS" baselines | sort)"
eq "baselines resolves index content and marks new files" $'src/a.js\tbaseline-src__a.js\nsrc/c.js\tnew' "$out"
eq "baseline holds verdict-time content" "a" "$(cat "$SCRATCH/baseline-src__a.js")"
git restore --staged docs/new.md docs/old.md 2>/dev/null || true
bash "$RPS" stage; rc=$?
check "stage exits 0" $rc ""
staged="$(git diff --cached --name-only | sort | tr '\n' ' ')"
eq "stage excluded keep-dirty paths (space in name, both rename halves) and the scratch dir" ".agents/plans/demo-plan.md src/a.js src/c.js " "$staged"
check "plan file with edits is staged too" $(bash "$RPS" tick 1 3 >/dev/null 2>&1 && bash "$RPS" stage && git diff --cached --name-only | grep -q demo-plan.md && echo 0 || echo 1) ""
( cd "$WORK" && git init -q other && cd other && mkdir -p sc && cp "$RPS" sc/rp.sh && printf "PLAN_FILE='%s'\nISSUE=''\nREPO_TOP='%s'\n" "$WORK/repo/.agents/plans/demo-plan.md" "$(pwd -P)" > sc/run.env && bash sc/rp.sh stage 2>"$WORK/other/err.txt" ); rc=$?
check "stage refuses an un-ignored in-repo scratch dir" $([ $rc -ne 0 ] && grep -q 'not git-ignored' "$WORK/other/err.txt" && echo 0 || echo 1) "$(cat "$WORK/other/err.txt" 2>/dev/null)"

echo "review findings (code review of 2026-09-03)"
# B1: a clean-tree run has no tree-state.md at all — stage/delta must still work.
mv "$SCRATCH/tree-state.md" "$WORK/ts.bak"
echo 'more' >> src/a.js
out="$(bash "$RPS" delta 2>"$WORK/err.txt")"; rc=$?
check "delta works with no tree-state.md (keep-dirty paths then count as delta)" $([ $rc -eq 0 ] && printf '%s\n' "$out" | grep -q '^src/a.js$' && printf '%s\n' "$out" | grep -q '^docs/design draft.md$' && echo 0 || echo 1) "rc=$rc out=$out err=$(cat "$WORK/err.txt")"
printf 'input: docs/x.md\n' > "$SCRATCH/tree-state.md"
bash "$RPS" stage 2>"$WORK/err.txt"; rc=$?
check "stage works with a tree-state.md that has no keep-dirty lines" $([ $rc -eq 0 ] && git diff --cached --name-only | grep -q '^src/a.js$' && echo 0 || echo 1) "rc=$rc $(cat "$WORK/err.txt")"
mv "$WORK/ts.bak" "$SCRATCH/tree-state.md"
# B7: glob characters in a keep-dirty path must not exclude siblings.
mkdir -p 'app/users/[id]' app/users/i && echo p > 'app/users/[id]/page.tsx' && echo q > app/users/i/page.tsx
printf 'keep-dirty: app/users/[id]/page.tsx\n' >> "$SCRATCH/tree-state.md"
bash "$RPS" stage
check "glob chars in a keep-dirty path exclude only that path" $(git diff --cached --name-only | grep -q '^app/users/i/page.tsx$' && ! git diff --cached --name-only | grep -q 'id' && echo 0 || echo 1) "$(git diff --cached --name-only)"
git reset -q; rm -rf app; sed -i.bak '/app\/users/d' "$SCRATCH/tree-state.md"; rm -f "$SCRATCH/tree-state.md.bak"
# B3/B4/B17: duplicate basenames, non-ASCII paths, deleted files in baselines.
mkdir -p src/x src/y && echo 1 > src/x/index.js && echo 2 > src/y/index.js && echo 'é' > 'src/café.js' && git add -A && git commit -qm more
echo 3 >> src/x/index.js; echo 4 >> src/y/index.js; echo 'ë' >> 'src/café.js'; rm src/b.js
out="$(bash "$RPS" baselines | sort)"
eq "baselines: distinct names per path, non-ASCII round-trips, deletion marked" $'src/b.js\tdeleted\nsrc/café.js\tbaseline-src__café.js\nsrc/x/index.js\tbaseline-src__x__index.js\nsrc/y/index.js\tbaseline-src__y__index.js' "$out"
eq "baselines hold each file's own index content" "1 2" "$(cat "$SCRATCH/baseline-src__x__index.js" "$SCRATCH/baseline-src__y__index.js" | tr '\n' ' ' | sed 's/ $//')"
git checkout -q -- src; bash "$RPS" cleanup 9
# B9: cwd elsewhere must not matter.
( cd "$WORK" && git init -q elsewhere && cd elsewhere && echo z > z && bash "$RPS" delta ); rc=$?
check "delta from a foreign cwd still targets the recorded repo" $([ $rc -eq 0 ] && echo 0 || echo 1) ""
( cd src && bash "$RPS" stage ); check "stage from a subdirectory exits 0" $? ""
# B2: TAB characters in plan text survive tick.
printf '\n## Phase 8: Tabs\n\n### What to build\n\n```go\nfmt.Println("tab\\tinside")\n\t- [ ] fenced box, not a criterion\n```\n\n### Acceptance criteria\n\n- [ ] first\tcriterion with tab\n- [ ] second\n' > "$WORK/tabs.md"
grep -v 'gh-sub-issue' .agents/plans/demo-plan.md > "$WORK/p2.md"; cat "$WORK/tabs.md" >> "$WORK/p2.md"; printf '\n<!-- gh-sub-issue: 42 -->\n' >> "$WORK/p2.md"; cp "$WORK/p2.md" .agents/plans/demo-plan.md
cp .agents/plans/demo-plan.md "$WORK/before.md"
bash "$RPS" tick 8 2 >/dev/null 2>&1
check "tick preserves tabs and fenced content" $(grep -q $'first\tcriterion with tab' .agents/plans/demo-plan.md && grep -q 'tab\\tinside' .agents/plans/demo-plan.md && [ "$(diff "$WORK/before.md" .agents/plans/demo-plan.md | grep -c '^[<>]')" = 2 ] && echo 0 || echo 1) "$(diff "$WORK/before.md" .agents/plans/demo-plan.md)"
eq "fenced checkbox is not a criterion; tabbed criterion is" $'- [ ] (C1) first\tcriterion with tab\n- [x] (C2) second' "$(bash "$RPS" criteria 8)"
# B8: a symlinked plan file is updated through the link.
mv .agents/plans/demo-plan.md .agents/plans/real-plan.md && ln -s real-plan.md .agents/plans/demo-plan.md
bash "$RPS" untick 8 2 >/dev/null 2>&1
check "tick writes through a symlinked plan file" $([ -L .agents/plans/demo-plan.md ] && grep -q '^- \[ \] second' .agents/plans/real-plan.md && echo 0 || echo 1) ""
rm .agents/plans/demo-plan.md && mv .agents/plans/real-plan.md .agents/plans/demo-plan.md
# B11: unknown ids fail loudly.
bash "$RPS" criteria 99 2>"$WORK/err.txt"; rc=$?
check "criteria on an unknown phase fails" $([ $rc -ne 0 ] && grep -q "no phase '99'" "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" tick 99 1 2>"$WORK/err.txt"; rc=$?
check "tick on an unknown phase fails" $([ $rc -ne 0 ] && echo 0 || echo 1) ""
# B10: an all-n/a phase reports n/a, not zero.
bash "$RPS" ledger 77 Code n/a n/a n/a "" death
eq "phase-cost with only n/a rows prints n/a totals" "| — | n/a | — | n/a | n/a |" "$(bash "$RPS" phase-cost 77)"
# A13/B13: nested checkbox warning, fenced checkbox silence.
printf '# Plan: N\n\n## Phase 1: X\n\n### Acceptance criteria\n\n- [ ] top\n  - [ ] nested\n' > "$WORK/nested.md"
bash "$RP" init "$SKILL" "$WORK/scn" "$WORK/nested.md" 2>"$WORK/err.txt" >/dev/null
check "nested checkbox under a criterion warns" $(grep -q 'nested checkbox' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "…and a plan without Architectural decisions warns" $(grep -q "no '## Architectural decisions' heading" "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RP" init "$SKILL" "$WORK/scd" .agents/plans/demo-plan.md 42 2>"$WORK/err.txt" >/dev/null
check "a plan with Architectural decisions does not warn about them" $(grep -q 'Architectural decisions' "$WORK/err.txt" && echo 1 || echo 0) "$(cat "$WORK/err.txt")"
# A5/B12: brief values may contain {{TOKENS}}; @@ is a literal at-sign.
bash "$RPS" brief run-conventions.md rc2.md SCRATCH_DIR="$SCRATCH" PROJECT_CONVENTIONS='mentions {{SPEC_PATH}} and {{KEEP_DIRTY_NOTE}}' KEEP_DIRTY_NOTE='@@scope/pkg is fine' TICKET_DIRECTIVE='t' STANDING_HAZARDS='None.' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "brief accepts values containing placeholders and @@ literals" $([ $rc -eq 0 ] && grep -q 'mentions {{SPEC_PATH}} and {{KEEP_DIRTY_NOTE}}' "$SCRATCH/rc2.md" && grep -q '^\*\*Uncommitted user edits.\*\* @scope/pkg is fine' "$SCRATCH/rc2.md" && echo 0 || echo 1) "$(cat "$WORK/err.txt"; grep -n 'mentions\|scope' "$SCRATCH/rc2.md")"
bash "$RPS" brief brief-code.md nope.md PHASE_HEADING=h PLAN_FILE=/nonexistent/plan.md CONVENTIONS_PATH="$SCRATCH/run-conventions.md" CONTEXT_POINTERS=n DELTAS=n MANIFEST_MODIFY=n MANIFEST_REFERENCE=n SPEC_PATH="$SCRATCH/phase-1-spec.md" HUMAN_FORM=n FIX_CYCLE=n COMMIT_MSG_PATH=x HANDOFF_PATH=y 2>"$WORK/err.txt"; rc=$?
bash "$RPS" brief brief-review.md nope.md PHASE=1 SPEC_PATH="$SCRATCH/phase-1-spec.md" HUMAN_FORM=None CODE_BRIEF_PATH="$SCRATCH/phase-1-brief-code.md" SANCTIONED=None POINTERS=None EVIDENCE_PATH=x 2>"$WORK/err2.txt"; rc2=$?
check "brief refuses a CODE_BRIEF_PATH that does not exist" $([ $rc2 -ne 0 ] && grep -q 'CODE_BRIEF_PATH names' "$WORK/err2.txt" && echo 0 || echo 1) "$(cat "$WORK/err2.txt")"
bash "$RPS" brief brief-prepr.md pre-pr-brief-review.md SCOPE_REF='main...HEAD' OUT_OF_SCOPE=None HOOKS='- none' POINTERS=None >/dev/null 2>"$WORK/err2.txt"; rc2=$?
check "brief fills the pre-PR template" $([ $rc2 -eq 0 ] && grep -q 'git diff main...HEAD' "$SCRATCH/pre-pr-brief-review.md" && ! grep -q '{{' "$SCRATCH/pre-pr-brief-review.md" && echo 0 || echo 1) "$(cat "$WORK/err2.txt")"
check "brief refuses an input path that does not exist" $([ $rc -ne 0 ] && grep -q 'PLAN_FILE names /nonexistent/plan.md' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
# A2: evidence check.
printf '| C1 | MET | a.js:1 |\n| C2 | NOT MET | gap |\n\nFindings\n\nF1 — behaviour — gap at a.js:3\nF2 — documentation — stale comment\n' > "$SCRATCH/phase-9-review.md"
check "evidence passes with enough findings" $(bash "$RPS" evidence "$SCRATCH/phase-9-review.md" 2 >/dev/null && echo 0 || echo 1) ""
bash "$RPS" evidence "$SCRATCH/phase-9-review.md" 3 2>"$WORK/err.txt"; rc=$?
check "evidence fails when the file names fewer findings than the return" $([ $rc -ne 0 ] && grep -q 'names 2 distinct' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" evidence "$SCRATCH/nope.md" 0 2>"$WORK/err.txt"; rc=$?
check "evidence fails on a missing file" $([ $rc -ne 0 ] && echo 0 || echo 1) ""
printf 'no rows here\n' > "$SCRATCH/phase-9-review-2.md"
bash "$RPS" evidence "$SCRATCH/phase-9-review-2.md" 0 2>"$WORK/err.txt"; rc=$?
check "evidence fails without a C<k> row" $([ $rc -ne 0 ] && grep -q 'no C<k>' "$WORK/err.txt" && echo 0 || echo 1) ""

echo "review-path / cleanup"
eq "first evidence path is unsuffixed" "$SCRATCH/phase-3-review.md" "$(bash "$RPS" review-path 3)"
touch "$SCRATCH/phase-3-review.md"
eq "second is -2" "$SCRATCH/phase-3-review-2.md" "$(bash "$RPS" review-path 3)"
touch "$SCRATCH/phase-3-review-2.md" "$SCRATCH/phase-3-review-4.md" "$SCRATCH/phase-3-brief-review.md"
eq "next is highest+1, ignoring the brief file" "$SCRATCH/phase-3-review-5.md" "$(bash "$RPS" review-path 3)"
touch "$SCRATCH/phase-3-review-5.md"; bash "$RPS" review-path 3 >/dev/null
check "review-path rm -f's the path it returns" $([ ! -e "$SCRATCH/phase-3-review-6.md" ] && echo 0 || echo 1) ""
echo "evidence gate enforced by stage"
touch -t 200001010000 "$SCRATCH/run.env"   # pin the run start in the past so every evidence file below is unambiguously this run's
rm -f "$SCRATCH/phase-9-review-2.md"   # the junk file the failing-evidence test left; phase 9's latest is now the one that passed
bash "$RPS" stage 2>"$WORK/err.txt"; rc=$?
check "stage refuses while a phase's latest evidence file has not passed rp.sh evidence" $([ $rc -ne 0 ] && grep -q 'phase-3-review-5.md has not passed rp.sh evidence' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
printf '| C1 | MET | a.js:1 |\n\nFindings: none\n' > "$SCRATCH/phase-3-review-5.md"
bash "$RPS" evidence "$SCRATCH/phase-3-review-5.md" 0 >/dev/null
check "evidence pass writes the marker" $([ -e "$SCRATCH/phase-3-review-5.md.rp-ok" ] && echo 0 || echo 1) "$(ls "$SCRATCH" | grep rp-ok)"
bash "$RPS" stage 2>"$WORK/err.txt"; rc=$?
check "stage runs once the latest evidence file is marked (earlier unmarked files are superseded)" $rc "$(cat "$WORK/err.txt")"
rm -f "$SCRATCH/phase-3-review-5.md.rp-ok"; touch -t 200001010000 "$SCRATCH/phase-3-review-5.md"
bash "$RPS" stage 2>"$WORK/err.txt"; rc=$?
check "an evidence file older than run.env (a prior run's) does not block stage" $rc "$(cat "$WORK/err.txt")"
touch "$SCRATCH/phase-3-review-5.md"; bash "$RPS" evidence "$SCRATCH/phase-3-review-5.md" 0 >/dev/null
bash "$RPS" review-path 3 >/dev/null   # returns -6 (rm -f'd); the marker rule is about the path it returns
: > "$SCRATCH/phase-3-review-6.md.rp-ok"; bash "$RPS" review-path 3 >/dev/null
check "review-path removes a stale marker with the path it returns" $([ ! -e "$SCRATCH/phase-3-review-6.md.rp-ok" ] && echo 0 || echo 1) "$(ls "$SCRATCH" | grep rp-ok)"
touch "$SCRATCH/phase-2-commit-msg.md" "$SCRATCH/baseline-z.js" "$SCRATCH/phase-2-handoff.md"
bash "$RPS" cleanup 2
check "cleanup removed message file and baselines, kept handoff" $([ ! -e "$SCRATCH/phase-2-commit-msg.md" ] && [ ! -e "$SCRATCH/baseline-z.js" ] && [ ! -e "$SCRATCH/baseline-src__a.js" ] && [ -e "$SCRATCH/phase-2-handoff.md" ] && echo 0 || echo 1) "$(ls "$SCRATCH")"
bash "$RPS" cleanup 2; check "cleanup with nothing to delete exits 0" $? ""


echo "strip-fences"
M="$WORK/msg.md"
printf '\n```text\nfeat(x): add the strip\n\nBody with an example:\n\n```sh\nmake strip\n```\n\nRefs #1\n```\n\n' > "$M"
bash "$RPS" strip-fences "$M" 2>"$WORK/err.txt"; rc=$?
eq "strip-fences removes only the leading and trailing fences; an inner fence stays" 'feat(x): add the strip

Body with an example:

```sh
make strip
```

Refs #1' "$(cat "$M")"
check "…and reports how many it stripped" $([ $rc -eq 0 ] && grep -q '^2 fence line(s) stripped' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
cp "$M" "$WORK/before.md"; bash "$RPS" strip-fences "$M" 2>/dev/null
check "strip-fences on an unfenced message changes nothing" $(cmp -s "$WORK/before.md" "$M" && echo 0 || echo 1) "$(diff "$WORK/before.md" "$M")"
printf 'fix(x): example\n\n```sh\nmake\n```\n' > "$M"; cp "$M" "$WORK/before.md"; bash "$RPS" strip-fences "$M" 2>/dev/null
check "strip-fences keeps an inner block's closing fence at the end of an unwrapped message (review F8)" $(cmp -s "$WORK/before.md" "$M" && echo 0 || echo 1) "$(cat "$M")"
printf '```text\nfeat(x): y\n\n```sh\nmake\n```\n```\n' > "$M"; bash "$RPS" strip-fences "$M" 2>/dev/null
eq "strip-fences strips one closing fence per opening fence, so a final inner block keeps its own (review 2 F2)" $'feat(x): y\n\n```sh\nmake\n```' "$(cat "$M")"
bash "$RPS" strip-fences "$WORK/no-such-msg.md" 2>"$WORK/err.txt"; rc=$?
check "strip-fences on a missing file fails" $([ $rc -ne 0 ] && grep -q 'no file' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"

echo "commit"
# Its own repo and scratch dir, run from elsewhere: the commit lands in REPO_TOP, not the cwd.
( cd "$WORK" && git init -q cm && cd cm && git config user.email t@example.com && git config user.name t && git config commit.gpgsign false \
  && printf '# Plan: C\n\n## Architectural decisions\n\n- none\n\n## Phase 1: A\n\n### Acceptance criteria\n\n- [ ] one\n' > plan.md \
  && echo a > a.txt && git add a.txt && git commit -qm init && bash "$RP" init "$SKILL" "$WORK/scc" "$WORK/cm/plan.md" >/dev/null 2>&1 )
CM="$WORK/cm"; CS="$WORK/scc"
printf '#!/bin/sh\nseq 1 30 | sed "s/^/hook line /"\necho "Test Files  3 passed"\n' > "$CM/.git/hooks/pre-commit"; chmod +x "$CM/.git/hooks/pre-commit"
printf '```\nfeat(x): land it\n\nBody.\n```\n' > "$CS/phase-1-commit-msg.md"; : > "$CS/baseline-a.txt"
echo b >> "$CM/a.txt"; git -C "$CM" add a.txt
out="$(cd "$WORK" && bash "$CS/rp.sh" commit 1 2>"$WORK/err.txt")"; rc=$?
check "commit lands the phase commit in the recorded repo with the fence-stripped message" $([ $rc -eq 0 ] && [ "$(git -C "$CM" log -1 --format=%B)" = $'feat(x): land it\n\nBody.' ] && grep -q '^2 fence line(s) stripped' "$WORK/err.txt" && echo 0 || echo 1) "rc=$rc $(cat "$WORK/err.txt"; git -C "$CM" log -1 --format=%B)"
check "…prints the new commit and the log's path, none of the hook's output, keeping the full log (the tail was commitlint boilerplate)" $(printf '%s\n' "$out" | grep -q "^$(git -C "$CM" rev-parse --short HEAD) feat(x): land it" && printf '%s\n' "$out" | grep -qx 'hook output: 31 line(s) in .*/scc/commit-1\.log' && ! printf '%s\n' "$out" | grep -q 'Test Files\|hook line' && [ "$(wc -l < "$CS/commit-1.log" | tr -d ' ')" = 31 ] && echo 0 || echo 1) "$out"
check "…then runs cleanup: the message file and baselines are gone" $([ ! -e "$CS/phase-1-commit-msg.md" ] && [ ! -e "$CS/baseline-a.txt" ] && echo 0 || echo 1) "$(ls "$CS")"
printf '#!/bin/sh\necho "lint: 1 error"\nexit 1\n' > "$CM/.git/hooks/pre-commit"
printf 'feat(x): rejected\n' > "$CS/phase-2-commit-msg.md"; : > "$CS/baseline-b.txt"
echo c >> "$CM/a.txt"; git -C "$CM" add a.txt; head_before="$(git -C "$CM" rev-parse HEAD)"
out="$(bash "$CS/rp.sh" commit 2 2>"$WORK/err.txt")"; rc=$?
check "a hook rejection exits non-zero with the hook's output and keeps the message file and baselines (a piped commit hid this)" $([ $rc -ne 0 ] && [ "$(git -C "$CM" rev-parse HEAD)" = "$head_before" ] && printf '%s\n' "$out" | grep -q 'lint: 1 error' && grep -q 'is kept' "$WORK/err.txt" && [ -f "$CS/phase-2-commit-msg.md" ] && [ -f "$CS/baseline-b.txt" ] && echo 0 || echo 1) "rc=$rc $out $(cat "$WORK/err.txt")"
bash "$CS/rp.sh" commit 3 2>"$WORK/err.txt"; rc=$?
check "commit refuses when the message file is absent and names the fallback" $([ $rc -ne 0 ] && grep -q 'Skill(commit)' "$WORK/err.txt" && [ "$(git -C "$CM" rev-parse HEAD)" = "$head_before" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"

echo "anchor"
printf '# Plan: A\n\n## Architectural decisions\n\n- keep `v1` routes\n\n## Phase 1: A\n\n```ts\n  // module-level so it stays stable\nconst x = 1\n```\n\n### Acceptance criteria\n\n- [ ] one\n\n## Phase 2: B\n\nkeep the `v1` routes too\n\nuse a.b here\nuse axb here\n' > "$WORK/anchor.md"
bash "$RP" init "$SKILL" "$WORK/sca" "$WORK/anchor.md" >/dev/null 2>&1
eq "anchor prints each matching plan line verbatim, with <after> lines below it, under a phase/line header" "--- phase 1, line 10
  // module-level so it stays stable
const x = 1
1 match(es)" "$(bash "$WORK/sca/rp.sh" anchor 'module-level' 1)"
out="$(bash "$WORK/sca/rp.sh" anchor '`v1` routes')"
check "anchor names every match and warns that amend --text needs a unique one" $(printf '%s\n' "$out" | grep -qx -- '--- plan, line 5' && printf '%s\n' "$out" | grep -qx -- '--- phase 2, line 20' && printf '%s\n' "$out" | grep -q '^2 match(es) — amend --text needs a unique anchor' && echo 0 || echo 1) "$out"
eq "anchor matches the fragment literally: a regex metacharacter matches only itself" $'--- phase 2, line 22\nuse a.b here\n1 match(es)' "$(bash "$WORK/sca/rp.sh" anchor 'a.b')"
bash "$WORK/sca/rp.sh" anchor $'two\nlines' 2>"$WORK/err.txt"; rc=$?
check "anchor refuses a multi-line fragment" $([ $rc -ne 0 ] && grep -q 'one line' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
out="$(bash "$WORK/sca/rp.sh" anchor 'module-level' 1 | sed '1d;$d')"
bash "$WORK/sca/rp.sh" amend --text "$out" 'const x = 1' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "anchor's lines are amend --text's <old> as printed: the amend matches them exactly once" $([ $rc -eq 0 ] && ! grep -q 'module-level' "$WORK/anchor.md" && echo 0 || echo 1) "rc=$rc $(cat "$WORK/err.txt")"
printf '# Plan: R\r\n\r\n## Architectural decisions\r\n\r\n- none\r\n\r\n## Phase 1: A\r\n\r\nfirst line\r\nsecond line\r\n\r\n### Acceptance criteria\r\n\r\n- [ ] one\r\n' > "$WORK/crlf.md"
bash "$RP" init "$SKILL" "$WORK/scr" "$WORK/crlf.md" >/dev/null 2>&1
bash "$WORK/scr/rp.sh" amend --text "$(bash "$WORK/scr/rp.sh" anchor 'first line' 1 | sed '1d;$d')" 'one line' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "on a CRLF plan, a multi-line anchor from anchor still matches amend --text (review F6)" $([ $rc -eq 0 ] && grep -q '^one line$' "$WORK/crlf.md" && ! grep -q 'second line' "$WORK/crlf.md" && echo 0 || echo 1) "rc=$rc $(cat "$WORK/err.txt")"
bash "$WORK/sca/rp.sh" anchor 'no such text' 2>"$WORK/err.txt"; rc=$?
check "anchor with no match exits non-zero" $([ $rc -ne 0 ] && grep -q 'no plan line contains' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$WORK/sca/rp.sh" anchor 'x' two 2>"$WORK/err.txt"; rc=$?
check "anchor refuses a non-numeric <after>" $([ $rc -ne 0 ] && grep -q 'number of lines' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"

echo "brief"
touch "$SCRATCH/run-conventions.md"
out="$(bash "$RPS" brief brief-code.md phase-1-brief-code.md PHASE_HEADING='Phase 1: Bootstrap' PLAN_FILE="$PWD/.agents/plans/demo-plan.md" CONVENTIONS_PATH="$SCRATCH/run-conventions.md" CONTEXT_POINTERS=$'- `research-a.md`\n- none' DELTAS='None' MANIFEST_MODIFY='- `src/a.js`' MANIFEST_REFERENCE='- `src/b.js` — "quoted" & <special> $chars' SPEC_PATH="$SCRATCH/phase-1-spec.md" HUMAN_FORM='None' FIX_CYCLE='None — first attempt.' COMMIT_MSG_PATH="$SCRATCH/phase-1-commit-msg.md" HANDOFF_PATH="$SCRATCH/phase-1-handoff.md" 2>"$WORK/err.txt")"; rc=$?
check "brief fills a template" $rc "$(cat "$WORK/err.txt")"
check "brief prints path and size" $(printf '%s' "$out" | grep -q 'phase-1-brief-code.md ([0-9]* bytes)' && echo 0 || echo 1) "$out"
check "multi-line and special-character values survive" $(grep -q '^- none$' "$SCRATCH/phase-1-brief-code.md" && grep -Fq '"quoted" & <special> $chars' "$SCRATCH/phase-1-brief-code.md" && echo 0 || echo 1) ""
check "no placeholder remains" $(grep -q '{{' "$SCRATCH/phase-1-brief-code.md" && echo 1 || echo 0) "$(grep '{{' "$SCRATCH/phase-1-brief-code.md")"
bash "$RPS" brief brief-code.md x.md PHASE_HEADING=h 2>"$WORK/err.txt"; rc=$?
check "brief refuses unfilled placeholders" $([ $rc -ne 0 ] && grep -q 'unfilled placeholders' "$WORK/err.txt" && grep -q 'SPEC_PATH' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "…and writes nothing" $([ ! -e "$SCRATCH/x.md" ] && echo 0 || echo 1) ""
echo 'from a file' > "$WORK/val.txt"
bash "$RPS" brief run-conventions.md run-conventions.md SCRATCH_DIR="$SCRATCH" PROJECT_CONVENTIONS=@"$WORK/val.txt" KEEP_DIRTY_NOTE='None declared.' TICKET_DIRECTIVE='Use `#42` as the ticket identifier.' STANDING_HAZARDS=$'- **Never run `terraform apply`.** Nothing in this plan is applied until Phase 3, and that apply is a human action. No agent applies anything.\n- Always prefix Terraform commands with `AWS_PROFILE="sitevue-aws-profile"`. The profile has **no default region** — export `AWS_REGION=us-east-2` for raw `aws` CLI calls.' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "brief accepts @file values" $([ $rc -eq 0 ] && grep -q '^from a file$' "$SCRATCH/run-conventions.md" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
# A DELTAS/SANCTIONED line that restates a standing hazard is warned about, never refused.
# Floor: five shared terms. Both lines below are quoted from the 2026-09-14 infra run: the
# first fired at 7 shared terms and restates the `terraform apply` hazard; the second fired
# at 3 (terraform, profile, sitevue) and is the phase-specific line the floor of 3 kept
# flagging — 14 such warnings in that run, every one judged phase-specific and kept.
GENUINE='- **You write the runbook; you do NOT execute it.** Phases 1 and 2 are committed but **nothing has been applied to AWS**. The `terraform apply`, the deliberate break, and the two pipeline runs are human actions gated behind this phase'"'"'s human-form criteria. Never run `terraform apply`, never start a pipeline execution, never modify a bucket.'
SPECIFIC='- `terraform fmt -recursive` and `AWS_PROFILE="sitevue-aws-profile" terraform validate` must still pass; re-run both and report them. A comment deletion should not move the plan numbers, but run `AWS_PROFILE="sitevue-aws-profile" terraform plan -target=module.webapp_pipeline` and confirm it still reads `Plan: 1 to add, 1 to change, 0 to destroy` — say so loudly if it does not.'
BC="PHASE_HEADING=h PLAN_FILE=$PWD/.agents/plans/demo-plan.md CONVENTIONS_PATH=$SCRATCH/run-conventions.md CONTEXT_POINTERS=n MANIFEST_MODIFY=n MANIFEST_REFERENCE=n SPEC_PATH=$SCRATCH/phase-1-spec.md HUMAN_FORM=None FIX_CYCLE=n COMMIT_MSG_PATH=x HANDOFF_PATH=y"
# shellcheck disable=SC2086
bash "$RPS" brief brief-code.md hz1.md $BC DELTAS="- Line-number drift: the helper moved to src/util.js.
$GENUINE" >/dev/null 2>"$WORK/err.txt"; rc=$?
check "brief warns when a DELTAS line restates a standing hazard (7 shared terms), and still writes the brief" $([ $rc -eq 0 ] && grep -q 'DELTAS line 2 restates a standing hazard (7 shared terms)' "$WORK/err.txt" && [ -s "$SCRATCH/hz1.md" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
check "…and names the colliding hazard bullet" $(grep -Fq 'hazard: - **Never run `terraform apply`.**' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
# shellcheck disable=SC2086
bash "$RPS" brief brief-code.md hz2.md $BC DELTAS="- Line-number drift: the helper moved to src/util.js.
$SPECIFIC
- Resolved ambiguity: C4 means the exported name, not the file name." >/dev/null 2>"$WORK/err.txt"; rc=$?
check "…and is silent for a phase-specific line sharing 3 terms with a hazard" $([ $rc -eq 0 ] && [ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" brief brief-review.md hz3.md PHASE=1 SPEC_PATH="$SCRATCH/phase-1-spec.md" HUMAN_FORM=None CODE_BRIEF_PATH="$SCRATCH/phase-1-brief-code.md" POINTERS=None EVIDENCE_PATH=e SANCTIONED="- Ordered comment deletion in src/a.js (F2).
$GENUINE" >/dev/null 2>"$WORK/err.txt"; rc=$?
check "…and checks SANCTIONED in a Review brief too" $([ $rc -eq 0 ] && grep -q 'SANCTIONED line 2 restates a standing hazard' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
# The floor itself: exactly 4 shared terms is silent, exactly 5 warns (synthetic pair against the first hazard).
# shellcheck disable=SC2086
bash "$RPS" brief brief-code.md hz4.md $BC DELTAS='- Never apply terraform changes in this pass; nothing else moves.' >/dev/null 2>"$WORK/err.txt"
check "4 shared terms is under the floor" $([ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
# shellcheck disable=SC2086
bash "$RPS" brief brief-code.md hz5.md $BC DELTAS='- Never apply terraform changes in this pass; nothing is applied.' >/dev/null 2>"$WORK/err.txt"
check "5 shared terms is the floor" $(grep -q 'restates a standing hazard (5 shared terms)' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" brief brief-diagnose.md phase-2-brief-diagnose-C3.md PHASE=2 CRITERION=C3 PLAN_FILE="$PWD/.agents/plans/demo-plan.md" SPEC_PATH="$SCRATCH/phase-2-spec.md" CONVENTIONS_PATH="$SCRATCH/run-conventions.md" HUMAN_REPORT=$'C3 fails: `aws ec2 describe-instances` prints `Unknown options: --volume-initialization-rate`.\nNothing in the repo changed.' AUTHORISED_COMMANDS=$'- `which -a aws`\n- `aws --version`\n- `cat logs/service.log`' DIGEST_PATH="$SCRATCH/phase-2-diagnose-C3.md" >/dev/null 2>"$WORK/err.txt"; rc=$?
check "brief fills brief-diagnose.md" $rc "$(cat "$WORK/err.txt")"
check "diagnose brief carries the report, the closed list, the digest path, and no placeholder" $(grep -Fq 'Unknown options: --volume-initialization-rate' "$SCRATCH/phase-2-brief-diagnose-C3.md" && grep -q '^- `aws --version`$' "$SCRATCH/phase-2-brief-diagnose-C3.md" && grep -Fq "$SCRATCH/phase-2-diagnose-C3.md" "$SCRATCH/phase-2-brief-diagnose-C3.md" && ! grep -q '{{' "$SCRATCH/phase-2-brief-diagnose-C3.md" && echo 0 || echo 1) "$(grep -n '{{\|aws --version' "$SCRATCH/phase-2-brief-diagnose-C3.md")"
check "diagnose brief states the read-only mandate itself" $(grep -q 'never run a command that creates, modifies, deletes' "$SCRATCH/phase-2-brief-diagnose-C3.md" && grep -q 'nothing else' "$SCRATCH/phase-2-brief-diagnose-C3.md" && echo 0 || echo 1) ""
check "DIGEST_PATH is an output slot: brief accepts it without the file existing" $([ ! -e "$SCRATCH/phase-2-diagnose-C3.md" ] && echo 0 || echo 1) ""
for t in brief-research.md brief-review.md brief-rereview.md brief-diagnose.md; do
  keys="$(grep -oE '\{\{[A-Z0-9_]+\}\}' "$SCRATCH/briefs/$t" | sort -u | tr -d '{}' | awk -v f="$SCRATCH/phase-1-spec.md" '/^(CONVENTIONS_PATH|SPEC_PATH|PLAN_FILE|PRIOR_EVIDENCE|CODE_BRIEF_PATH)$/ { print $0 "=" f; next } { print $0 "=v" }' | tr '\n' ' ')"
  # shellcheck disable=SC2086
  bash "$RPS" brief "$t" "out-$t" $keys >/dev/null 2>"$WORK/err.txt"; rc=$?
  check "template $t fills with all its placeholders" $rc "$(cat "$WORK/err.txt")"
done
bash "$RPS" brief nope.md y.md 2>"$WORK/err.txt"; rc=$?
check "brief names missing template" $([ $rc -ne 0 ] && grep -q 'no template' "$WORK/err.txt" && echo 0 || echo 1) ""

echo "wait"
printf '0' > "$WORK/ctr"
out="$(bash "$RPS" wait "n=\$(cat '$WORK/ctr'); echo \$((n+1)) > '$WORK/ctr'; if [ \$n -ge 2 ]; then echo succeeded; else echo pending; fi" 'succeeded' 10 1 2>"$WORK/err.txt")"; rc=$?
check "wait polls until the state matches and exits 0" $rc "$(cat "$WORK/err.txt")"
eq "wait prints the matching line bare, once" "succeeded" "$out"
out="$(bash "$RPS" wait 'echo pending' 'succeeded' 2 1 2>"$WORK/err.txt")"; rc=$?
check "wait times out with exit 1" $([ $rc -eq 1 ] && echo 0 || echo 1) "rc=$rc $(cat "$WORK/err.txt")"
check "wait's timeout line names the last state" $(printf '%s\n' "$out" | grep -Eqx 'timeout after [0-9]+s \([0-9]+ poll\(s\)\) — last state: pending' && echo 0 || echo 1) "$out"
out="$(bash "$RPS" wait 'echo failed' 'succeeded|failed' 5 1)"; rc=$?
check "wait ends on any named terminal state (alternation)" $([ $rc -eq 0 ] && [ "$out" = failed ] && echo 0 || echo 1) "rc=$rc $out"
out="$(bash "$RPS" wait "printf 'InService\r\n'" 'InService' 5 1)"; rc=$?
check "wait matches a CRLF-terminated state" $([ $rc -eq 0 ] && [ "$out" = InService ] && echo 0 || echo 1) "rc=$rc $out"
out="$(bash "$RPS" wait "printf 'a\nsucceeded\n\n'" 'succeeded' 5 1)"; rc=$?
check "wait matches any output line, ignoring trailing blank lines" $([ $rc -eq 0 ] && [ "$out" = succeeded ] && echo 0 || echo 1) "rc=$rc $out"
out="$(bash "$RPS" wait 'echo boom >&2; exit 3' 'succeeded' 1 1)"; rc=$?
check "wait reports a failing command as a state, not a crash" $([ $rc -eq 1 ] && printf '%s' "$out" | grep -Fq 'last state: (exit 3: boom)' && echo 0 || echo 1) "rc=$rc $out"
out="$(bash "$RPS" wait 'exit 3' '\(exit 3: \)' 5 1)"; rc=$?
check "wait can treat a command failure as terminal" $([ $rc -eq 0 ] && echo 0 || echo 1) "rc=$rc $out"
bash "$RPS" wait 'echo x' 'x' abc 2>"$WORK/err.txt"; rc=$?
check "wait rejects a non-numeric timeout" $([ $rc -ne 0 ] && grep -q 'not a positive integer' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RPS" wait 'echo x' 'x' 5 0 2>"$WORK/err.txt"; rc=$?
check "wait rejects a zero interval" $([ $rc -ne 0 ] && echo 0 || echo 1) ""
bash "$RPS" wait 'echo x' 2>"$WORK/err.txt"; rc=$?
check "wait requires a timeout" $([ $rc -ne 0 ] && echo 0 || echo 1) ""
printf '0' > "$GH_PR_CTR"   # the command is completion-templates.md's own Step 5d call, so its quoting is under test too
pr_cmd="$(sed -n 's|.*rp\.sh" wait "\(gh pr list[^"]*\)".*|\1|p' "$SKILL/references/completion-templates.md" | sed 's|<branch_name>|plan/demo|')"
out="$(bash "$RPS" wait "${pr_cmd:?Step 5d wait call not found}" '[0-9]+' 10 1 2>"$WORK/err.txt")"; rc=$?
check "wait on the declared-PR poll captures the number bare after two empty answers" $([ $rc -eq 0 ] && [ "$out" = 57 ] && [ "$(cat "$GH_PR_CTR")" = 3 ] && echo 0 || echo 1) "rc=$rc out=$out polls=$(cat "$GH_PR_CTR") $(cat "$WORK/err.txt")"
check "wait leaves no stderr scratch file behind" $(! ls "$SCRATCH"/.wait-stderr.* >/dev/null 2>&1 && echo 0 || echo 1) "$(ls "$SCRATCH"/.wait-stderr.* 2>/dev/null)"

echo "pr-conventions"
C="$WORK/sce/rp.sh"; CF="$WORK/sce/pr-conventions.md"   # its repository is this fixture's, which has no nested instruction file
bash "$C" pr-conventions 2>"$WORK/err.txt"; rc=$?
check "pr-conventions with nothing recorded fails and names Step 1d" $([ $rc -ne 0 ] && grep -q 'nothing recorded yet' "$WORK/err.txt" && grep -q 'Step 1d' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
out="$(bash "$C" pr-conventions silent 'Demo Feature' 2>"$WORK/err.txt")"; rc=$?
eq "a repo that states no convention: silent, the feature name as the title, no record line" $'open-mode: silent\ntitle: Demo Feature' "$out"
check "…exits 0, silently" $([ $rc -eq 0 ] && [ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
out="$(bash "$C" pr-conventions declared '  Add the demo feature ' '`Plan reviewed:`' 'Verified' 2>"$WORK/err.txt")"
eq "a repo that states one: declared, the formatted title, each label once with its colon (backticks and outer space dropped)" $'open-mode: declared\ntitle: Add the demo feature\nrecord-line: Plan reviewed:\nrecord-line: Verified:' "$out"
eq "pr-conventions with no arguments prints the record" "$out" "$(bash "$C" pr-conventions)"
eq "pr-conventions title prints the title alone" "Add the demo feature" "$(bash "$C" pr-conventions title)"
bash "$C" pr-conventions declared 'Fix `rp.sh` "quoting" & $HOME' 'Verified:' 'Rollout:' >/dev/null
eq "a later call replaces mode and title and keeps every label already recorded (a resume re-runs Step 1d)" $'open-mode: declared\ntitle: Fix `rp.sh` "quoting" & $HOME\nrecord-line: Plan reviewed:\nrecord-line: Verified:\nrecord-line: Rollout:' "$(cat "$CF")"
eq "…and the title round-trips shell-special characters" 'Fix `rp.sh` "quoting" & $HOME' "$(bash "$C" pr-conventions title)"
eq "a sole none is no label in the Step 1d form either, and every label already recorded stays" "$(cat "$CF")" "$(bash "$C" pr-conventions declared 'Fix `rp.sh` "quoting" & $HOME' none)"
cp "$CF" "$WORK/before.md"
bash "$C" pr-conventions draft 'X' 2>"$WORK/err.txt"; rc1=$?
bash "$C" pr-conventions declared 2>"$WORK/err2.txt"; rc2=$?
bash "$C" pr-conventions declared $'two\nlines' 2>"$WORK/err3.txt"; rc3=$?
bash "$C" pr-conventions declared 'X' '``' 2>"$WORK/err4.txt"; rc4=$?
check "pr-conventions refuses an unknown mode, a missing title, a two-line title and an empty label" $([ $rc1 -ne 0 ] && grep -q 'declared or silent' "$WORK/err.txt" && [ $rc2 -ne 0 ] && grep -q 'missing <title>' "$WORK/err2.txt" && [ $rc3 -ne 0 ] && grep -q 'one line' "$WORK/err3.txt" && [ $rc4 -ne 0 ] && grep -q 'label is empty' "$WORK/err4.txt" && echo 0 || echo 1) "rc=$rc1 $rc2 $rc3 $rc4 $(cat "$WORK"/err*.txt)"
check "…and every refusal left the record unchanged" $(cmp -s "$WORK/before.md" "$CF" && echo 0 || echo 1) "$(cat "$CF")"
out="$(bash "$RPS" pr-conventions declared 'X' 2>"$WORK/err.txt")"; rc=$?   # GH-backed (issue 42), and this fixture repo has no nested instruction file
check "a GH-backed run in a repo with no nested instruction file records, exits 0 and owes no lookup" $([ $rc -eq 0 ] && [ "$out" = $'open-mode: declared\ntitle: X' ] && [ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "rc=$rc out=$out $(cat "$WORK/err.txt")"
eq "…and its record-lines prints none, with nothing on stderr" "none|" "$(bash "$RPS" record-lines "$(git branch --show-current)" 2>"$WORK/err.txt")|$(cat "$WORK/err.txt")"
# A nested instruction file can hold a record-line rule the root never names (an infra/AGENTS.md, say).
# Its own repository: these tests commit, and the fixture repo's index belongs to the staging tests.
( cd "$WORK" && git init -q prrepo && cd prrepo && git config user.email t@example.com && git config user.name t && git config commit.gpgsign false \
  && mkdir -p infra/deep src .agents/skills/x && echo '# root rules' > AGENTS.md && echo '# infra rules' > infra/AGENTS.md && echo '# deeper' > infra/deep/CLAUDE.md && echo '# an installed skill' > .agents/skills/x/AGENTS.md \
  && printf '# Plan: Demo Feature\n\n## Architectural decisions\n\n- none\n\n## Phase 1: Only\n\n### Acceptance criteria\n\n- [ ] one\n' > plan.md \
  && git add -A && git commit -qm init && bash "$RP" init "$SKILL" "$WORK/prs" plan.md 42 >/dev/null 2>&1 && bash "$RP" init "$SKILL" "$WORK/prl" plan.md >/dev/null 2>&1 ); rc=$?
check "the nested-instructions repo is set up" $rc ""
P="$WORK/prs/rp.sh"; PCF="$WORK/prs/pr-conventions.md"; PR_BASE="$(git -C "$WORK/prrepo" branch --show-current)"
out="$(bash "$P" pr-conventions declared 'Demo feature' 'Verified:')"
check "a local-only run composes no PR body, so it owes no lookup" $(bash "$WORK/prl/rp.sh" pr-conventions declared 'Demo feature' | grep -q 'lookup owed' && echo 1 || echo 0) ""
check "with nested instruction files, a GH-backed run's pr-conventions names the lookup it owes, its question and the command that records the answer (the root file and a tool directory's are not counted)" $(printf '%s\n' "$out" | grep -q '^lookup owed, unless this run submits no PR (--no-pr, --no-branch): 2 nested instruction file(s)' && printf '%s\n' "$out" | grep -q 'Before the next phase is spawned' && printf '%s\n' "$out" | grep -q 'rp.sh pr-conventions --nested' && printf '%s\n' "$out" | grep -q 'eight lines or fewer; write nothing' && echo 0 || echo 1) "$out"
out="$(bash "$P" pr-conventions --nested 'Plan reviewed:')"
eq "--nested adds the lookup's labels, keeps mode and title, and marks the lookup asked" $'open-mode: declared\ntitle: Demo feature\nrecord-line: Verified:\nrecord-line: Plan reviewed:\nnested-lookup: asked' "$out"
out="$(bash "$P" pr-conventions declared 'Demo feature')"
check "…after which a resume's Step 1d call owes no second lookup and loses no label" $(! printf '%s\n' "$out" | grep -q 'lookup owed' && grep -q '^record-line: Plan reviewed:$' "$PCF" && grep -q '^nested-lookup: asked$' "$PCF" && echo 0 || echo 1) "$out"
rm -f "$PCF"; bash "$P" pr-conventions silent 'Demo Feature' >/dev/null
out="$(bash "$P" pr-conventions --nested none)"
eq "--nested none records that the lookup found nothing, as no label" $'open-mode: silent\ntitle: Demo Feature\nnested-lookup: asked' "$out"
rm -f "$PCF"; bash "$P" pr-conventions --nested 'Verified:' 2>"$WORK/err.txt"; rc=$?
check "--nested before the root record fails" $([ $rc -ne 0 ] && grep -q 'record the root instructions first' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"

echo "record-lines"
( cd "$WORK/prrepo" && git checkout -q -b plan/demo \
  && echo 1 > infra/a.tf && git add infra/a.tf && git commit -q -F - <<'MSG'
feat(#42): Add the alarm

Wire the alarm to the topic.

Plan reviewed: 3 to add, 1 to change, 0 to destroy

Ticket: #42
MSG
) && ( cd "$WORK/prrepo" && echo 2 > infra/b.tf && git add infra/b.tf && git commit -q -F - <<'MSG'
feat(#42): Roll the pin

Verified: scripts/test_sched_lease.py, scripts/test_ghost_check.py,
  scripts/test_pins.py — passed
Rollout: thor, sv-livetick-prod — 2026-10-21 — drift_packages 0
Ticket: #42

Not a record, though it names one: see Plan reviewed: above.
MSG
) && ( cd "$WORK/prrepo" && echo 3 > src/d.js && git add src/d.js && git commit -qm 'Verified: a subject is not a record line' ); rc=$?
check "three commits on the plan branch: two carry record lines, one none" $rc ""
bash "$P" record-lines "$PR_BASE" 2>"$WORK/err.txt"; rc=$?
check "record-lines before pr-conventions fails and names it" $([ $rc -ne 0 ] && grep -q 'pr-conventions comes first' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$P" pr-conventions silent 'Demo Feature' >/dev/null
eq "record-lines with no label recorded prints none: a repo that requires no record line gets no Records section" "none" "$(bash "$P" record-lines "$PR_BASE" 2>"$WORK/err.txt")"
check "…and repeats, on stderr, the lookup nobody has answered, worded for Step 5d: a miss at Step 1d must not end as a silent none" $(grep -q '^lookup owed, unless this run submits no PR (--no-pr, --no-branch): 2 nested' "$WORK/err.txt" && grep -q 'now, before the body is composed' "$WORK/err.txt" && grep -q 'then run record-lines again, once its answer is recorded: rp.sh pr-conventions --nested' "$WORK/err.txt" && ! grep -q 'next phase' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$P" pr-conventions --nested none >/dev/null; bash "$P" record-lines "$PR_BASE" >/dev/null 2>"$WORK/err.txt"
check "…and is silent once it has been" $([ ! -s "$WORK/err.txt" ] && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$P" pr-conventions declared 'Demo feature' 'Plan reviewed:' 'Verified:' 'Rollout:' >/dev/null
h1="$(git -C "$WORK/prrepo" log --format=%h -1 HEAD~2)"; h2="$(git -C "$WORK/prrepo" log --format=%h -1 HEAD~1)"
eq "record-lines lists each labelled commit-body line with its commit, oldest first: a wrapped line joined, stopping at the next label and at a trailer, a mid-line mention ignored" "- Plan reviewed: 3 to add, 1 to change, 0 to destroy ($h1)
- Verified: scripts/test_sched_lease.py, scripts/test_ghost_check.py, scripts/test_pins.py — passed ($h2)
- Rollout: thor, sv-livetick-prod — 2026-10-21 — drift_packages 0 ($h2)" "$(bash "$P" record-lines "$PR_BASE")"
eq "record-lines reads the repository init ran in, whatever the caller's directory" "3" "$(cd / && bash "$P" record-lines "$PR_BASE" | wc -l | tr -d ' ')"
git -C "$WORK/prrepo" update-ref refs/remotes/origin/trunk "$PR_BASE"
eq "record-lines takes a base that exists only on origin" "3" "$(bash "$P" record-lines trunk | wc -l | tr -d ' ')"
git -C "$WORK/prrepo" update-ref "refs/remotes/origin/$PR_BASE" "$h1"
eq "a commit origin's base already holds is not this PR's, though the local base is behind it" "- Verified: scripts/test_sched_lease.py, scripts/test_ghost_check.py, scripts/test_pins.py — passed ($h2)
- Rollout: thor, sv-livetick-prod — 2026-10-21 — drift_packages 0 ($h2)" "$(bash "$P" record-lines "$PR_BASE")"
git -C "$WORK/prrepo" update-ref "refs/remotes/origin/$PR_BASE" "$PR_BASE"; git -C "$WORK/prrepo" update-ref "refs/heads/$PR_BASE" "$h1"
eq "a commit only the local base holds is unpushed, so it is in the PR and its line is listed" "3" "$(bash "$P" record-lines "$PR_BASE" | wc -l | tr -d ' ')"
git -C "$WORK/prrepo" update-ref "refs/heads/$PR_BASE" "refs/remotes/origin/$PR_BASE"; git -C "$WORK/prrepo" update-ref -d "refs/remotes/origin/$PR_BASE"
rm -f "$PCF"; bash "$P" pr-conventions declared 'Demo feature' 'Change set reviewed:' >/dev/null
eq "record-lines with a label no commit carries prints none" "none" "$(bash "$P" record-lines "$PR_BASE" 2>/dev/null)"
bash "$P" record-lines no-such-branch 2>"$WORK/err.txt"; rc=$?
check "record-lines on an unknown base branch fails" $([ $rc -ne 0 ] && grep -q "no branch 'no-such-branch'" "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"

echo "pr-attach"
printf '## Summary\n\nThe run'"'"'s own body.\n\n---\nOpened automatically.\n\n' > "$WORK/pr-body.md"
pr_reset() { rm -f "$GH_PR_DIR"/*; printf 'feat: Wire it\n' > "$GH_PR_DIR/title"; printf 'auto-generated\n' > "$GH_PR_DIR/body"; }
pr_reset
out="$(bash "$RPS" pr-attach 57 'Demo feature' "$WORK/pr-body.md" main 10 1 2>"$WORK/err.txt")"; rc=$?
check "pr-attach on a PR nothing rewrites exits 0 after one edit" $([ $rc -eq 0 ] && [ "$(wc -l < "$GH_PR_DIR/edits" | tr -d ' ')" = 1 ] && echo 0 || echo 1) "rc=$rc out=$out $(cat "$WORK/err.txt")"
eq "…reporting the confirmation, with no re-apply" "PR #57: title and body confirmed on three reads in a row" "$out"
check "…having set the title, the body and the base (a CRLF and a trailing blank line in the read-back still match)" $([ "$(cat "$GH_PR_DIR/title")" = 'Demo feature' ] && cmp -s "$WORK/pr-body.md" "$GH_PR_DIR/body" && [ "$(cat "$GH_PR_DIR/base")" = main ] && echo 0 || echo 1) "$(cat "$GH_PR_DIR/title" "$GH_PR_DIR/base")"
eq "…through the REST call, at the host and repository in the PR's own URL" "github.com repos/o/r/pulls/57" "$(cat "$GH_PR_DIR/endpoint" 2>/dev/null)"
pr_reset; cp "$WORK/pr-body.md" "$WORK/pr body @1.md"
out="$(GH_PR_URL=https://ghe.example.com/team/app/pull/57 bash "$RPS" pr-attach 57 '@team: a=b for {owner}/{repo}, 100%' "$WORK/pr body @1.md" main 10 1 2>"$WORK/err.txt")"; rc=$?
check "a PR on another host, in a repository gh api would not pick for itself, is edited where its URL says" $([ $rc -eq 0 ] && [ "$(cat "$GH_PR_DIR/endpoint" 2>/dev/null)" = "ghe.example.com repos/team/app/pulls/57" ] && echo 0 || echo 1) "rc=$rc out=$out endpoint=$(cat "$GH_PR_DIR/endpoint" 2>/dev/null) $(cat "$WORK/err.txt")"
check "…its title, which gh could read a file, a field or a placeholder into, sent as written, and its body read from a path with a space and an @" $([ "$(cat "$GH_PR_DIR/title")" = '@team: a=b for {owner}/{repo}, 100%' ] && cmp -s "$WORK/pr-body.md" "$GH_PR_DIR/body" && echo 0 || echo 1) "title=$(cat "$GH_PR_DIR/title")"
# The Step 5d sequence as completion-templates.md writes it: the poll sees the PR, the edit
# succeeds and reads back intact, and only then does the workflow's second write replace the body.
pr_reset; printf '0' > "$GH_PR_CTR"
attach_cmd="$(sed -n 's|.*rp\.sh" \(pr-attach "\$num" .*\)$|\1|p' "$SKILL/references/completion-templates.md" | sed "s|\"\$(bash \"<scratch_dir>/rp.sh\" pr-conventions title)\"|'Demo feature'|; s|<temp-pr-body.md>|'$WORK/pr-body.md'|; s|<base_branch>|main|")"
check "completion-templates.md's Step 5d attach call is the one under test" $(printf '%s' "$attach_cmd" | grep -qx "pr-attach \"\$num\" 'Demo feature' '$WORK/pr-body.md' main" && echo 0 || echo 1) "attach_cmd=$attach_cmd"
num="$(bash "$RPS" wait "$pr_cmd" '[0-9]+' 10 1)"
out="$(export GH_PR_REWRITE=once; eval "bash \"\$RPS\" $attach_cmd 30 1" 2>"$WORK/err.txt")"; rc=$?   # the template's call, with a test-sized bound
check "a title and body the workflow rewrites once, after the edit has already read back intact, are re-applied; pr-attach exits 0 only after three more matching reads" $([ $rc -eq 0 ] && [ "$(cat "$GH_PR_DIR/views")" = 5 ] && [ "$(wc -l < "$GH_PR_DIR/edits" | tr -d ' ')" = 2 ] && echo 0 || echo 1) "rc=$rc out=$out views=$(cat "$GH_PR_DIR/views" 2>/dev/null) edits=$(cat "$GH_PR_DIR/edits" 2>/dev/null | wc -l) $(cat "$WORK/err.txt")"
check "…the run's title and body are what the PR ends with" $([ "$(cat "$GH_PR_DIR/title")" = 'Demo feature' ] && cmp -s "$WORK/pr-body.md" "$GH_PR_DIR/body" && echo 0 || echo 1) "$(cat "$GH_PR_DIR/body")"
eq "…and the success line says a re-apply was needed" "PR #57: title and body confirmed on three reads in a row, after 1 re-apply(ies) — something rewrote the PR after the edit" "$out"
pr_reset
out="$(GH_PR_REWRITE=always bash "$RPS" pr-attach 57 'Demo feature' "$WORK/pr-body.md" main 3 1 2>"$WORK/err.txt")"; rc=$?
check "a body rewritten after every edit is never reported as attached: exit 1 past the bound" $([ $rc -eq 1 ] && echo 0 || echo 1) "rc=$rc out=$out"
check "…with one line naming the PR, the reads, the re-applies and what differs" $(printf '%s\n' "$out" | grep -Eqx 'PR #57: NOT confirmed after [0-9]+s \([1-9] read\(s\), [1-9] re-apply\(ies\)\) — last read: body differs from what was set' && echo 0 || echo 1) "$out"
pr_reset
out="$(GH_PR_VIEW_SLEEP=1 bash "$RPS" pr-attach 57 'Demo feature' "$WORK/pr-body.md" main 3 1 2>"$WORK/err.txt")"; rc=$?
check "reads too slow to fit three in the bound are not a confirmation, and the line reports the matches, not an older read" $([ $rc -eq 1 ] && printf '%s\n' "$out" | grep -Eq '0 re-apply\(ies\)\) — last read: matched what was set, [12] read\(s\) in a row of the three required$' && echo 0 || echo 1) "rc=$rc out=$out"
pr_reset
out="$(GH_PR_VIEW_WARN=1 bash "$RPS" pr-attach 57 'Demo feature' "$WORK/pr-body.md" main 10 1 2>"$WORK/err.txt")"; rc=$?
check "a stderr line on a successful read is not taken for the title: confirmed with no re-apply" $([ $rc -eq 0 ] && [ "$out" = "PR #57: title and body confirmed on three reads in a row" ] && echo 0 || echo 1) "rc=$rc out=$out"
pr_reset
out="$(GH_PR_VIEW_FAIL=1 bash "$RPS" pr-attach 57 'Demo feature' "$WORK/pr-body.md" main 3 1 2>"$WORK/err.txt")"; rc=$?
check "a PR that cannot be read back is not confirmed either, and is not re-applied blind" $([ $rc -eq 1 ] && printf '%s' "$out" | grep -Fq 'last read: could not read the PR: HTTP 502: Bad Gateway' && [ "$(wc -l < "$GH_PR_DIR/edits" | tr -d ' ')" = 1 ] && echo 0 || echo 1) "rc=$rc out=$out"
pr_reset
out="$(GH_PR_EDIT_FAIL=1 bash "$RPS" pr-attach 57 'Demo feature' "$WORK/pr-body.md" main 3 1 2>"$WORK/err.txt")"; rc=$?
check "a failing edit fails at once with gh's error" $([ $rc -ne 0 ] && [ -z "$out" ] && [ "$(cat "$WORK/err.txt")" = 'rp.sh: pr-attach: could not edit PR #57: gh: Resource not accessible by integration (HTTP 403)' ] && echo 0 || echo 1) "rc=$rc out=$out $(cat "$WORK/err.txt")"
pr_reset
out="$(GH_PR_URL_FAIL=1 bash "$RPS" pr-attach 57 'Demo feature' "$WORK/pr-body.md" main 3 1 2>"$WORK/err.txt")"; rc=$?
check "a PR gh cannot find fails at once with gh's error, before any edit" $([ $rc -ne 0 ] && [ -z "$out" ] && grep -Fq 'pr-attach: could not find PR #57: GraphQL: Could not resolve to a PullRequest with the number of 57.' "$WORK/err.txt" && [ ! -e "$GH_PR_DIR/edits" ] && echo 0 || echo 1) "rc=$rc out=$out $(cat "$WORK/err.txt")"
refused=0
for u in https://github.com/o/r/issues/57 https://github.com/o/r/pull/570 https://github.com/o/r/extra/pull/57 "$(printf 'A new release of gh is available\nhttps://github.com/o/r/pull/57')"; do
  out="$(GH_PR_URL="$u" bash "$RPS" pr-attach 57 'Demo feature' "$WORK/pr-body.md" main 3 1 2>"$WORK/err.txt")"; rc=$?
  [ $rc -ne 0 ] && [ -z "$out" ] && grep -Fq "PR #57 has an unexpected URL '$(printf '%s' "$u" | sed -n 1p)" "$WORK/err.txt" && refused=$((refused + 1))
done
check "…and so does anything but that PR's own URL: an issue's, another PR's, a longer path, a second line" $([ "$refused" -eq 4 ] && [ ! -e "$GH_PR_DIR/edits" ] && echo 0 || echo 1) "refused=$refused of 4 $(cat "$WORK/err.txt")"
bash "$RPS" pr-attach abc 'T' "$WORK/pr-body.md" main 2>"$WORK/err.txt"; rc1=$?
bash "$RPS" pr-attach 57 'T' "$WORK/no-such-body.md" main 2>"$WORK/err2.txt"; rc2=$?
bash "$RPS" pr-attach 57 'T' "$WORK/pr-body.md" main 10 5 2>"$WORK/err3.txt"; rc3=$?
bash "$RPS" pr-attach 57 'T' "$WORK/pr-body.md" 2>"$WORK/err4.txt"; rc4=$?
check "pr-attach refuses a non-numeric PR, a missing body file, a timeout with no room for three reads, and a missing base" $([ $rc1 -ne 0 ] && grep -q 'not a PR number' "$WORK/err.txt" && [ $rc2 -ne 0 ] && grep -q 'no body file' "$WORK/err2.txt" && [ $rc3 -ne 0 ] && grep -q 'no room for three reads' "$WORK/err3.txt" && [ $rc4 -ne 0 ] && grep -q 'missing <base_branch>' "$WORK/err4.txt" && echo 0 || echo 1) "rc=$rc1 $rc2 $rc3 $rc4 $(cat "$WORK"/err*.txt)"
check "…before any edit reaches the PR" $([ ! -e "$GH_PR_DIR/edits" ] && echo 0 || echo 1) "$(cat "$GH_PR_DIR/edits" 2>/dev/null)"
check "pr-attach leaves no stderr scratch file behind" $(! ls "$SCRATCH"/.pr-attach-stderr.* >/dev/null 2>&1 && echo 0 || echo 1) "$(ls "$SCRATCH"/.pr-attach-stderr.* 2>/dev/null)"
check "no pr-attach above ran gh pr edit, which older gh versions fail on every time" $([ ! -e "$GH_PR_EDIT_CALLS" ] && echo 0 || echo 1) "$(cat "$GH_PR_EDIT_CALLS" 2>/dev/null | wc -l) call(s)"
# What a hand-off message tells a person to run has to work for them too: each printed command, with its
# placeholders filled, against the same stub.
n=0; set_ok=0
while IFS= read -r line; do
  n=$((n + 1)); pr_reset
  cmd="$(printf '%s' "$line" | sed "s|<number>|57|; s|\"<pr_title>\"|'Demo feature'|; s|\"\.\.\.\"|'Demo feature'|; s|<path>|'$WORK/pr-body.md'|")"
  out="$(eval "$cmd" 2>&1)" && [ "$out" = "https://github.com/o/r/pull/57" ] && [ "$(cat "$GH_PR_DIR/title")" = 'Demo feature' ] && cmp -s "$WORK/pr-body.md" "$GH_PR_DIR/body" && set_ok=$((set_ok + 1))
done <<HANDOFF
$(grep -E '^ +gh api -X PATCH ' "$SKILL/references/completion-templates.md")
HANDOFF
eq "each of completion-templates.md's three hand-off messages prints a REST command that sets the title and the body, and answers with the PR's link" "3 3" "$n $set_ok"
check "…and none prints gh pr edit" $(grep -Eq '^ +gh pr edit' "$SKILL/references/completion-templates.md" && echo 1 || echo 0) "$(grep -En '^ +gh pr edit' "$SKILL/references/completion-templates.md")"

echo "section"
out="$(bash "$RPS" section fix-cycles.md 'Corrective-pass budget')"
check "section reads a ### section to the next heading (the 2026-09-27 awk range returned nothing)" $([ "$(printf '%s\n' "$out" | head -1)" = '### Corrective-pass budget' ] && [ "$(printf '%s\n' "$out" | grep -c '^#')" = 1 ] && echo 0 || echo 1) "$(printf '%s\n' "$out" | grep '^#')"
out="$(bash "$RPS" section references/agent-operations.md 'Scoped Re-review Exceptions')"
check "section matches a heading by its name before ' (' and takes a references/ prefix (the grep hit the intro sentence)" $(printf '%s\n' "$out" | head -1 | grep -q '^## Scoped Re-review Exceptions (SKILL.md' && echo 0 || echo 1) "$(printf '%s\n' "$out" | head -2)"
# A synthetic skill directory: a fenced heading, a heading named before ' — ', a repeated name.
FS="$WORK/fs"; mkdir -p "$FS/references/briefs"; cp "$RP" "$FS/references/rp.sh"; cp "$SKILL"/references/briefs/*.md "$FS/references/briefs/"
cat > "$FS/references/t.md" <<'REF'
# T

The Alpha section below matters.

## Alpha (see below)

alpha body

### Alpha sub 

sub body

```md
## Not a heading
```

## Beta — second

beta body

## Beta — again

more beta

# Appendix

appendix body
REF
bash "$RP" init "$FS" "$WORK/scf" "$WORK/markers.md" >/dev/null 2>&1
F="$WORK/scf/rp.sh"
eq "section runs to the next same-or-higher heading, past its subsections and a fenced '##' line" '## Alpha (see below)

alpha body

### Alpha sub 

sub body

```md
## Not a heading
```' "$(bash "$F" section t.md Alpha)"
eq "section prints every heading with that name, in order, and stops at an H1" $'## Beta — second\n\nbeta body\n\n## Beta — again\n\nmore beta' "$(bash "$F" section t.md Beta)"
eq "section matches the full heading text too, trailing space trimmed (review 3 F5)" $'### Alpha sub \n\nsub body\n\n```md\n## Not a heading\n```' "$(bash "$F" section t.md 'Alpha sub')"
bash "$F" section t.md 'Not a heading' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "section ignores a heading inside a fence and lists the real ones on a miss" $([ $rc -ne 0 ] && grep -q '## Beta — second' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$F" section nope.md Alpha 2>"$WORK/err.txt"; rc=$?
check "section on a missing reference fails" $([ $rc -ne 0 ] && grep -q 'no references/nope.md' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"

echo "sync / drift / pull (stubbed gh)"
grep -v 'gh-sub-issue' .agents/plans/demo-plan.md > "$GH_BODY_FILE"
eq "drift: identical modulo footer" "identical" "$(bash "$RPS" drift)"
sed 's/^- \[x\] \(.*already done\)/- [ ] \1/' "$GH_BODY_FILE" > "$WORK/t" && mv "$WORK/t" "$GH_BODY_FILE"
eq "drift: local ahead by ticks only" "local-ahead 1" "$(bash "$RPS" drift)"
sed 's/^- \[ \] `renderBoard`/- [x] `renderBoard`/; s/^- \[ \] Remove the flag/- [x] Remove the flag/' "$GH_BODY_FILE" > "$WORK/t" && mv "$WORK/t" "$GH_BODY_FILE"
eq "drift: gh ahead" "gh-ahead 1" "$(bash "$RPS" drift)"
bash "$RPS" pull
check "pull took the GH body and kept the footer" $(grep -q '^- \[x\] `renderBoard`' .agents/plans/demo-plan.md && tail -1 .agents/plans/demo-plan.md | grep -q 'gh-sub-issue: 42' && echo 0 || echo 1) "$(tail -3 .agents/plans/demo-plan.md)"
eq "pull leaves exactly one footer" "1" "$(grep -c 'gh-sub-issue' .agents/plans/demo-plan.md)"
eq "…and now drift is identical" "identical" "$(bash "$RPS" drift)"
echo 'extra prose' >> "$GH_BODY_FILE"
eq "drift: non-checkbox difference" "differ" "$(bash "$RPS" drift)"
out="$(bash "$RPS" sync)"; rc=$?
check "sync pushes the plan" $([ $rc -eq 0 ] && [ "$out" = "synced #42" ] && cmp -s .agents/plans/demo-plan.md "$GH_BODY_FILE" && echo 0 || echo 1) "$out"
GH_FAIL=1 bash "$RPS" sync 2>"$WORK/err.txt"; rc=$?
check "sync fails loudly after retries" $([ $rc -ne 0 ] && grep -q 'failed after 4 attempts: boom' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
out="$(bash "$RPS" amend --text 'no migrations' 'no migrations (accepted as written — none needed at HEAD)' 2>"$WORK/err.txt")"; rc=$?
check "amend chains sync in GH mode" $([ $rc -eq 0 ] && [ "$out" = "synced #42" ] && grep -q 'none needed at HEAD' "$GH_BODY_FILE" && echo 0 || echo 1) "out=$out $(cat "$WORK/err.txt")"
out="$(bash "$RPS" add-criterion 2 'Human confirms the banner (added mid-run — ops asked)' 2>"$WORK/err.txt")"; rc=$?
check "add-criterion chains sync in GH mode" $([ $rc -eq 0 ] && printf '%s\n' "$out" | grep -q '^synced #42$' && grep -q 'ops asked' "$GH_BODY_FILE" && echo 0 || echo 1) "out=$out $(cat "$WORK/err.txt")"
GH_FAIL=1 bash "$RPS" amend 2 1 '`renderBoard` includes the strip and the legend (amended after commit — legend landed)' >/dev/null 2>"$WORK/err.txt"; rc=$?
check "amend exits 1 when the chained sync fails, with the local edit and re-extract already done" $([ $rc -ne 0 ] && grep -q 'failed after 4 attempts' "$WORK/err.txt" && grep -q 'legend landed' .agents/plans/demo-plan.md && grep -q 'legend landed' "$SCRATCH/phase-2-spec.md" && ! grep -q 'legend landed' "$GH_BODY_FILE" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
# A1/B5: CRLF bodies compare equal and pull never writes CR into the plan or the specs.
grep -v 'gh-sub-issue' .agents/plans/demo-plan.md | sed 's/$/\r/' > "$GH_BODY_FILE"
eq "drift: CRLF body vs LF local is identical" "identical" "$(bash "$RPS" drift)"
printf 'trailing\r\n' >> "$GH_BODY_FILE"
eq "drift: a real content difference under CRLF is differ" "differ" "$(bash "$RPS" drift)"
bash "$RPS" pull
check "pull strips CR from the plan and specs" $(! grep -q $'\r' .agents/plans/demo-plan.md && ! cat "$SCRATCH"/phase-*-spec.md | grep -q $'\r' && tail -1 .agents/plans/demo-plan.md | grep -q 'gh-sub-issue: 42' && echo 0 || echo 1) "$(tail -3 .agents/plans/demo-plan.md | cat -v)"
sed -i.bak "s/^ISSUE=.*/ISSUE=''/" "$SCRATCH/run.env"
eq "sync is a no-op local-only" "local-only run: nothing to sync" "$(bash "$RPS" sync)"

echo "errors"
( cd "$WORK" && mkdir -p e && cp "$RP" e/rp.sh && bash e/rp.sh phases 2>"$WORK/err.txt" ); rc=$?
check "commands without run.env fail with guidance" $([ $rc -ne 0 ] && grep -q 'run.env missing' "$WORK/err.txt" && echo 0 || echo 1) ""
printf '# Plan: X\n\nno phases here\n' > "$WORK/nophase.md"
bash "$RP" init "$SKILL" "$WORK/sc2" "$WORK/nophase.md" 2>"$WORK/err.txt"; rc=$?
check "init fails on a plan with no phases" $([ $rc -ne 0 ] && grep -q 'no phases found' "$WORK/err.txt" && echo 0 || echo 1) "$(cat "$WORK/err.txt")"
bash "$RP" init "$SKILL" "$WORK/sc3" "$WORK/nophase.md" abc 2>"$WORK/err.txt"; rc=$?
check "init rejects a non-numeric issue" $([ $rc -ne 0 ] && grep -q 'bare number' "$WORK/err.txt" && echo 0 || echo 1) ""
bash "$RPS" bogus 2>"$WORK/err.txt"; rc=$?
check "unknown command fails" $([ $rc -ne 0 ] && echo 0 || echo 1) ""
check "help prints the command list" $(bash "$RPS" help | grep -q 'review-path <n>' && bash "$RPS" help | grep -q 'evidence <path>' && bash "$RPS" help | grep -q 'wait <command>' && bash "$RPS" help | grep -q 'pr-conventions <declared|silent>' && bash "$RPS" help | grep -q 'record-lines <base_branch>' && bash "$RPS" help | grep -q 'pr-attach <number>' && bash "$RPS" help | grep -q 'amend <n> <k>' && bash "$RPS" help | grep -q 'add-criterion <n>' && bash "$RPS" help | grep -q 'ledger-fill <phase>' && bash "$RPS" help | grep -q 'section <file> <heading>' && bash "$RPS" help | grep -q 'strip-fences <path>' && bash "$RPS" help | grep -q '^  markers' && bash "$RPS" help | grep -q '^  summary-inputs' && bash "$RPS" help | grep -q '^  commit <n>' && bash "$RPS" help | grep -q '^  anchor <fragment>' && echo 0 || echo 1) ""

printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
