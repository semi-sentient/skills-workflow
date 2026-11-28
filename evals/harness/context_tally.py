#!/usr/bin/env python3
"""Tally what an orchestrator session's context is made of, from its JSONL transcript.

The yardstick behind run-plan's context diet (a thin SKILL.md, briefs written to files,
a plan index, a helper script). A run-plan orchestrator's resident context is
dominated by its own output — briefs, shell, prose — because every turn re-sends
the whole conversation. This script measures that directly, so a skill change
can be checked against the two runs that motivated it (one: 716K peak,
48 briefs at 9.2K chars; the other: 532K before its first compaction).

    ./evals/harness/context_tally.py ~/.claude/projects/<slug>/<session>.jsonl
    ./evals/harness/context_tally.py <transcript> --json      # machine-readable

Reports, for the main agent only (sidechains are the sub-agents' own contexts):
  - characters by source: user text (skill injection, compaction summaries),
    assistant prose, each tool's call text and result text
  - sub-agent spawn prompts: count, mean/max chars (pointers since the diet, so small)
  - authored briefs: the `rp.sh brief …` commands and `cat > …brief… <<` heredocs
    the orchestrator wrote — the bytes that actually cost context since the diet
  - Bash call count, Monitor ticks, compactions
  - peak context per assistant turn: cache_read + cache_creation + input tokens
    at the turn with the largest sum, plus the last turn's figure
  - reference loads: each `references/<file>.md` the orchestrator opened (a Read of it,
    or a shell segment that prints it), with the result chars each load cost — the bytes a later
    trim of the completion step cut (completion-templates.md read in five slices on the 2026-09-14 run). A path
    held in a shell variable (`F=…/fix-cycles.md; sed -n "$n,…p" $F`) counts, as does
    `rp.sh section <file>` (directly or through a wrapper such as `R() { bash …/rp.sh "$@"; }`), and a call
    that prints several references splits its result by each file's size on disk
  - Step 5 stretch: resident-context growth from the record carrying the last commit
    (Skill or `git commit`) in the file to the final turn — the completion table and
    wrap-up. A commit made after the run (a follow-up in the same session) moves the
    start; check the record the report names before quoting the figure

`peak_context_tokens` is the number the live-run target is written against
(under 400K on a 9-phase plan; zero compactions).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

AGENT_TOOLS = {"Task", "Agent"}
RP_BRIEF = re.compile(r'rp\.sh["\']?\s+brief\b')
# A skill reference the orchestrator opened: a Read of it, or a shell segment that prints
# it. A path merely mentioned in a command — a heredoc writing tree-state.md that names
# `references/completion-templates.md` — is not a load (the 2026-09-19 web run had one).
REFERENCE_FILE = re.compile(r"references/([\w-]+\.md)\b")
READ_SEGMENT = re.compile(r"(?:^|[|;&]\s*|&&\s*)(?:cat|less|more|head|tail|sed|awk|grep)\b[^|;&\n]*", re.M)
# `rp.sh section <file> '<heading>'` prints a slice of references/<file> into context too.
RP_SECTION = re.compile(r"rp\.sh[\"']?\s+section\s+[\"']?(?:references/)?([\w-]+\.md)")
REFERENCE_VAR = re.compile(r"\b([A-Za-z_]\w*)=([\"']?)([^\s\"';&|]*references/[\w-]+\.md)\2")
REFERENCES_DIR = Path(__file__).resolve().parents[2] / "universal" / "run-plan" / "references"
# A name the command binds to the helper: `R() { bash $S/rp.sh "$@"; }`, `function R { … }`,
# `R="bash $S/rp.sh"` (which zsh cannot run, but bash can), or `R="$S/rp.sh"` for `bash "$R" …`.
RP_WRAPPER = re.compile(
    r"(?:\bfunction\s+([A-Za-z_]\w*)\s*(?:\(\))?\s*\{|\b([A-Za-z_]\w*)\s*\(\)\s*\{)(?:\$\{[^}]*\}|[^}])*\brp\.sh\b"
    r"|\b([A-Za-z_]\w*)=(?:([\"'])[^\"'\n]*\brp\.sh\4|[^\s\"';&|]*\brp\.sh)(?=[\s;&|)]|$)"
)


def spell_out_rp(command: str) -> str:
    """The command with every call through a wrapper of rp.sh written as `rp.sh <command>`.

    The 2026-10-17 run called the helper as `R section …` and `R brief …` through a shell
    function, and its three section reads went uncounted. A function is called by its bare
    name, a variable only as `$NAME` or `${NAME}`. The variable may hold the script's path
    alone and be quoted where it is called (`R="$S/rp.sh"; bash "$R" stage`): a run of
    2026-11-28 called every command that way, and the checks saw none of them. That run
    ended the assignment with a newline, which a reading of `rp.sh <word>` runs across, so
    the assignment is closed with a `;` before its newline. No line is joined or split."""
    for fn, fn2, var, _ in RP_WRAPPER.findall(command):
        call = (r"(?<![\w$/.-])" + (fn or fn2) + r"\b(?!\s*\(\))") if (fn or fn2) else (r"\$\{" + var + r"\}|\$" + var + r"\b")
        command = re.sub(r"(?:" + call + r")(?=[\"']?\s+[a-z][a-z-]*\b)", "rp.sh", command)
        if var:
            command = re.sub(r"(\b" + var + r"=(?:[\"'][^\"'\n]*\brp\.sh[\"']|[^\s\"';&|]*\brp\.sh))[ \t]*\n", r"\1;\n", command)
    return command


def references_read(command: str) -> list[str]:
    """Every reference a shell command prints, in order, each once.

    A read verb's segment may name several files (`cat a.md b.md`), and may name one through
    a variable the command assigned (`F=…/references/x.md && sed -n "$n,$((n+45))p" $F`) —
    the 2026-09-27 run's three sliced reads all took that form and went uncounted. An
    `rp.sh section` call is a read of the file it names, under whatever wrapper calls it."""
    command = spell_out_rp(command)
    for name, _, path in REFERENCE_VAR.findall(command):
        command = re.sub(r"\$\{?" + name + r"\b\}?", path, command)
    out: list[str] = [f for f in dict.fromkeys(RP_SECTION.findall(command))]
    for seg in READ_SEGMENT.finditer(command):
        out += [f for f in REFERENCE_FILE.findall(seg.group(0)) if f not in out]
    return out


def split_by_size(files: list[str], chars: int) -> list[tuple[str, int]]:
    """Attribute one result to several references in proportion to their size on disk
    (equal shares when a file is not in this checkout)."""
    sizes = [(REFERENCES_DIR / f).stat().st_size if (REFERENCES_DIR / f).is_file() else 0 for f in files]
    if not all(sizes):
        sizes = [1] * len(files)
    total = sum(sizes)
    return [(f, round(chars * n / total)) for f, n in zip(files, sizes)]
GIT_COMMIT = re.compile(r"\bgit\s+(?:-\S+\s+)*commit\b|rp\.sh['\"]?\s+commit\b")
# A hand-written brief file: `cat > x-brief.md <<EOF`, `cat <<EOF > x-brief.md`, `tee`, `printf … >`.
HEREDOC_BRIEF = re.compile(r"(?:(?:cat|tee|printf|echo)\b[^\n|]*>{1,2}\s*['\"]?\S*brief\S*)|(?:<<-?\s*['\"]?\w+['\"]?\s*>{1,2}\s*['\"]?\S*brief\S*)")


def brief_kind(command: str) -> str | None:
    """'template' for an `rp.sh brief` fill, 'heredoc' for a brief file written by shell, else None.

    Sizes are the whole tool input (command plus description), the bytes the turn
    costs. A shell write to any path containing "brief" counts — an `@file` value
    named `…brief…` would be a false positive; name such files otherwise."""
    if RP_BRIEF.search(spell_out_rp(command)):
        return "template"
    if HEREDOC_BRIEF.search(command):
        return "heredoc"
    return None


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for block in content:
        if not isinstance(block, dict):
            continue
        t = block.get("type")
        if t == "text":
            parts.append(block.get("text", ""))
        elif t == "tool_result":
            inner = block.get("content")
            parts.append(inner if isinstance(inner, str) else _text_of(inner))
    return "\n".join(parts)


def tally(path: Path) -> dict:
    chars: Counter = Counter()
    briefs: list[int] = []
    authored: list[tuple[str, int]] = []
    tool_calls: Counter = Counter()
    turn_context: list[int] = []
    compactions = 0
    assistant_turns = 0
    pending_tool: dict[str, str] = {}  # tool_use_id → tool name, to attribute results
    pending_ref: dict[str, list[str]] = {}  # tool_use_id → reference basenames the call opened
    ref_loads: list[tuple[str, int]] = []  # (reference basename, result chars)
    ctx_at_last_commit = 0

    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("isSidechain"):
                continue
            kind = rec.get("type")
            msg = rec.get("message") or {}
            content = msg.get("content")

            if kind == "user":
                text = _text_of(content) if not isinstance(content, list) else ""
                if isinstance(content, list):
                    for block in content:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") == "tool_result":
                            tid = block.get("tool_use_id", "")
                            name = pending_tool.pop(tid, "unknown")
                            inner = block.get("content")
                            n_chars = len(inner if isinstance(inner, str) else _text_of(inner))
                            chars[f"tool_result:{name}"] += n_chars
                            if tid in pending_ref:
                                ref_loads += split_by_size(pending_ref.pop(tid), n_chars)
                        elif block.get("type") == "text":
                            text += block.get("text", "")
                if "This session is being continued from a previous conversation" in text or rec.get("isCompactSummary"):
                    compactions += 1
                chars["user_text"] += len(text)
                continue

            if kind != "assistant":
                continue
            assistant_turns += 1
            usage = msg.get("usage") or {}
            ctx = int(usage.get("cache_read_input_tokens") or 0) + int(usage.get("cache_creation_input_tokens") or 0) + int(usage.get("input_tokens") or 0)
            if ctx:
                turn_context.append(ctx)
            if isinstance(content, str):
                chars["assistant_text"] += len(content)
                continue
            for block in content or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text":
                    chars["assistant_text"] += len(block.get("text", ""))
                elif block.get("type") == "tool_use":
                    name = block.get("name", "")
                    inp = block.get("input") or {}
                    pending_tool[block.get("id", "")] = name
                    tool_calls[name] += 1
                    size = len(json.dumps(inp))
                    chars[f"tool_use:{name}"] += size
                    refs: list[str] = []
                    if name == "Read":
                        refs = REFERENCE_FILE.findall(str(inp.get("file_path", "")))[:1]
                    elif name == "Bash":
                        refs = references_read(str(inp.get("command", "")))
                    if refs:
                        pending_ref[block.get("id", "")] = refs
                    if ctx and (name == "Skill" or (name == "Bash" and GIT_COMMIT.search(spell_out_rp(str(inp.get("command", "")))))):
                        ctx_at_last_commit = ctx
                    if name in AGENT_TOOLS:
                        briefs.append(len(str(inp.get("prompt", ""))))
                    elif name == "Bash":
                        kind = brief_kind(str(inp.get("command", "")))
                        if kind:
                            authored.append((kind, size))
                    elif name == "Write" and "brief" in str(inp.get("file_path", "")):
                        authored.append(("heredoc", size))

    total = sum(chars.values()) or 1
    by_source = sorted(chars.items(), key=lambda kv: -kv[1])
    return {
        "transcript": str(path),
        "assistant_turns": assistant_turns,
        "compactions": compactions,
        "tool_calls": dict(tool_calls.most_common()),
        "bash_calls": tool_calls.get("Bash", 0),
        "monitor_ticks": tool_calls.get("Monitor", 0),
        "briefs": {
            "count": len(briefs),
            "mean_chars": round(statistics.mean(briefs)) if briefs else 0,
            "max_chars": max(briefs) if briefs else 0,
            "total_chars": sum(briefs),
        },
        "authored_briefs": {
            "count": len(authored),
            "template": sum(1 for k, _ in authored if k == "template"),
            "heredoc": sum(1 for k, _ in authored if k == "heredoc"),
            "mean_chars": round(statistics.mean(n for _, n in authored)) if authored else 0,
            "max_chars": max((n for _, n in authored), default=0),
            "total_chars": sum(n for _, n in authored),
        },
        "chars_by_source": [{"source": k, "chars": v, "share": round(v / total, 3)} for k, v in by_source],
        "total_chars": total,
        "peak_context_tokens": max(turn_context) if turn_context else 0,
        "final_context_tokens": turn_context[-1] if turn_context else 0,
        "reference_loads": {
            "count": len(ref_loads),
            "total_chars": sum(n for _, n in ref_loads),
            "by_file": [{"file": f, "loads": c, "chars": n} for f, (c, n) in sorted(_by_file(ref_loads).items(), key=lambda kv: -kv[1][1])],
        },
        "step5_stretch_tokens": (turn_context[-1] - ctx_at_last_commit) if turn_context and ctx_at_last_commit else None,
    }


def _by_file(loads: list[tuple[str, int]]) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    for f, n in loads:
        c, t = out.get(f, (0, 0))
        out[f] = (c + 1, t + n)
    return out


def render(t: dict) -> str:
    out = [
        f"{t['transcript']}",
        f"turns {t['assistant_turns']}  bash {t['bash_calls']}  monitor {t['monitor_ticks']}  compactions {t['compactions']}",
        f"spawn prompts {t['briefs']['count']}  mean {t['briefs']['mean_chars']:,} chars  max {t['briefs']['max_chars']:,}  total {t['briefs']['total_chars']:,}",
        f"authored briefs {t['authored_briefs']['count']} ({t['authored_briefs']['template']} template, {t['authored_briefs']['heredoc']} heredoc)"
        f"  mean {t['authored_briefs']['mean_chars']:,} chars  max {t['authored_briefs']['max_chars']:,}  total {t['authored_briefs']['total_chars']:,}",
        f"peak context {t['peak_context_tokens']:,} tokens  (final turn {t['final_context_tokens']:,})",
        f"reference loads {t['reference_loads']['count']}  {t['reference_loads']['total_chars']:,} chars  "
        + ", ".join(f"{r['file']} ×{r['loads']} {r['chars']:,}" for r in t["reference_loads"]["by_file"]),
        "Step 5 stretch " + (f"{t['step5_stretch_tokens']:,} tokens (last commit → final turn)" if t["step5_stretch_tokens"] is not None else "n/a (no commit found)"),
        "",
        f"{'source':<28}{'chars':>12}{'share':>8}",
    ]
    for row in t["chars_by_source"][:14]:
        out.append(f"{row['source']:<28}{row['chars']:>12,}{row['share']:>8.1%}")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("transcript", type=Path)
    ap.add_argument("--json", action="store_true", help="emit the tally as JSON")
    args = ap.parse_args()
    if not args.transcript.is_file():
        print(f"no such file: {args.transcript}", file=sys.stderr)
        return 1
    t = tally(args.transcript)
    print(json.dumps(t, indent=2) if args.json else render(t))
    return 0


if __name__ == "__main__":
    sys.exit(main())
