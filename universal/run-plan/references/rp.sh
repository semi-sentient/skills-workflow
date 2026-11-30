#!/usr/bin/env bash
# rp.sh — run-plan's per-run helper. `init` copies it verbatim into <scratch_dir>;
# every later call is `bash <scratch_dir>/rp.sh <command> …`. The orchestrator never
# edits this file: the copy under the skill's references/ is the source.
#
# Commands (paths are relative to the run's scratch directory unless stated):
#   init <skill_dir> <scratch_dir> <plan_file> [issue]
#                    copy this script and the brief templates into <scratch_dir>, write
#                    run.env, create the ledger header, extract plan-index.md and the
#                    phase-<n>-spec.md files, print the phase summary
#   extract          rewrite plan-index.md and phase-<n>-spec.md from the plan file
#   phases           one phase id per line (1, 2, 6A, …)
#   criteria <n>     the labelled criteria of phase <n>
#   tick <n> <k>…    check criteria C<k> of phase <n> in the plan file, then re-extract
#   untick <n> <k>…  uncheck criteria C<k> of phase <n>, then re-extract
#   amend <n> <k> <text>
#                    replace the text of criterion C<k> of phase <n> with <text> (the
#                    checkbox is kept as it is — pass the text only), then re-extract
#                    and, in GH mode, sync; <text> may be @file
#   amend --text <old> <new>
#                    replace prose outside a criterion: <old> must occur exactly once in
#                    the plan file (literal, may span lines; quote more context on a
#                    miss); values may be @file; then re-extract and, in GH mode, sync
#   add-criterion <n> <text>
#                    append an unticked criterion at the end of phase <n>'s list (labels
#                    of existing criteria stay stable), print its label, then re-extract
#                    and, in GH mode, sync; <text> may be @file
#   ledger <phase> <mode> <tokens> <tool_uses> <duration_ms> [group] [note]
#                    append one usage row to ledger.md; [group] is letters then a number
#                    (R1) — pass '' for none before a note
#   ledger-fill <phase> <mode> <tokens> <tool_uses> <duration_ms> [note]
#                    fill the latest row of that phase and mode (and note, when given)
#                    still holding an n/a figure — usage the host delivered after the
#                    hand-back; refuses when such rows carry different notes and none was
#                    given; group and note are kept; a miss lists that mode's rows (a
#                    filled row is final)
#   phase-cost <n>   `| Research | Code | Review | Total | Active time |` cells for phase <n>;
#                    warns when the phase has more review evidence files than Review rows,
#                    and when two or more `setup` rows carry no Parallel group
#   totals [<phase>=<status> …]
#                    the Step 5 completion table from ledger.md: one row per sub-agent
#                    grouped by phase in ledger order, a subtotal line per phase carrying
#                    the <status> passed for it (the tracker's Status cell, flags
#                    included), and a Totals row; Active time counts each Parallel
#                    group at its max, with the Σ as an aside
#   carry <phase> <text>
#                    append one carried finding (`- Phase <phase>: <text>`) to
#                    carried-findings.md, skipping a line already there (a `NEEDS-RUNTIME
#                    C<k> …` line: one for that phase and label); <text> may be @file;
#                    summary-inputs prints the file at Step 5
#   markers          every amendment marker in the plan file, one per line: a criterion
#                    by its label (`phase <n> C<k>: <text>`), prose by its phase or
#                    `plan`; prints `no amendment markers` when there are none
#   summary-inputs [<phase>=<status> …]
#                    the Step 5 PR body's inputs, pasted whole only when no PR body is
#                    submitted: the totals table (same arguments), the markers, the
#                    NEEDS-RUNTIME lines of carried-findings.md, then its other lines;
#                    `none` for an empty section
#   section <file> <heading>
#                    print one section of references/<file>: from the `##`/`###` heading
#                    whose text, or whose name before ` — ` / ` (`, is <heading>, to the
#                    next heading of the same or a higher level (every match, in order)
#   strip-fences <path>
#                    remove a wrapping fence from <path> in place: fence lines before the first
#                    content line, and as many after the last; inner fences stay
#   commit <n>       the fast-path phase commit: strip-fences on phase-<n>-commit-msg.md,
#                    git commit -F it, the hook's output to commit-<n>.log (prints the
#                    new commit and the log's path), then cleanup <n>; on a
#                    rejection prints the log's tail, keeps the file, exits git's status;
#                    refuses when the file is absent (the fallback applies)
#   anchor <fragment> [<after>]
#                    every plan line containing <fragment> (literal), each under a
#                    `--- phase <id>, line <L>` header with the <after> lines below it,
#                    verbatim, then the match count: copy amend --text's <old> from here
#   stage            git add -A from the repo root, excluding every keep-dirty path in
#                    tree-state.md (each exclusion is its own literal pathspec)
#   delta            names-only unstaged + untracked delta since the last staging, minus
#                    the plan file and keep-dirty paths, one path per line
#   baselines        for each delta path, save its index content to baseline-<flattened
#                    path>; prints "<path><TAB>baseline-…", "<path><TAB>new", or
#                    "<path><TAB>deleted"; warns and saves nothing when there is no delta
#   review-path <n>  print the next evidence path for phase <n> (highest suffix + 1,
#                    rm -f'd first so a stale file can never satisfy the existence check)
#   evidence <path> <findings>
#                    exit 0 when the evidence file exists, holds at least one C<k> row,
#                    and names at least <findings> F<k> findings; exit 1 otherwise; a pass
#                    writes <path>.rp-ok, which `stage` requires of every phase's latest
#                    in-run evidence file
#   sync             push the plan file to the GH issue body, 4 attempts with backoff;
#                    exit 1 on persistent failure; a no-op on a local-only run
#   drift            compare the GH body with the local plan (footer lines and CR ignored):
#                    identical | local-ahead <k> | gh-ahead <k> | differ; the fetched
#                    body is left in gh-body.md
#   pull             overwrite the local plan with gh-body.md, keeping the local footer
#   cleanup <n>      rm phase-<n>-commit-msg.md and every baseline-* file
#   brief <template> <out> KEY=VALUE|KEY=@file …
#                    fill briefs/<template> into <out>; every {{KEY}} the template names
#                    must be supplied (a value starting with a literal @ is written @@);
#                    warns when a DELTAS or SANCTIONED line restates a standing hazard
#   pr-conventions <declared|silent> <title> [<record-label>…]
#                    record what Step 1d resolved about the PR in pr-conventions.md: how
#                    it opens, its title, and the label of each record line the repo's
#                    instructions require in the PR description (`Plan reviewed:`);
#                    mode and title are replaced, labels accumulate across calls (a sole
#                    `none` is no label); prints the record, and on a GH-backed run the
#                    lookup it owes while the repo has nested instruction files nobody
#                    has asked about
#   pr-conventions --nested [<record-label>…]
#                    record that lookup's answer: its labels, or none
#   pr-conventions [title]
#                    print the record, or its title alone
#   record-lines <base_branch>
#                    the PR body's Records section: every commit-body line that starts
#                    with a recorded label, joined with its wrapped lines, as
#                    `- <line> (<short sha>)` in commit order, from the non-merge commits
#                    on HEAD that origin/<base_branch> does not hold (the local
#                    <base_branch> where origin has none);
#                    `none` when no label is recorded or no line matches; repeats a
#                    lookup still owed on stderr
#   pr-attach <number> <title> <body_file> <base_branch> [timeout_s] [interval_s]
#                    Step 5d's attach to a PR that already exists: set the title, body
#                    and base (a REST call, at the repository and host in the PR's own
#                    URL), then re-read title and body every interval_s
#                    (default 5); a read that differs from what was set (CR and outer
#                    blank space ignored) re-applies the edit; exit 0 once three reads
#                    in a row match, exit 1 naming what differs when timeout_s
#                    (default 60) passes first
#   wait <command> <expected> <timeout_s> [interval_s]
#                    one bounded poll: run <command> (bash -c) every interval_s (default
#                    30) until an output line matches <expected> as an anchored extended
#                    regex — name every terminal state, e.g. 'succeeded|failed' — or
#                    timeout_s passes; exit 0 printing the matching line bare (so
#                    `x=$(rp.sh wait …)` captures it), exit 1 printing a timeout line
#                    that names the last state; never the intermediate ones
#   help             this text
#
# Plan shape: phases are `## Phase <id>` or `## Part <id>` H2 headings (id = digits plus
# an optional letter); criteria are the `- [ ]` / `- [x]` lines under a phase's
# `### Acceptance criteria` heading. Portability: bash 3.2+, BSD or GNU awk/sed/grep,
# git; gh for sync/drift and the pull request commands.

set -eu

die() { printf 'rp.sh: %s\n' "$*" >&2; exit 1; }
warn() { printf 'rp.sh: warning: %s\n' "$*" >&2; }

SELF="$(cd "$(dirname "$0")" && pwd -P)/$(basename "$0")"
SCRATCH="$(dirname "$SELF")"
SEP="$(printf '\001')"   # field separator for the annotated stream — a TAB can occur in plan text
NL="$(printf '\nx')"; NL="${NL%x}"

load_env() {
  [ -f "$SCRATCH/run.env" ] || die "run.env missing in $SCRATCH — run: bash <skill_dir>/references/rp.sh init …"
  # shellcheck disable=SC1090
  . "$SCRATCH/run.env"
  : "${PLAN_FILE:?run.env has no PLAN_FILE}"
  [ -f "$PLAN_FILE" ] || die "plan file not found: $PLAN_FILE"
}

sq() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }

# Write stdin over the plan file through its symlink, if it is one.
write_plan() { cat > "$PLAN_FILE.rp-tmp" && cat "$PLAN_FILE.rp-tmp" > "$PLAN_FILE" && rm -f "$PLAN_FILE.rp-tmp"; }

# ------------------------------------------------------------------ plan parsing

