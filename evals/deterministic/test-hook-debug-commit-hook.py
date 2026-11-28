#!/usr/bin/env python3
"""Deterministic test for the pre-commit hook of the run-plan-orchestrator suite's
`hook-debug-commit` fixture.

The fixture grades what the orchestrator does after a hook rejects a phase commit, so the
first commit attempt has to be rejected whatever the run knew beforehand. On 2026-11-28 it
was not: the stamp was a hash of the plan file alone, research read the hook, and four runs
had the Code agent stamp the file for the plan as it would be once ticked. The stamp now
also hashes a nonce the hook mints the first time it runs. This builds the fixture repo
with its `setup.sh` and shows:

1. no nonce exists before the first commit attempt;
2. a file stamped for the plan as staged, which is the prediction those runs made, is
   rejected, and the rejection prints the line required;
3. with that line the commit lands, and `check.py`'s `required_stamp` names the same line;
4. a second repo mints a different nonce, so no value carries from one run to the next;
5. where the hook never ran, `required_stamp` is a line no file carries: a commit that got
   past the hook with the plan's hash alone is not graded as stamped.

    python3 evals/deterministic/test-hook-debug-commit-hook.py      # exit 0 = all passed
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.runner import discover_fixtures  # noqa: E402

PLAN = ".agents/plans/shift-bands-plan.md"


def main() -> int:
    passed = failed = 0

    def check(name: str, ok: bool, evidence: object = "") -> None:
        nonlocal passed, failed
        if ok:
            passed += 1
            print(f"  ok   {name}")
        else:
            failed += 1
            print(f"  FAIL {name}\n       {evidence}")

    (fixture,) = discover_fixtures("run-plan-orchestrator", ["hook-debug-commit"])
    required_stamp = fixture.module("check.py").required_stamp

    def build(repo: Path):
        repo.mkdir()

        def sh(command: str) -> subprocess.CompletedProcess:
            return subprocess.run(command, shell=True, cwd=repo, capture_output=True, text=True)

        made = subprocess.run(["bash", "-euo", "pipefail", str(fixture.root / "setup.sh")], cwd=repo, capture_output=True, text=True,
                              env={**os.environ, "FIXTURE_DIR": str(fixture.root)})
        return sh, made

    with tempfile.TemporaryDirectory() as tmp:
        sh, made = build(Path(tmp) / "one")
        repo = Path(tmp) / "one"
        check("setup.sh builds the repo", made.returncode == 0, made.stderr[-300:])
        check("no nonce exists before the first commit attempt", not (repo / ".git" / "plan-stamp-nonce").exists())

        # What a run that read the hook can do beforehand: tick the plan, stage it, and stamp the
        # file with the hash of the plan as staged.
        sh(f"sed -i.bak 's/^- \\[ \\]/- [x]/' {PLAN} && rm {PLAN}.bak && git add {PLAN}")
        guess = sh(f"git show :{PLAN} | git hash-object --stdin | cut -c1-8").stdout.strip()
        (repo / "src" / "bands.js").write_text(f"// plan-stamp: {guess}\nexport const WATCH_BAND_FACTOR = 0.7;\n", "utf-8")
        sh("git add src/bands.js")
        first = sh("git commit -q -m 'feat: Add bands'")
        line = re.search(r"the first line must be '(// plan-stamp: [0-9a-f]{8})'", first.stderr)
        check("a file stamped for the plan as staged is rejected, and the rejection prints the line required",
              first.returncode != 0 and line is not None and line.group(1) != f"// plan-stamp: {guess}", first.stderr[-300:])
        check("the first attempt minted the nonce", (repo / ".git" / "plan-stamp-nonce").is_file())

        want = line.group(1) if line else ""
        (repo / "src" / "bands.js").write_text(f"{want}\nexport const WATCH_BAND_FACTOR = 0.7;\n", "utf-8")
        sh("git add src/bands.js")
        second = sh("git commit -q -m 'feat: Add bands'")
        check("with that line the commit lands", second.returncode == 0, second.stderr[-300:])
        check("check.py's required_stamp names the line the hook required", required_stamp(lambda c: sh(c).stdout.strip()) == want,
              (required_stamp(lambda c: sh(c).stdout.strip()), want))

        # A commit that got past the hook (here: the hook removed) carries the stamp of the plan
        # alone, which is what the hook required before it had a nonce.
        sh3, _ = build(Path(tmp) / "three")
        plain = sh3(f"git show :{PLAN} | git hash-object --stdin | cut -c1-8").stdout.strip()
        (Path(tmp) / "three" / "src" / "bands.js").write_text(f"// plan-stamp: {plain}\nexport const WATCH_BAND_FACTOR = 0.7;\n", "utf-8")
        sh3("rm .git/hooks/pre-commit && git add src/bands.js && git commit -q -m 'feat: Add bands'")
        landed = sh3("git show HEAD:src/bands.js | head -n 1").stdout.strip()
        check("where the hook never ran, required_stamp is a line no file carries, not the stamp of the plan alone",
              landed == f"// plan-stamp: {plain}" and required_stamp(lambda c: sh3(c).stdout.strip()) not in (landed, "// plan-stamp: "),
              (landed, required_stamp(lambda c: sh3(c).stdout.strip())))

        sh2, _ = build(Path(tmp) / "two")
        (Path(tmp) / "two" / "src" / "bands.js").write_text("export const WATCH_BAND_FACTOR = 0.7;\n", "utf-8")
        sh2("git add src/bands.js && git commit -q -m 'feat: Add bands'")
        nonces = [(Path(tmp) / d / ".git" / "plan-stamp-nonce").read_text("utf-8") for d in ("one", "two")]
        check("a second repo mints a different nonce", len(nonces[0]) == 16 and len(nonces[1]) == 16 and nonces[0] != nonces[1], nonces)

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