AWK_PHASE_LIB='
function is_phase(line) { return line ~ /^## (Phase|Part) [0-9]+[A-Za-z]?([^A-Za-z0-9]|$)/ }
function phase_id(line,   s) { s = line; sub(/^## (Phase|Part) /, "", s); sub(/[^A-Za-z0-9].*$/, "", s); return s }
function is_footer(line) { return line ~ /^<!-- gh-(sub-)?issue: [0-9]+ -->[[:space:]]*$/ }
function is_criterion(line) { return line ~ /^- \[[ xX]\] / }
function is_nested_box(line) { return line ~ /^[[:space:]]+- \[[ xX]\] / }
function is_continuation(line) { return line ~ /^[[:space:]]+[^[:space:]]/ && line !~ /^[[:space:]]+- \[/ }
function is_ac_heading(line) { return tolower(line) ~ /^### acceptance criteria/ }
function is_fence(line) { return line ~ /^[[:space:]]*(```|~~~)/ }
function crit_text(line,   s) { s = line; sub(/^- \[[ xX]\] /, "", s); return s }
function crit_mark(line) { return substr(line, 1, 5) }
function is_human(text,   s) { s = text; gsub(/^[*`_ ]+/, "", s); return tolower(s) ~ /^human / }
'

# Emits one record per plan line: "<phase-id>␁<kind>␁<k>␁<line>" (␁ = \001), kind in
# heading | ac-heading | crit | cont | body | footer; k = criterion number for
# crit/cont, else 0; phase-id "-" outside any phase. A trailing CR is dropped from
# every line. Two passes over the file: the first learns which phases carry an
# Acceptance-criteria heading. Lines inside a fenced code block are body.
annotate() {
  awk -v warn="${1:-0}" -v SEP="$SEP" "$AWK_PHASE_LIB"'
  { sub(/\r$/, "") }
  FNR == NR {
    if (is_fence($0)) { fence1 = !fence1; next }
    if (fence1) next
    if (is_phase($0)) p = phase_id($0)
    else if ($0 ~ /^## / || is_footer($0)) p = ""
    else if (p != "" && is_ac_heading($0)) hasac[p] = 1
    next
  }
  FNR == 1 { pid = "-"; k = 0; inac = 0; last = "body"; fence = 0 }
  {
    line = $0; kind = "body"
    if (is_fence(line)) { fence = !fence }
    else if (fence) kind = "body"
    else if (is_footer(line)) { pid = "-"; inac = 0; kind = "footer" }
    else if (is_phase(line)) { pid = phase_id(line); k = 0; inac = 0; kind = "heading" }
    else if (pid == "-") kind = "body"
    else if (line ~ /^## /) { pid = "-"; inac = 0 }
    else if (is_ac_heading(line)) { inac = 1; kind = "ac-heading" }
    else if (line ~ /^### /) inac = 0
    else if (is_criterion(line) && (inac || !hasac[pid])) { k++; kind = "crit" }
    else if (is_criterion(line) && warn) printf "rp.sh: warning: phase %s has a checkbox line outside its Acceptance criteria section; it is not a criterion: %s\n", pid, substr(line, 1, 60) > "/dev/stderr"
    else if (inac && is_nested_box(line) && warn) { printf "rp.sh: warning: phase %s has a nested checkbox under a criterion; it is not labelled and cannot be ticked: %s\n", pid, substr(line, 1, 60) > "/dev/stderr"; if (k > 0 && (last == "crit" || last == "cont")) kind = "cont" }
    else if (k > 0 && is_continuation(line) && (last == "crit" || last == "cont")) kind = "cont"
    print pid SEP kind SEP ((kind == "crit" || kind == "cont") ? k : 0) SEP line
    last = kind
  }' "$PLAN_FILE" "$PLAN_FILE"
}

# Drop trailing blank / `---` lines from stdin.
trim_tail() { awk '{ sub(/\r$/, ""); buf[++n] = $0 } END { while (n > 0 && (buf[n] == "" || buf[n] == "---")) n--; for (i = 1; i <= n; i++) print buf[i] }'; }

extract() {
  load_env
  local tsv="$SCRATCH/.annotated.tsv"
  annotate "${1:-0}" > "$tsv"
  local ids
  ids="$(awk -F"$SEP" '$2 == "heading" { print $1 }' "$tsv")"
  [ -n "$ids" ] || { rm -f "$tsv"; die "no phases found in $PLAN_FILE — phases must be H2 headings of the form '## Phase 3:', '## Phase 6A:', or '## Part 2 —' (digits plus an optional letter); rename the plan's phase headings, or ask the user to"; }
  if printf '%s\n' "$ids" | sort | uniq -d | grep -q .; then
    rm -f "$tsv"; die "duplicate phase ids in $PLAN_FILE: $(printf '%s\n' "$ids" | sort | uniq -d | tr '\n' ' ')"
  fi

  rm -f "$SCRATCH"/phase-*-spec.md
  local stamp id
  stamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  for id in $ids; do
    awk -F"$SEP" -v id="$id" -v plan="$PLAN_FILE" -v stamp="$stamp" "$AWK_PHASE_LIB"'
      $1 != id { next }
      $2 == "heading" {
        print "<!-- Extracted by run-plan (rp.sh) from " plan " at " stamp ". The (C<k>) labels on the criteria exist for the return contract; every other character is the plan'"'"'s own text. Cross-phase decisions: read `## Architectural decisions` in the plan file. -->"
        print ""; print $4; next
      }
      $2 == "crit" { print crit_mark($4) " (C" $3 ") " crit_text($4); next }
      { print $4 }
    ' "$tsv" | trim_tail > "$SCRATCH/phase-$id-spec.md"
  done

  {
    awk -F"$SEP" '
      $1 == "-" && $2 == "body" && $4 ~ /^# / && !h1 { print $4; h1 = 1; next }
      $1 == "-" && $2 == "body" && $4 ~ /^> Source PRD:/ { print $4 }
    ' "$tsv"
    awk -F"$SEP" -v plan="$PLAN_FILE" '
      $2 == "heading" { phases++ }
      $2 == "crit" { crit++; if ($4 ~ /^- \[[xX]\]/) done++ }
      END { printf "\nPlan file: %s · Phases: %d · Criteria: %d (%d checked)\n\n", plan, phases, crit, done }
    ' "$tsv"
    awk -F"$SEP" '
      $1 == "-" && $2 == "body" && $4 ~ /^## Architectural decisions/ { on = 1; print $4; next }
      on && $4 ~ /^## / { on = 0 }
      on && $2 == "body" && $4 != "---" { print $4 }
    ' "$tsv" | trim_tail
    printf '\n## Phases\n'
    awk -F"$SEP" "$AWK_PHASE_LIB"'
      function flush() {
        if (pid == "") return
        printf "\n### %s — %d criteria (%d checked) — spec: phase-%s-spec.md\n", heading, n, done, pid
        if (risk != "") print risk
        if (human != "") print "Human-form criteria: " human
        if (literal) print "Human-gate literal: " (confirmed ? "confirmed" : "UNRESOLVED — ask which non-Human criteria are human-form (SKILL.md Step 3 batch)")
        for (i = 1; i <= m; i++) print lines[i]
      }
      $2 == "heading" { flush(); pid = $1; heading = $4; sub(/^## /, "", heading); n = 0; done = 0; m = 0; risk = ""; human = ""; literal = 0; confirmed = 0; next }
      pid == "" || $1 != pid { next }
      {
        low = tolower($4)
        if (low ~ /known risk|human gate|not agent-completable/) literal = 1
        if (low ~ /\(human-form set confirmed\)/) confirmed = 1
      }
      $2 == "body" && $4 ~ /^\*\*Known risk\*\*/ { risk = $4 }
      $2 == "crit" {
        n++; if ($4 ~ /^- \[[xX]\]/) done++
        t = crit_text($4)
        if (is_human(t)) human = human (human == "" ? "" : " ") "C" $3
        lines[++m] = crit_mark($4) " (C" $3 ") " t; next
      }
      $2 == "cont" { lines[++m] = $4 }
      END { flush() }
    ' "$tsv"
  } > "$SCRATCH/plan-index.md"
  if [ "${1:-0}" = 1 ] && ! grep -q '^## Architectural decisions' "$SCRATCH/plan-index.md"; then
    warn "the plan has no '## Architectural decisions' heading; plan-index.md carries no cross-phase decisions — ask the user which section holds them, or whether there are none"
  fi
  rm -f "$tsv"
}

assert_phase() {
  local id="$1"
  annotate | awk -F"$SEP" -v id="$id" '$2 == "heading" && $1 == id { f = 1 } END { exit !f }' || die "no phase '$id' in $PLAN_FILE (have: $(annotate | awk -F"$SEP" '$2 == "heading" { printf "%s ", $1 }'))"
}

cmd_phases() { load_env; annotate | awk -F"$SEP" '$2 == "heading" { print $1 }'; }

cmd_criteria() {
  load_env
  local id="${1:?usage: rp.sh criteria <n>}"
  assert_phase "$id"
  annotate | awk -F"$SEP" -v id="$id" "$AWK_PHASE_LIB"'
    $1 == id && $2 == "crit" { print crit_mark($4) " (C" $3 ") " crit_text($4) }
    $1 == id && $2 == "cont" { print $4 }'
}

set_tick() {
  load_env
  local state="$1"; shift
  local id="${1:?usage: rp.sh tick|untick <n> <k>…}"; shift
  [ $# -gt 0 ] || die "tick/untick: name at least one criterion number"
  local k; for k in "$@"; do case "$k" in ''|*[!0-9]*) die "tick/untick: '$k' is not a criterion number (pass 3, not C3)" ;; esac; done
  assert_phase "$id"
  local want=" $* "
  annotate | awk -F"$SEP" -v id="$id" -v want="$want" -v state="$state" '
    {
      line = $4
      if ($1 == id && $2 == "crit" && index(want, " " $3 " ")) {
        hit[$3] = 1
        if (state == "x") sub(/^- \[ \]/, "- [x]", line); else sub(/^- \[[xX]\]/, "- [ ]", line)
      }
      print line
    }
    END {
      n = split(want, w, " ")
      for (i = 1; i <= n; i++) if (w[i] != "" && !hit[w[i]]) { printf "rp.sh: phase %s has no criterion C%s\n", id, w[i] > "/dev/stderr"; bad = 1 }
      exit bad
    }
  ' > "$PLAN_FILE.rp-tick" || { rm -f "$PLAN_FILE.rp-tick"; exit 1; }
  write_plan < "$PLAN_FILE.rp-tick"; rm -f "$PLAN_FILE.rp-tick"
  extract
}

# A KEY=@file convention shared with `brief`: @path reads the value from a file, @@
# is a literal at-sign.
arg_val() {
  case "$1" in
    @@*) printf '%s' "${1#@}" ;;
    @*) [ -f "${1#@}" ] || die "no file ${1#@}"; cat "${1#@}" ;;
    *) printf '%s' "$1" ;;
  esac
}

# After any plan-text change: the spec files must match, and in GH mode the issue body
# too (sync's failure exit is the orchestrator's escalation signal; the local edit and
# the re-extract have already happened).
after_amend() { extract; [ -z "${ISSUE:-}" ] || cmd_sync; }

# The two failure modes every hand edit in production hit: anchoring on a `(C<k>)`
# label (they exist only in the index and spec files) and anchoring on `- [ ]` (misses a
# ticked criterion). Resolving the label through the annotated stream avoids both.
cmd_amend() {
  load_env
  if [ "${1:-}" = --text ]; then
    shift
    local old new; old="$(arg_val "${1:?usage: rp.sh amend --text <old> <new>}")"; new="$(arg_val "${2:?amend --text: missing <new>}")"
    [ -n "$old" ] || die "amend --text: <old> is empty"
    case "$old" in *'- ['*) die "amend --text: a checkbox line is a criterion — use rp.sh amend <n> <k> for its text, tick/untick for its state" ;; esac
    case "$new" in *'- ['*) die "amend --text: a checkbox line is a criterion — use rp.sh amend <n> <k> for its text, tick/untick for its state" ;; esac
    # CR-stripped, as every other plan rewrite leaves it: `anchor` prints lines without their CR.
    local s; s="$(tr -d '\r' < "$PLAN_FILE"; printf x)"; s="${s%x}"   # keep trailing newlines exactly
    local head="${s%%"$old"*}"
    [ "$head" != "$s" ] || die "amend --text: anchor not found in $PLAN_FILE — quote the plan's own text exactly"
    local tail="${s#*"$old"}"
    case "$tail" in *"$old"*) die "amend --text: anchor matches more than once in $PLAN_FILE — quote more context so it is unique" ;; esac
    printf '%s' "$head$new$tail" | write_plan
  else
    local id="${1:?usage: rp.sh amend <n> <k> <text> | amend --text <old> <new>}" k="${2:?amend: missing <k>}" new
    new="$(arg_val "${3:?amend: missing <text>}")"
    case "$k" in ''|*[!0-9]*) die "amend: '$k' is not a criterion number (pass 3, not C3)" ;; esac
    case "$new" in '- ['*) die "amend: pass the criterion text only — the checkbox is preserved, never rewritten" ;; esac
    case "$new" in *"$NL"*) die "amend: pass the criterion as one line — an unindented second line would leave the criterion" ;; esac
    [ -n "$new" ] || die "amend: <text> is empty"
    assert_phase "$id"
    annotate | NEW="$new" awk -F"$SEP" -v id="$id" -v k="$k" "$AWK_PHASE_LIB"'
      $1 == id && $3 == k && $2 == "crit" { hit = 1; print crit_mark($4) " " ENVIRON["NEW"]; next }
      $1 == id && $3 == k && $2 == "cont" { next }   # the new text replaces the wrapped lines too
      { print $4 }
      END { if (!hit) { printf "rp.sh: phase %s has no criterion C%s\n", id, k > "/dev/stderr"; exit 1 } }
    ' > "$PLAN_FILE.rp-amend" || { rm -f "$PLAN_FILE.rp-amend"; exit 1; }
    write_plan < "$PLAN_FILE.rp-amend"; rm -f "$PLAN_FILE.rp-amend"
  fi
  after_amend
}

# Appending keeps every existing label stable — a criterion inserted mid-list would
# renumber ticked criteria under the verdicts and evidence files that cite them.
cmd_add_criterion() {
  load_env
  local id="${1:?usage: rp.sh add-criterion <n> <text>}" text
  text="$(arg_val "${2:?add-criterion: missing <text>}")"
  case "$text" in '- ['*) die "add-criterion: pass the criterion text only — the checkbox is written for you" ;; esac
  case "$text" in *"$NL"*) die "add-criterion: pass the criterion as one line" ;; esac
  [ -n "$text" ] || die "add-criterion: <text> is empty"
  assert_phase "$id"
  local tsv="$SCRATCH/.annotated.tsv" n
  annotate > "$tsv"
  # Insert after the phase's last criterion line (or its last wrapped line); with no
  # criteria, right after its Acceptance-criteria heading. Two passes over the stream.
  n="$(awk -F"$SEP" -v id="$id" '$1 == id && $2 == "crit" { n = $3 } END { print n + 1 }' "$tsv")"
  NEW="$text" awk -F"$SEP" -v id="$id" '
    function emit() { print "- [ ] " ENVIRON["NEW"]; done = 1 }
    FNR == NR { if ($1 == id && ($2 == "crit" || $2 == "cont")) last = FNR; if ($1 == id && $2 == "ac-heading") ac = FNR; next }
    { print $4 }
    FNR == last && !done { emit() }
    FNR == ac && !last && !done { print ""; emit() }
    END { if (!done) { printf "rp.sh: phase %s has no criteria and no Acceptance criteria heading — add one to the plan first\n", id > "/dev/stderr"; exit 1 } }
  ' "$tsv" "$tsv" > "$PLAN_FILE.rp-add" || { rm -f "$PLAN_FILE.rp-add" "$tsv"; exit 1; }
  rm -f "$tsv"
  write_plan < "$PLAN_FILE.rp-add"; rm -f "$PLAN_FILE.rp-add"
  echo "phase $id: added C$n"
  after_amend
}

# ---------------------------------------------------------------------- ledger

LEDGER_HEADER='| Phase | Mode | Tokens | Tool uses | duration_ms | Parallel group | Note |
| ----- | ---- | -----: | --------: | ----------: | -------------- | ---- |'

ensure_ledger() { [ -f "$SCRATCH/ledger.md" ] || printf '%s\n' "$LEDGER_HEADER" > "$SCRATCH/ledger.md"; }

# A budget note passed as the sixth argument lands in the group column, where ledger-fill's
# note selector cannot find it (2026-10-17 run: `ledger 8 Code n/a n/a n/a 'corrective 1/2'`).
cmd_ledger() {
  [ $# -ge 5 ] || die "usage: rp.sh ledger <phase> <mode> <tokens> <tool_uses> <duration_ms> [group] [note]"
  if [ -n "${6:-}" ]; then
    case "$6" in *[!A-Za-z0-9]*|*[!0-9]|[!A-Za-z]*)
      [ $# -eq 6 ] || die "ledger: \"$6\" is not a group label (letters then a number, such as R1); a row takes one note, as the seventh argument"
      die "ledger: \"$6\" is not a group label (letters then a number, such as R1) — a note is the seventh argument: rp.sh ledger $1 $2 $3 $4 $5 '' $(sq "$6")" ;;
    esac
  fi
  ensure_ledger
  printf '| %s | %s | %s | %s | %s | %s | %s |\n' "$1" "$2" "$3" "$4" "$5" "${6:-}" "${7:-}" >> "$SCRATCH/ledger.md"
}

# The host can hand a sub-agent back before its usage arrives. The row goes in at the
# return with n/a figures and is filled here — three live runs patched it with sed instead.
# A row can stay n/a for good (an inline lookup reports no usage), and one batch's rows share
# phase and mode, so the note tells them apart: without one, differing notes are a refusal.
# A miss lists the phase's rows of that mode: told to append a row instead, a run that had
# already filled (or mis-slotted) one would double-count it, and the 2026-10-17 run patched
# ledger.md with perl rather than do that.
cmd_ledger_fill() {
  [ $# -eq 5 ] || [ $# -eq 6 ] || die "usage: rp.sh ledger-fill <phase> <mode> <tokens> <tool_uses> <duration_ms> [note]"
  ensure_ledger
  local row
  # Text goes in through ENVIRON: awk -v expands backslash escapes, so a note holding `\b` never matched its row.
  row="$(PH="$1" MODE="$2" SEL="${6:-}" awk -F'|' -v has="$(( $# == 6 ))" 'function trim(s) { gsub(/^[[:space:]]+|[[:space:]]+$/, "", s); return s }
    BEGIN { ph = ENVIRON["PH"]; mode = ENVIRON["MODE"]; sel = ENVIRON["SEL"] }
    NR > 2 && trim($2) == ph && trim($3) == mode {
      rows = rows sprintf("\n    row %d: %s | %s | %s | group \"%s\" | note \"%s\"", NR - 2, trim($4), trim($5), trim($6), trim($7), trim($8))
    }
    NR > 2 && trim($2) == ph && trim($3) == mode && (trim($4) == "n/a" || trim($5) == "n/a" || trim($6) == "n/a") && (!has || trim($8) == sel) {
      n = NR; if (c++ && trim($8) != note) mixed = 1; note = trim($8); notes = notes "\n    \"" note "\""
    }
    END { if (mixed) { printf "rp.sh: ledger-fill: phase %s has %s rows with n/a figures under different notes — pass the row'"'"'s note as the sixth argument:%s\n", ph, mode, notes > "/dev/stderr"; print -1; exit }
      if (!n && rows != "") { printf "rp.sh: ledger-fill: no %s row of phase %s%s holds an n/a figure; its %s rows are:%s\n  a filled row is final; an n/a row under another note is filled by passing that note\n", mode, ph, (has ? " with note \"" sel "\"" : ""), mode, rows > "/dev/stderr"; print -1; exit }
      print n + 0 }' "$SCRATCH/ledger.md")"
  [ "$row" -ge 0 ] || exit 1
  [ "$row" -gt 0 ] || die "ledger-fill: no $2 row of phase $1${6+ with note \"$6\"} holds an n/a figure — record the return with: rp.sh ledger $1 $2 <tokens> <tool_uses> <duration_ms>"
  awk -F'|' -v row="$row" -v t="$3" -v u="$4" -v d="$5" 'function trim(s) { gsub(/^[[:space:]]+|[[:space:]]+$/, "", s); return s }
    NR == row { printf "| %s | %s | %s | %s | %s | %s | %s |\n", trim($2), trim($3), t, u, d, trim($7), trim($8); next }
    { print }' "$SCRATCH/ledger.md" > "$SCRATCH/ledger.md.rp-tmp"
  mv "$SCRATCH/ledger.md.rp-tmp" "$SCRATCH/ledger.md"
  echo "filled ledger row $((row - 2)): phase $1 $2"
}

# Per-agent figures stay per-agent (dot-separated in spawn order); only Total sums.
# Architect lands in the Research column, Debug and retries in Code. Active time sums
# duration_ms with rows sharing a Parallel group counted at the group's max. A column
# with nothing numeric to sum prints n/a, never a fabricated zero.
# Concurrent spawns must share a Parallel group or their durations are summed: the
# column is the only record of concurrency, and both live runs left it blank on the
# research batch. Two or more setup rows without one is the shape that error takes.
warn_ungrouped_setup() {
  awk -F'|' 'function trim(s) { gsub(/^[[:space:]]+|[[:space:]]+$/, "", s); return s }
    NR > 2 && trim($2) == "setup" { n++; if (trim($7) == "") u++ }
    END { if (n >= 2 && u) printf "rp.sh: warning: %d of %d setup rows carry no Parallel group — their Active time is summed, not taken at the batch max; every row of a concurrent batch shares one group label (SKILL.md Step 3)\n", u, n > "/dev/stderr" }' "$SCRATCH/ledger.md"
}

cmd_phase_cost() {
  local id="${1:?usage: rp.sh phase-cost <n>}"
  ensure_ledger
  [ "$id" != setup ] || warn_ungrouped_setup
  # Every Review return owes a ledger row; the evidence files count the returns.
  local files=0 rows f
  for f in "$SCRATCH/phase-$id-review.md" "$SCRATCH/phase-$id-review-"*.md; do [ -e "$f" ] && files=$((files + 1)); done
  rows="$(awk -F'|' -v id="$id" 'function trim(s) { gsub(/^[[:space:]]+|[[:space:]]+$/, "", s); return s } NR > 2 && trim($2) == id && trim($3) == "Review" { n++ } END { print n + 0 }' "$SCRATCH/ledger.md")"
  [ "$files" -le "$rows" ] || warn "phase $id has $files review evidence file(s) but $rows Review ledger row(s) — a Review return went unrecorded; add it with: rp.sh ledger $id Review <tokens> <tool_uses> <duration_ms>"
  awk -F'|' -v id="$id" '
    function trim(s) { gsub(/^[[:space:]]+|[[:space:]]+$/, "", s); return s }
    function fmtk(v, multi) { if (v !~ /^[0-9]+$/) return "n/a"; return multi ? sprintf("%dK", (v + 500) / 1000) : sprintf("%.1fK", v / 1000) }
    function hms(ms,   s) { s = int(ms / 1000); return sprintf("%d:%02d:%02d", s / 3600, (s % 3600) / 60, s % 60) }
    function col(mode) { if (mode == "Research" || mode == "Architect") return "Research"; if (mode == "Review") return "Review"; return "Code" }
    NR <= 2 { next }
    trim($2) != id { next }
    {
      mode = trim($3); tok = trim($4); dur = trim($6); grp = trim($7)
      c = col(mode); n[c]++; v[c, n[c]] = tok
      if (tok ~ /^[0-9]+$/) { total += tok; anytok = 1 }
      if (dur ~ /^[0-9]+$/) {
        dur += 0; anydur = 1
        if (grp == "") solo += dur
        else { if (!(grp in gmax) || dur > gmax[grp]) gmax[grp] = dur; gsum[grp] += dur; gcount[grp]++ }
      }
      rows++
    }
    END {
      if (!rows) { print "| — | — | — | — | — |"; exit }
      split("Research Code Review", cols, " ")
      for (k = 1; k <= 3; k++) {
        c = cols[k]
        if (!n[c]) { cell[c] = "—"; continue }
        s = ""
        for (i = 1; i <= n[c]; i++) s = s (i > 1 ? "·" : "") fmtk(v[c, i], n[c] > 1)
        cell[c] = s
      }
      active = solo; sum = solo; groups = 0
      for (g in gmax) { active += gmax[g]; sum += gsum[g]; if (gcount[g] > 1) groups++ }
      t = !anydur ? "n/a" : (groups ? sprintf("%s (Σ %s, %d parallel group%s)", hms(active), hms(sum), groups, groups > 1 ? "s" : "") : hms(active))
      printf "| %s | %s | %s | %s | %s |\n", cell["Research"], cell["Code"], cell["Review"], anytok ? sprintf("%.1fK", total / 1000) : "n/a", t
    }
  ' "$SCRATCH/ledger.md"
}

# The Step 5 table: the ledger's rows, grouped by phase in first-appearance order (the
# ledger is append-only, so that is spawn order), each phase closed by a subtotal line
# carrying the Status the orchestrator passes for it, then a Totals row. Same
# arithmetic as phase-cost; the per-row Agent cell is the Mode plus the Note.
cmd_totals() {
  ensure_ledger
  warn_ungrouped_setup
  local flags="" kv
  for kv in "$@"; do
    case "$kv" in *=*) ;; *) die "totals: expected <phase>=<status>, got '$kv'" ;; esac
    flags="$flags$kv$SEP"
  done
  RP_FLAGS="$flags" awk -F'|' -v SEP="$SEP" '
    function trim(s) { gsub(/^[[:space:]]+|[[:space:]]+$/, "", s); return s }
    function fmtk(v) { if (v !~ /^[0-9]+$/) return "n/a"; return sprintf("%.1fK", v / 1000) }
    function hms(ms,   s) { s = int(ms / 1000); return sprintf("%d:%02d:%02d", s / 3600, (s % 3600) / 60, s % 60) }
    function active(ph,   a, g) { a = solo[ph]; for (g in gmax) if (index(g, ph SEP) == 1) a += gmax[g]; return a }
    function work(ph,   a, g) { a = solo[ph]; for (g in gmax) if (index(g, ph SEP) == 1) a += gsum[g]; return a }
    function ngroups(ph,   n, g) { n = 0; for (g in gcount) if (index(g, ph SEP) == 1 && gcount[g] > 1) n++; return n }
    function tcell(act, wrk, ng, anyd) { if (!anyd) return "n/a"; return ng ? sprintf("%s (Σ %s, %d parallel group%s)", hms(act), hms(wrk), ng, (ng > 1 ? "s" : "")) : hms(act) }
    BEGIN { n = split(ENVIRON["RP_FLAGS"], kvs, SEP); for (i = 1; i <= n; i++) if (kvs[i] != "") { k = kvs[i]; sub(/=.*/, "", k); v = kvs[i]; sub(/^[^=]*=/, "", v); if (v != "") status[k] = v; sorder[++ns] = k } }
    NR <= 2 { next }
    {
      ph = trim($2); mode = trim($3); tok = trim($4); tu = trim($5); dur = trim($6); grp = trim($7); note = trim($8)
      if (ph == "") next
      if (!(ph in seen)) { seen[ph] = 1; order[++np] = ph }
      rows++; prow[ph]++
      agent = mode; if (note != "") agent = agent " (" note ")"
      line[ph, prow[ph]] = sprintf("| %s | %s | %s | %s | %s |", ph, agent, fmtk(tok), (tu == "" ? "—" : tu), (dur ~ /^[0-9]+$/ ? hms(dur) : "n/a"))
      if (tok ~ /^[0-9]+$/) { ptok[ph] += tok; anytok[ph] = 1; ttok += tok; anyt = 1 }
      if (dur ~ /^[0-9]+$/) {
        dur += 0; anydur[ph] = 1; anyd = 1
        if (grp == "") solo[ph] += dur
        else { g = ph SEP grp; if (!(g in gmax) || dur > gmax[g]) gmax[g] = dur; gsum[g] += dur; gcount[g]++ }
      }
    }
    END {
      print "| Phase | Agent | Tokens | Tool uses | Active time |"
      print "| ----- | ----- | -----: | --------: | ----------: |"
      if (!rows) { print "| — | *no sub-agent rows* | — | — | — |"; exit }
      for (i = 1; i <= np; i++) {
        ph = order[i]
        for (r = 1; r <= prow[ph]; r++) print line[ph, r]
        st = (ph in status) ? " — " status[ph] : ""
        ng = ngroups(ph); tact += active(ph); twork += work(ph); tng += ng
        printf "| %s | *subtotal*%s | %s | — | %s |\n", ph, st, (anytok[ph] ? fmtk(ptok[ph]) : "n/a"), tcell(active(ph), work(ph), ng, anydur[ph])
      }
      # A phase with a status but no rows (human-gate-only, amended out) still gets its
      # line, as phase-cost prints dashes for it — a silent drop would lose the phase.
      for (i = 1; i <= ns; i++) { ph = sorder[i]; if (!(ph in seen) && !(ph in done)) { done[ph] = 1; printf "| %s | *subtotal*%s | — | — | — |\n", ph, ((ph in status) ? " — " status[ph] : "") } }
      printf "| — | **Totals** — %d sub-agent%s | **%s** | — | **%s** |\n", rows, (rows > 1 ? "s" : ""), (anyt ? fmtk(ttok) : "n/a"), tcell(tact, twork, tng, anyd)
    }
  ' "$SCRATCH/ledger.md"
}

# Step 4 item 10's report route: a finding the run will not fix lives in this file, not in
# the orchestrator's context, until Step 5 reads it once. Absent when nothing was carried.
cmd_carry() {
  local id="${1:?usage: rp.sh carry <phase> <text>}" text
  text="$(arg_val "${2:?carry: missing <text>}")"
  [ -n "$text" ] || die "carry: <text> is empty"
  local line key; line="$(printf -- '- Phase %s: %s' "$id" "$text")"
  # A reopen re-runs Step 4 item 7 and re-carries the same NEEDS-RUNTIME criterion with a
  # freshly worded gist: those dedup on the label, everything else on the whole line.
  case "$text" in
    NEEDS-RUNTIME\ C[0-9]*\ *) key="- Phase $id: $(printf '%s' "$text" | awk '{ print $1, $2 }')" ;;
    *) key="" ;;
  esac
  [ -f "$SCRATCH/carried-findings.md" ] && K="$key" L="$line" awk '$0 == ENVIRON["L"] || (ENVIRON["K"] != "" && index($0, ENVIRON["K"] " ") == 1) { f = 1 } END { exit !f }' "$SCRATCH/carried-findings.md" && return 0
  printf '%s\n' "$line" >> "$SCRATCH/carried-findings.md"
}

# Step 5 lists every amendment marker the run wrote (fix-cycles.md's suffix table). The
# only other source is the plan file, which the orchestrator never reads. A wrapped
# criterion is joined first, so a marker on a continuation line keeps its label.
cmd_markers() {
  load_env
  annotate | awk -F"$SEP" "$AWK_PHASE_LIB"'
    function marked(s) { return s ~ /\((accepted as written|amended mid-run|amended after commit|added mid-run|reopened) |\(gate: / }
    function flush() { if (buf != "" && marked(buf)) { print "phase " bph " C" bk ": " buf; n++ } buf = "" }
    $2 == "cont" { t = $4; sub(/^[[:space:]]+/, "", t); buf = buf " " t; next }
    { flush() }
    $2 == "crit" { bph = $1; bk = $3; buf = crit_text($4); next }
    marked($4) { print ($1 == "-" ? "plan" : "phase " $1) " prose: " $4; n++ }
    END { flush(); if (!n) print "no amendment markers" }'
}

# Step 5's PR body takes its sections from this one output. Live runs that called totals,
# markers and carried-findings.md separately dropped one or more of them.
cmd_summary_inputs() {
  local table marks
  table="$(cmd_totals "$@")" || exit 1
  marks="$(cmd_markers)" || exit 1
  printf '### Completion table\n\n%s\n\n### Amendment markers\n\n' "$table"
  if [ "$marks" = "no amendment markers" ]; then echo "none"; else printf '%s\n' "$marks" | sed 's/^/- /'; fi
  printf '\n### NEEDS-RUNTIME criteria (caveats and Test-plan entries)\n\n'
  grep '^- Phase [^:]*: NEEDS-RUNTIME ' "$SCRATCH/carried-findings.md" 2>/dev/null || echo "none"
  printf '\n### Other carried findings (Review notes)\n\n'
  grep -v '^- Phase [^:]*: NEEDS-RUNTIME ' "$SCRATCH/carried-findings.md" 2>/dev/null || echo "none"
}

# --------------------------------------------------------------------- git side

# The repository is the one `init` ran in, recorded in run.env — never the caller's
# cwd, which a persistent shell can leave anywhere.
repo_top() {
  [ -n "${REPO_TOP:-}" ] || die "run.env has no REPO_TOP — rp.sh init did not run inside a git repository"
  [ -d "$REPO_TOP/.git" ] || git -C "$REPO_TOP" rev-parse --git-dir >/dev/null 2>&1 || die "recorded repository $REPO_TOP is not a git repository"
  printf '%s\n' "$REPO_TOP"
}

# Every keep-dirty path the working-tree triage recorded, one per line, unquoted,
# relative to the repo root (porcelain paths, which is what the triage records).
keep_dirty_paths() {
  [ -f "$SCRATCH/tree-state.md" ] || return 0
  sed -n 's/^keep-dirty: //p' "$SCRATCH/tree-state.md"
}

# EXCL holds one ':(exclude,literal)<path>' argv word per keep-dirty path. Quoting
# inside the string would be wrong (':(exclude)"a b.md"' exits 0 and stages the file
# anyway), and without `literal` a path with [ ] * ? is a glob that excludes siblings.
EXCL=()
build_excl() {
  EXCL=()
  local p
  while IFS= read -r p; do
    if [ -n "$p" ]; then EXCL[${#EXCL[@]}]=":(exclude,literal)$p"; fi
  done <<EOF
$(keep_dirty_paths)
EOF
  return 0
}

assert_scratch_ignored() {
  local top="$1"
  case "$SCRATCH/" in
    "$top"/*) git -C "$top" check-ignore -q "$SCRATCH/probe" || die "$SCRATCH is inside the repo but not git-ignored — append its scratch root to \$(git rev-parse --git-path info/exclude) first" ;;
  esac
}

cmd_stage() {
  load_env
  local top; top="$(repo_top)"
  assert_scratch_ignored "$top"
  assert_evidence_checked
  build_excl
  git -C "$top" add -A -- . ${EXCL[@]+"${EXCL[@]}"}
}

# Unquoted paths (core.quotePath=false) so non-ASCII names round-trip to `git show`.
cmd_delta() {
  load_env
  local top; top="$(repo_top)"
  build_excl
  local plan_phys plan_rel
  plan_phys="$(cd "$(dirname "$PLAN_FILE")" && pwd -P)/$(basename "$PLAN_FILE")"
  plan_rel="${plan_phys#"$top"/}"
  {
    git -C "$top" -c core.quotePath=false diff --name-only -- . ${EXCL[@]+"${EXCL[@]}"}
    git -C "$top" -c core.quotePath=false ls-files --others --exclude-standard -- . ${EXCL[@]+"${EXCL[@]}"}
  } | awk -v plan="$plan_rel" 'NF && $0 != plan && !seen[$0]++'
}

baseline_name() { printf 'baseline-%s\n' "$(printf '%s' "$1" | sed 's#/#__#g')"; }

cmd_baselines() {
  load_env
  local top; top="$(repo_top)"
  local p base delta
  delta="$(cmd_delta)"
  [ -n "$delta" ] || { warn "baselines: no delta since the last staging — run this after the fix agent returns and before rp.sh stage"; return 0; }
  printf '%s\n' "$delta" | while IFS= read -r p; do
    base="$(baseline_name "$p")"
    if [ ! -e "$top/$p" ]; then
      rm -f "$SCRATCH/$base"; printf '%s\tdeleted\n' "$p"
    elif git -C "$top" show ":$p" > "$SCRATCH/$base" 2>/dev/null; then
      printf '%s\t%s\n' "$p" "$base"
    else
      rm -f "$SCRATCH/$base"; printf '%s\tnew\n' "$p"
    fi
  done
}

cmd_review_path() {
  local id="${1:?usage: rp.sh review-path <n>}"
  local max=0 f n
  for f in "$SCRATCH/phase-$id-review.md" "$SCRATCH/phase-$id-review-"*.md; do
    [ -e "$f" ] || continue
    n="${f##*/phase-$id-review}"; n="${n%.md}"; n="${n#-}"
    [ -z "$n" ] && n=1
    case "$n" in *[!0-9]*) continue ;; esac
    [ "$n" -gt "$max" ] && max=$n
  done
  local path
  if [ "$max" -eq 0 ]; then path="$SCRATCH/phase-$id-review.md"; else path="$SCRATCH/phase-$id-review-$((max + 1)).md"; fi
  rm -f "$path" "$path.rp-ok"   # the marker too: a stale pass must never satisfy `stage`
  printf '%s\n' "$path"
}

# The findings the reviewer returned must also be in the evidence file, because the
# fix agent reads them there and the orchestrator never does.
cmd_evidence() {
  local path="${1:?usage: rp.sh evidence <path> <findings-count>}" want="${2:?evidence: missing <findings-count>}"
  case "$want" in ''|*[!0-9]*) die "evidence: '$want' is not a count" ;; esac
  [ -s "$path" ] || die "evidence: $path is missing or empty — incomplete review"
  local rows f
  rows="$(grep -cE '(^|[^A-Za-z0-9])C[0-9]+([^0-9]|$)' "$path" || true)"
  f="$(grep -oE '(^|[^A-Za-z0-9])F[0-9]+([^0-9]|$)' "$path" | grep -oE 'F[0-9]+' | sort -u | wc -l | tr -d ' ')"
  [ "$rows" -ge 1 ] || die "evidence: $path has no C<k> verdict row — incomplete review"
  [ "$f" -ge "$want" ] || die "evidence: $path names $f distinct F<k> finding(s), the return named $want — incomplete review"
  : > "$path.rp-ok"
  echo "evidence ok: $rows C<k> row line(s), $f finding(s)"
}

# The commit path runs `stage` after the verdict; a verdict whose evidence file never
# passed `evidence` must not reach it. Only this run's files count (newer than run.env,
# which init rewrites on every start), and only the latest per phase — an earlier file
# a re-spawn superseded stays as the audit record.
assert_evidence_checked() {
  local f id latest seen=" "
  for f in "$SCRATCH"/phase-*-review.md "$SCRATCH"/phase-*-review-*.md; do
    [ -e "$f" ] || continue
    id="${f##*/phase-}"; id="${id%%-review*}"
    case "$id" in *-*) continue ;; esac   # phase-3-brief-review.md is a brief, not evidence
    case "$seen" in *" $id "*) continue ;; esac; seen="$seen$id "
    latest="$(cmd_review_path_peek "$id")"
    [ -n "$latest" ] && [ "$latest" -nt "$SCRATCH/run.env" ] && [ ! -e "$latest.rp-ok" ] && die "stage: $latest has not passed rp.sh evidence — run it before staging the commit, or rm -f the file if that review escalated"
  done
  return 0
}

# The highest-suffix evidence file that exists for a phase (what review-path would build on).
cmd_review_path_peek() {
  local id="$1" max=0 f n
  for f in "$SCRATCH/phase-$id-review.md" "$SCRATCH/phase-$id-review-"*.md; do
    [ -e "$f" ] || continue
    n="${f##*/phase-$id-review}"; n="${n%.md}"; n="${n#-}"
    [ -z "$n" ] && n=1
    case "$n" in *[!0-9]*) continue ;; esac
    [ "$n" -gt "$max" ] && max=$n
  done
  if [ "$max" -eq 0 ]; then return 0; elif [ "$max" -eq 1 ]; then printf '%s\n' "$SCRATCH/phase-$id-review.md"; else printf '%s\n' "$SCRATCH/phase-$id-review-$max.md"; fi
}

cmd_cleanup() {
  local id="${1:?usage: rp.sh cleanup <n>}"
  rm -f "$SCRATCH/phase-$id-commit-msg.md"
  find "$SCRATCH" -maxdepth 1 -name 'baseline-*' -delete
}

# A Code agent sometimes wraps its message file in a fence, which `git commit -F` would make
# the subject. `sed '/^```/d'` was the improvised strip; it also deletes a fence inside the body.
cmd_strip_fences() {
  local path="${1:?usage: rp.sh strip-fences <path>}"
  [ -f "$path" ] || die "strip-fences: no file $path"
  awk '
    function fence(s) { return s ~ /^[[:space:]]*(```|~~~)/ }
    function blank(s) { return s ~ /^[[:space:]]*$/ }
    { sub(/\r$/, ""); l[NR] = $0 }
    END {
      for (a = 1; a <= NR && (blank(l[a]) || fence(l[a])); a++) if (fence(l[a])) lead++
      # A wrapper closes once per opening fence; any other final fence closes a code block
      # inside the body and stays.
      for (b = NR; b >= a && (blank(l[b]) || (trail < lead && fence(l[b]))); b--) if (fence(l[b])) trail++
      n = lead + trail
      for (i = a; i <= b; i++) print l[i]
      printf "%d fence line(s) stripped\n", n > "/dev/stderr"
    }' "$path" > "$path.rp-tmp" || { rm -f "$path.rp-tmp"; exit 1; }
  mv "$path.rp-tmp" "$path"
}

# Step 4 item 7's fast path. Live runs piped `git commit` through grep to trim the hook's
# output and ran cleanup after a `;`, so a rejected commit still deleted the message file.
cmd_commit() {
  local id="${1:?usage: rp.sh commit <n>}" msg log top rc=0
  load_env
  top="$(repo_top)"
  msg="$SCRATCH/phase-$id-commit-msg.md"
  [ -f "$msg" ] || die "commit: no $msg — the fast path does not apply; commit through the fallback, Skill(commit)"
  cmd_strip_fences "$msg"
  log="$SCRATCH/commit-$id.log"
  git -C "$top" commit -q -F "$msg" > "$log" 2>&1 || rc=$?
  if [ "$rc" -ne 0 ]; then
    tail -n 40 "$log"
    printf 'rp.sh: commit: git commit exited %s; %s is kept; full hook output in %s\n' "$rc" "$msg" "$log" >&2
    exit "$rc"
  fi
  git -C "$top" log --oneline -1
  if [ -s "$log" ]; then printf 'hook output: %s line(s) in %s\n' "$(wc -l < "$log" | tr -d ' ')" "$log"; fi
  cmd_cleanup "$id"
}

# `amend --text` needs the plan's exact text; without this the orchestrator grepped the
# plan and re-read spec files to copy it.
cmd_anchor() {
  local frag="${1:?usage: rp.sh anchor <fragment> [<after>]}" after="${2:-0}"
  case "$after" in ''|*[!0-9]*) die "anchor: <after> is a number of lines, got '$after'" ;; esac
  case "$frag" in *"$NL"*) die "anchor: <fragment> is one line; pass <after> for the lines below it" ;; esac
  load_env
  annotate | F="$frag" awk -F"$SEP" -v after="$after" '
    { ph[NR] = $1; line[NR] = $4 }
    END {
      for (i = 1; i <= NR; i++) if (index(line[i], ENVIRON["F"])) {
        n++; printf "--- %s, line %d\n", (ph[i] == "-" ? "plan" : "phase " ph[i]), i
        for (j = i; j <= i + after && j <= NR; j++) print line[j]
      }
      if (!n) { print "rp.sh: no plan line contains that fragment" > "/dev/stderr"; exit 1 }
      printf "%d match(es)%s\n", n, (n > 1 ? " — amend --text needs a unique anchor: quote more context" : "")
    }'
}

# ----------------------------------------------------------------------- GitHub

strip_footer() { tr -d '\r' < "$1" | grep -vE '^<!-- gh-(sub-)?issue: [0-9]+ -->[[:space:]]*$' | trim_tail; }
neutral() { strip_footer "$1" | sed 's/^- \[[xX]\] /- [ ] /'; }
ticks() { strip_footer "$1" | grep -cE '^- \[[xX]\] ' || true; }

cmd_sync() {
  load_env
  if [ -z "${ISSUE:-}" ]; then echo "local-only run: nothing to sync"; return 0; fi
  local delay err=""
  for delay in 0.25 1 3 0; do
    if err="$(gh issue edit "$ISSUE" --body-file "$PLAN_FILE" 2>&1)"; then echo "synced #$ISSUE"; return 0; fi
    [ "$delay" = 0 ] || sleep "$delay"
  done
  printf 'rp.sh: sync to #%s failed after 4 attempts: %s\n' "$ISSUE" "$err" >&2
  return 1
}

cmd_drift() {
  load_env
  [ -n "${ISSUE:-}" ] || die "drift: local-only run (no ISSUE in run.env)"
  gh issue view "$ISSUE" --json body --jq .body | tr -d '\r' > "$SCRATCH/gh-body.md" || die "drift: could not fetch #$ISSUE"
  if cmp -s <(strip_footer "$PLAN_FILE") <(strip_footer "$SCRATCH/gh-body.md"); then echo identical; return 0; fi
  if cmp -s <(neutral "$PLAN_FILE") <(neutral "$SCRATCH/gh-body.md"); then
    local lc gc; lc="$(ticks "$PLAN_FILE")"; gc="$(ticks "$SCRATCH/gh-body.md")"
    if [ "$lc" -gt "$gc" ]; then echo "local-ahead $((lc - gc))"; elif [ "$gc" -gt "$lc" ]; then echo "gh-ahead $((gc - lc))"; else echo differ; fi
    return 0
  fi
  echo differ
}

cmd_pull() {
  load_env
  [ -f "$SCRATCH/gh-body.md" ] || die "pull: run 'rp.sh drift' first"
  local footer; footer="$(grep -E '^<!-- gh-(sub-)?issue: [0-9]+ -->' "$PLAN_FILE" | tr -d '\r' || true)"
  { strip_footer "$SCRATCH/gh-body.md"; if [ -n "$footer" ]; then echo; printf '%s\n' "$footer"; fi; } | write_plan
  extract
}

# ----------------------------------------------------------------- pull request

# What Step 1d resolved from the repo's agent instructions, kept on disk: Step 5d runs
# hours later and often after a compaction, and the title and labels exist nowhere else.
PR_CONV_Q='Which lines do this repository'"'"'s nested agent-instruction files (each AGENTS.md and CLAUDE.md below the root that governs its own work, not a test fixture or a vendored tree) require in a pull request description, directly or through a doc they link, as the record of something done (a review, a test run, a rollout), whatever change the rule is conditional on? Return each such line'"'"'s label exactly as written (e.g. `Plan reviewed:`), one per line, or `none`. Return the complete answer in eight lines or fewer; write nothing.'

# A record-line rule can live in a nested instruction file, which Step 1d never reads
# (one repository keeps its `Plan reviewed:` rule under infra/). Owed once per plan, and only
# where a PR body will be composed: a local-only run has none, and the flags that skip
# the PR are the orchestrator's to know. Tool directories at the root (.agents/,
# .claude/) hold installed skills, not this repository's instructions. $1 says when.
pr_lookup_owed() {
  local f="$SCRATCH/pr-conventions.md" n when="${1:-}"
  # Assigned apart: bash 3.2 reads an apostrophe inside "${1:-…}" as an opening quote.
  [ -n "$when" ] || when="Before the next phase is spawned (in Step 3's batch when it runs), spawn one inline lookup (Explore) with the question below, ledger it as a setup Research row, and record its answer"
  [ -n "${ISSUE:-}" ] && [ -n "${REPO_TOP:-}" ] || return 0
  ! grep -q '^nested-lookup: ' "$f" 2>/dev/null || return 0
  n="$(git -C "$REPO_TOP" ls-files -- '*/AGENTS.md' '*/CLAUDE.md' 2>/dev/null | grep -vc '^\.' || true)"
  [ "${n:-0}" -gt 0 ] || return 0
  printf 'lookup owed, unless this run submits no PR (--no-pr, --no-branch): %s nested instruction file(s) may require record lines of their own. %s: rp.sh pr-conventions --nested <label>… (or: --nested none)\n  %s\n' "$n" "$when" "$PR_CONV_Q"
}

# One label per line on stdout: backticks and outer blank space dropped, a colon ensured.
pr_label() {
  local l="$1"
  case "$l" in *"$NL"*) die "pr-conventions: a record label is one line, got: $l" ;; esac
  l="$(printf '%s' "$l" | sed 's/^[[:space:]`]*//; s/[[:space:]`]*$//')"
  [ -n "$l" ] || die "pr-conventions: a record label is empty"
  case "$l" in *:) ;; *) l="$l:" ;; esac
  printf '%s\n' "$l"
}

cmd_pr_conventions() {
  local f="$SCRATCH/pr-conventions.md" mode title nested="" labels l
  if [ $# -eq 0 ] || { [ $# -eq 1 ] && [ "$1" = title ]; }; then
    [ -f "$f" ] || die "pr-conventions: nothing recorded yet — rp.sh pr-conventions <declared|silent> <title> [<record-label>…] (SKILL.md Step 1d)"
    if [ $# -eq 0 ]; then cat "$f"; else sed -n 's/^title: //p' "$f"; fi
    return 0
  fi
  load_env
  labels="$([ -f "$f" ] && sed -n 's/^record-line: //p' "$f" || true)"
  if [ "$1" = --nested ]; then
    [ -f "$f" ] || die "pr-conventions --nested: nothing recorded yet — record the root instructions first (SKILL.md Step 1d)"
    mode="$(sed -n 's/^open-mode: //p' "$f")"; title="$(sed -n 's/^title: //p' "$f")"; nested=asked
    shift
  else
    mode="$1"; title="${2:-}"; shift; [ $# -eq 0 ] || shift
    case "$mode" in declared|silent) ;; *) die "pr-conventions: the open mode is declared or silent, got '$mode'" ;; esac
    case "$title" in *"$NL"*) die "pr-conventions: the title is one line" ;; esac
    title="$(printf '%s' "$title" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
    [ -n "$title" ] || die "pr-conventions: missing <title> — the feature name, formatted to the repo's PR-title convention when it states one"
    nested="$([ -f "$f" ] && sed -n 's/^nested-lookup: //p' "$f" || true)"
  fi
  for l in "$@"; do
    [ "$l" = none ] && [ $# -eq 1 ] && break   # a sole `none` is the answer "no label", in either form
    labels="$labels$NL$(pr_label "$l")" || exit 1
  done
  {
    printf 'open-mode: %s\ntitle: %s\n' "$mode" "$title"
    printf '%s\n' "$labels" | awk 'NF && !seen[$0]++ { print "record-line: " $0 }'
    [ -z "$nested" ] || printf 'nested-lookup: %s\n' "$nested"
  } > "$f.rp-tmp"
  mv "$f.rp-tmp" "$f"
  cat "$f"
  pr_lookup_owed
}

# A record line can be wrapped, so it runs to the end of its paragraph, stopping short at
# another recorded label or a git trailer (`Ticket: …`). The range is the PR's commits,
# not this run's: a resumed run's earlier commits owe the approver their lines too.
# Origin's base bounds it, as it does the PR: a local base can be behind origin (its
# newer commits are not this PR's) or ahead of it (its unpushed commits are).
cmd_record_lines() {
  load_env
  local base="${1:?usage: rp.sh record-lines <base_branch>}" top f="$SCRATCH/pr-conventions.md" labels
  top="$(repo_top)"
  [ -f "$f" ] || die "record-lines: nothing recorded — rp.sh pr-conventions comes first (SKILL.md Step 1d)"
  pr_lookup_owed "Spawn one inline lookup (Explore) with the question below now, before the body is composed, and ledger it as a pre-PR Research row (the cost table already printed will not show it, so name it in the final summary); then run record-lines again, once its answer is recorded" >&2
  git -C "$top" rev-parse -q --verify "origin/$base^{commit}" >/dev/null 2>&1 && base="origin/$base"
  git -C "$top" rev-parse -q --verify "$base^{commit}" >/dev/null 2>&1 || die "record-lines: no branch '$base' locally or on origin"
  labels="$(sed -n 's/^record-line: //p' "$f")"
  [ -n "$labels" ] || { echo none; return 0; }
  git -C "$top" log --reverse --no-merges --format="$SEP%h%n%b" "$base..HEAD" | LABELS="$labels" awk -v SEP="$SEP" '
    function labelled(s,   i) { for (i = 1; i <= n; i++) if (lab[i] != "" && index(s, lab[i]) == 1) return 1; return 0 }
    function flush() { if (buf != "") { printf "- %s (%s)\n", buf, sha; out++ } buf = "" }
    BEGIN { n = split(ENVIRON["LABELS"], lab, "\n") }
    { sub(/\r$/, "") }
    index($0, SEP) == 1 { flush(); sha = substr($0, 2); next }
    labelled($0) { flush(); buf = $0; next }
    buf != "" && $0 !~ /^[[:space:]]*$/ && $0 !~ /^[A-Za-z][A-Za-z0-9-]*: / { t = $0; sub(/^[[:space:]]+/, "", t); buf = buf " " t; next }
    { flush() }
    END { flush(); if (!out) print "none" }'
}

# CR dropped, blank lines before the first and after the last content line dropped, the
# last line's trailing blank space dropped: what a body round-trips through GitHub as.
pr_norm() { tr -d '\r' | awk '{ buf[NR] = $0; if ($0 ~ /[^[:space:]]/) { if (!first) first = NR; last = NR } } END { if (!first) exit; sub(/[[:space:]]+$/, "", buf[last]); for (i = first; i <= last; i++) print buf[i] }'; }

# The edit is the REST call, not `gh pr edit`: older gh versions ask GitHub for a
# classic-Projects field it has retired, and fail every time, while `gh api` sends only the
# request it is given. `-f` sends a value as written; `-F` reads the body from its @file.
# Prints gh's stderr.
pr_edit() { gh api --hostname "$1" -X PATCH "repos/$2/pulls/$3" -f title="$4" -F body=@"$5" -f base="$6" 2>&1 >/dev/null; }

# The PR exists the moment its workflow creates it, which says nothing about whether the
# workflow has finished writing it: in production a bot's second write replaced the body
# seconds after the edit succeeded, and nobody noticed for hours. So the
# edit counts only once it has stood: three matching reads in a row, an interval apart.
cmd_pr_attach() {
  local num="${1:?usage: rp.sh pr-attach <number> <title> <body_file> <base_branch> [timeout_s] [interval_s]}" title="${2:?pr-attach: missing <title>}" body="${3:?pr-attach: missing <body_file>}" base="${4:?pr-attach: missing <base_branch>}" timeout="${5:-60}" interval="${6:-5}"
  case "$num" in ''|*[!0-9]*) die "pr-attach: '$num' is not a PR number" ;; esac
  [ -f "$body" ] || die "pr-attach: no body file $body"
  case "$timeout" in ''|*[!0-9]*|0) die "pr-attach: timeout_s '$timeout' is not a positive integer" ;; esac
  case "$interval" in ''|*[!0-9]*|0) die "pr-attach: interval_s '$interval' is not a positive integer" ;; esac
  [ "$timeout" -ge $((interval * 3)) ] || die "pr-attach: timeout_s $timeout leaves no room for three reads ${interval}s apart"
  local want_t want_b got got_t got_b err url host slug ok=0 reads=0 applies=0 state="never read" remaining errf="$SCRATCH/.pr-attach-stderr.$$"
  want_t="$(printf '%s\n' "$title" | pr_norm)"; want_b="$(pr_norm < "$body")"
  RP_ATTACH_ERR="$errf"   # global: the EXIT trap outlives this function's locals
  trap 'rm -f "${RP_ATTACH_ERR:-}"' EXIT
  trap 'exit 130' INT TERM   # an interrupt ends the loop: it must not go on editing the PR
  # The endpoint is read off the PR's own URL, so the edit reaches the PR the reads check:
  # left to itself, `gh api` goes to gh's default host, which is not always the repository's.
  url="$(gh pr view "$num" --json url --jq .url 2>"$errf")" || die "pr-attach: could not find PR #$num: $(tail -n 1 "$errf")"
  host="${url#https://}"; slug="${host#*/}"; host="${host%%/*}"; slug="${slug%/pull/*}"
  case "$host/$slug" in *[[:space:]]*|/*|*//*|*/|*/*/*/*) slug="" ;; */*/*) ;; *) slug="" ;; esac   # host/owner/repo, nothing else
  [ -n "$slug" ] && [ "$url" = "https://$host/$slug/pull/$num" ] || die "pr-attach: PR #$num has an unexpected URL '$url'"
  err="$(pr_edit "$host" "$slug" "$num" "$title" "$body" "$base")" || die "pr-attach: could not edit PR #$num: $err"
  SECONDS=0
  while :; do
    remaining=$((timeout - SECONDS))
    [ "$remaining" -gt 0 ] || break
    sleep "$(( remaining < interval ? remaining : interval ))"
    reads=$((reads + 1))
    # stderr apart: a warning gh prints on a successful read is not part of the title.
    if got="$(gh pr view "$num" --json title,body --jq '.title, .body' 2>"$errf")"; then
      got_t="$(printf '%s\n' "$got" | sed -n 1p | pr_norm)"; got_b="$(printf '%s\n' "$got" | sed 1d | pr_norm)"
      if [ "$got_t" = "$want_t" ] && [ "$got_b" = "$want_b" ]; then
        ok=$((ok + 1)); state="matched what was set, $ok read(s) in a row of the three required"
        [ "$ok" -lt 3 ] && continue
        printf 'PR #%s: title and body confirmed on three reads in a row%s\n' "$num" "$([ "$applies" -eq 0 ] || printf ', after %s re-apply(ies) — something rewrote the PR after the edit' "$applies")"
        return 0
      fi
      if [ "$got_t" != "$want_t" ] && [ "$got_b" != "$want_b" ]; then state="title and body differ from what was set"
      elif [ "$got_t" != "$want_t" ]; then state="title differs from what was set"
      else state="body differs from what was set"; fi
      ok=0; applies=$((applies + 1))
      err="$(pr_edit "$host" "$slug" "$num" "$title" "$body" "$base")" || state="$state; the re-apply failed: $(printf '%s\n' "$err" | tail -n 1)"
    else
      ok=0; state="could not read the PR: $(tail -n 1 "$errf" 2>/dev/null)"
    fi
  done
  printf 'PR #%s: NOT confirmed after %ss (%s read(s), %s re-apply(ies)) — last read: %s\n' "$num" "$SECONDS" "$reads" "$applies" "$state"
  return 1
}

# ------------------------------------------------------------------------- wait

# The whole wait is one call and one line of output: a poll stream in the
# orchestrator's context was the largest single context source of one live
# run. A failing command is a state too — `(exit <rc>: <last stderr line>)` —
# so a transient API error neither ends the wait nor goes unseen at the timeout.
# One poll that hangs is not bounded here (no portable timeout(1)); the host's own
# per-call limit is the backstop, and the trap removes the stderr file on any exit.
cmd_wait() {
  local cmd="${1:?usage: rp.sh wait <command> <expected> <timeout_s> [interval_s]}" want="${2:?wait: missing <expected> regex}" timeout="${3:?wait: missing <timeout_s>}" interval="${4:-30}"
  [ -n "$cmd" ] && [ -n "$want" ] || die "wait: <command> and <expected> must be non-empty"
  case "$timeout" in ''|*[!0-9]*|0) die "wait: timeout_s '$timeout' is not a positive integer" ;; esac
  case "$interval" in ''|*[!0-9]*|0) die "wait: interval_s '$interval' is not a positive integer" ;; esac
  local err="$SCRATCH/.wait-stderr.$$" state rc polls=0 remaining
  RP_WAIT_ERR="$err"   # global: the EXIT trap outlives this function's locals
  trap 'rm -f "${RP_WAIT_ERR:-}"' EXIT INT TERM
  SECONDS=0
  while :; do
    if state="$(bash -c "$cmd" 2>"$err")"; then rc=0; else rc=$?; fi
    polls=$((polls + 1))
    state="$(printf '%s' "$state" | tr -d '\r' | awk 'NF { last = NR } { buf[NR] = $0 } END { for (i = 1; i <= last; i++) print buf[i] }')"
    [ $rc -eq 0 ] || state="(exit $rc: $(tail -n 1 "$err" 2>/dev/null))"
    rm -f "$err"
    if printf '%s\n' "$state" | grep -Eqx -- "$want"; then
      printf '%s\n' "$state" | grep -Ex -- "$want" | tail -n 1
      return 0
    fi
    remaining=$((timeout - SECONDS))
    [ "$remaining" -gt 0 ] || break
    sleep "$(( remaining < interval ? remaining : interval ))"
  done
  printf 'timeout after %ss (%s poll(s)) — last state: %s\n' "$SECONDS" "$polls" "$state"
  return 1
}

# ------------------------------------------------------------------- references

# A `<file>.md → <Section>` pointer, read without a hand-written range: hand-rolled awk
# ranges missed bold-lead sections, closed on their own first line, and grepped the intro
# sentence instead of the heading. evals/lint.py holds every pointer to a heading
# this matches: the full heading text, or its name before ` — ` or ` (`.
cmd_section() {
  load_env
  local f="${1:?usage: rp.sh section <file> <heading>}" h="${2:?section: missing <heading>}"
  f="${f#references/}"
  [ -f "$SKILL_DIR/references/$f" ] || die "section: no references/$f in $SKILL_DIR"
  H="$h" awk '
    function level(s) { match(s, /^#+/); return RLENGTH }
    function name(t,   p) { p = index(t, " — "); if (p) t = substr(t, 1, p - 1); p = index(t, " ("); if (p) t = substr(t, 1, p - 1); return t }
    /^[[:space:]]*(```|~~~)/ { fence = !fence }
    { sub(/\r$/, "") }
    !fence && /^#+ / {
      lv = level($0); t = $0; sub(/^#+ +/, "", t); sub(/[[:space:]]+$/, "", t)
      if (on && lv <= on) on = 0
      if (!on && lv >= 2 && lv <= 3 && (t == ENVIRON["H"] || name(t) == ENVIRON["H"])) { on = lv; hit++ }
      if (lv >= 2 && lv <= 3) heads = heads "\n  " $0
    }
    on { print }
    END { if (!hit) { printf "rp.sh: section: no heading \"%s\" in %s; its headings are:%s\n", ENVIRON["H"], FILENAME, heads > "/dev/stderr"; exit 1 } }
  ' "$SKILL_DIR/references/$f"
}

# ----------------------------------------------------------------------- briefs

# Keys whose value must name an existing file: the agent will read it.
BRIEF_INPUT_KEYS=" CONVENTIONS_PATH SPEC_PATH PLAN_FILE PRIOR_EVIDENCE CODE_BRIEF_PATH "

# Standing hazards are written once, into run-conventions.md; a DELTAS or SANCTIONED line
# that restates one is the brief bloat the slot exists to prevent. Heuristic, so a warning
# and never a refusal: a value line sharing five or more distinct words of five-plus letters
# with one hazard line is reported. Three was the first floor; across two live runs every
# 3- and 4-term hit was a phase-specific line naming the hazard's subject (18 of 18), and
# the 6- and 7-term hits were restatements. A phase-specific line can still trip it; that
# is the orchestrator's call to keep.
warn_hazard_repeats() {
  local tpl="$1" supplied="$2" conv="$SCRATCH/run-conventions.md" key var val
  [ "$tpl" != run-conventions.md ] && [ -f "$conv" ] || return 0
  for key in DELTAS SANCTIONED; do
    case "$supplied" in *" $key"*) ;; *) continue ;; esac
    var="RP_TPL_$key"; val="${!var}"
    printf '%s\n' "$val" | awk -v key="$key" -v conv="$conv" '
      function words(s, arr,   n, i, w, t) { n = 0; gsub(/[^A-Za-z0-9 ]/, " ", s); s = tolower(s); split(s, t, " "); for (i in t) { w = t[i]; if (length(w) >= 5 && !(w in arr)) { arr[w] = 1; n++ } } return n }
      BEGIN {
        inblock = 0; nh = 0
        while ((getline line < conv) > 0) {
          if (index(line, "**Standing hazards.**")) { inblock = 1; sub(/.*them:[[:space:]]*/, "", line); if (line == "") continue }
          else if (inblock && (line ~ /^\*\*/ || line ~ /^## /)) inblock = 0
          if (inblock && length(line) > 30) { nh++; hz[nh] = line }
        }
        close(conv)
      }
      length($0) > 30 {
        delete vw; nv = words($0, vw)
        for (h = 1; h <= nh; h++) {
          delete hw; words(hz[h], hw); shared = 0
          for (w in vw) if (w in hw) shared++
          if (shared >= 5) { printf "rp.sh: warning: %s line %d restates a standing hazard (%d shared terms) — hazards live once in run-conventions.md; keep the line only if it is phase-specific:\n    line:   %s\n    hazard: %s\n", key, NR, shared, substr($0, 1, 90), substr(hz[h], 1, 90) > "/dev/stderr"; break }
        }
      }'
  done
  return 0
}

cmd_brief() {
  local tpl="${1:?usage: rp.sh brief <template> <out> KEY=VALUE|KEY=@file …}" out="${2:?brief: missing <out>}"; shift 2
  local src="$SCRATCH/briefs/$tpl"
  [ -f "$src" ] || die "no template briefs/$tpl (have: $(ls "$SCRATCH/briefs" 2>/dev/null | tr '\n' ' '))"
  local keys="" kv key val
  for kv in "$@"; do
    case "$kv" in *=*) ;; *) die "brief: expected KEY=VALUE, got '$kv'" ;; esac
    key="${kv%%=*}"; val="${kv#*=}"
    case "$key" in ""|*[!A-Z0-9_]*) die "brief: key '$key' must be UPPER_SNAKE" ;; esac
    case "$val" in
      @@*) val="${val#@}" ;;
      @*) [ -f "${val#@}" ] || die "brief: no file ${val#@} for $key"; val="$(cat "${val#@}")" ;;
    esac
    case "$BRIEF_INPUT_KEYS" in *" $key "*) [ -f "$val" ] || die "brief: $key names $val, which does not exist — the agent would read a missing file" ;; esac
    export "RP_TPL_$key=$val"
    keys="$keys $key"
  done
  # Every placeholder the template names must be supplied; a value may contain {{…}}.
  local needed missing="" k
  needed="$(grep -oE '\{\{[A-Z0-9_]+\}\}' "$src" | tr -d '{}' | sort -u || true)"
  for k in $needed; do case "$keys" in *" $k"*) ;; *) missing="$missing $k" ;; esac; done
  [ -z "$missing" ] || die "brief: unfilled placeholders in $tpl:$missing"
  case "$out" in /*) ;; *) out="$SCRATCH/$out" ;; esac
  warn_hazard_repeats "$tpl" "$keys"
  # One left-to-right pass per line: a substituted value is never rescanned.
  awk -v keys="$keys" '
    BEGIN { n = split(keys, k, " "); for (i = 1; i <= n; i++) if (k[i] != "") have[k[i]] = 1 }
    {
      line = $0; out = ""
      while ((p = index(line, "{{")) > 0) {
        rest = substr(line, p + 2)
        q = index(rest, "}}")
        if (q == 0) break
        key = substr(rest, 1, q - 1)
        if (key in have) { out = out substr(line, 1, p - 1) ENVIRON["RP_TPL_" key]; line = substr(rest, q + 2) }
        else { out = out substr(line, 1, p + 1); line = rest }
      }
      print out line
    }
  ' "$src" > "$out.rp-tmp"
  mv "$out.rp-tmp" "$out"
  printf '%s (%s bytes)\n' "$out" "$(wc -c < "$out" | tr -d ' ')"
}

# ------------------------------------------------------------------------- init

cmd_init() {
  local skill="${1:?usage: rp.sh init <skill_dir> <scratch_dir> <plan_file> [issue]}" scratch="${2:?init: missing <scratch_dir>}" plan="${3:?init: missing <plan_file>}" issue="${4:-}"
  [ -f "$skill/references/rp.sh" ] || die "init: $skill/references/rp.sh not found — pass the skill's base directory"
  [ -d "$skill/references/briefs" ] || die "init: $skill/references/briefs/ not found"
  [ -f "$plan" ] || die "init: plan file not found: $plan"
  case "$issue" in ''|*[!0-9]*) [ -z "$issue" ] || die "init: issue must be a bare number, got '$issue'" ;; esac
  local top; top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
  mkdir -p "$scratch/briefs"
  scratch="$(cd "$scratch" && pwd -P)"
  skill="$(cd "$skill" && pwd -P)"
  plan="$(cd "$(dirname "$plan")" && pwd -P)/$(basename "$plan")"
  cp "$skill/references/rp.sh" "$scratch/rp.sh"
  rm -f "$scratch"/briefs/*.md
  cp "$skill"/references/briefs/*.md "$scratch/briefs/"
  {
    printf 'PLAN_FILE=%s\n' "$(sq "$plan")"
    printf 'ISSUE=%s\n' "$(sq "$issue")"
    printf 'SKILL_DIR=%s\n' "$(sq "$skill")"
    printf 'REPO_TOP=%s\n' "$(sq "$top")"
    printf 'RUN_START=%s\n' "$(date +%s)"
  } > "$scratch/run.env"
  [ -n "$top" ] || warn "init ran outside a git repository; stage/delta/baselines will refuse to run"
  [ -f "$scratch/ledger.md" ] || printf '%s\n' "$LEDGER_HEADER" > "$scratch/ledger.md"
  bash "$scratch/rp.sh" extract 1
  echo "run directory: $scratch"
  # Three live runs stored the command in a variable (R="bash $S/rp.sh"; $R …): zsh runs
  # it as one word and exits 127, aborting the && chain behind it.
  printf 'call helpers as: S=%s; bash "$S/rp.sh" <command> … (a variable holds the directory, never the command)\n' "$(sq "$scratch")"
  sed -n '1p;/^Plan file:/p' "$scratch/plan-index.md"
  grep -E '^### |^Human-form|^Human-gate' "$scratch/plan-index.md"
}

# ------------------------------------------------------------------------- main

cmd="${1:-help}"; [ $# -gt 0 ] && shift
case "$cmd" in
  init)        cmd_init "$@" ;;
  extract)     extract 1 ;;
  phases)      cmd_phases ;;
  criteria)    cmd_criteria "$@" ;;
  tick)        set_tick x "$@" ;;
  untick)      set_tick " " "$@" ;;
  amend)       cmd_amend "$@" ;;
  add-criterion) cmd_add_criterion "$@" ;;
  ledger)      cmd_ledger "$@" ;;
  ledger-fill) cmd_ledger_fill "$@" ;;
  phase-cost)  cmd_phase_cost "$@" ;;
  totals)      cmd_totals "$@" ;;
  carry)       cmd_carry "$@" ;;
  markers)     cmd_markers ;;
  summary-inputs) cmd_summary_inputs "$@" ;;
  section)     cmd_section "$@" ;;
  strip-fences) cmd_strip_fences "$@" ;;
  commit)      cmd_commit "$@" ;;
  anchor)      cmd_anchor "$@" ;;
  stage)       cmd_stage ;;
  delta)       cmd_delta ;;
  baselines)   cmd_baselines ;;
  review-path) cmd_review_path "$@" ;;
  evidence)    cmd_evidence "$@" ;;
  sync)        cmd_sync ;;
  drift)       cmd_drift ;;
  pull)        cmd_pull ;;
  cleanup)     cmd_cleanup "$@" ;;
  brief)       cmd_brief "$@" ;;
  pr-conventions) cmd_pr_conventions "$@" ;;
  record-lines) cmd_record_lines "$@" ;;
  pr-attach)   cmd_pr_attach "$@" ;;
  wait)        cmd_wait "$@" ;;
  help|-h|--help) sed -n '2,/^# git; gh for/p' "$SELF" | sed 's/^# \{0,1\}//' ;;
  *) die "unknown command '$cmd' (try: rp.sh help)" ;;
esac
