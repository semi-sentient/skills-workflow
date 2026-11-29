# Shared fixture scaffolding for the `tend-steering-docs` suite.
# Sourced by each fixture's setup.sh, which runs with cwd = a fresh empty dir.
#
# One small Node service (Berthline, a harbor berth scheduler) whose code agrees with
# the rules the steering docs state: pnpm, `node --test`, UTC timestamps converted in
# src/format.js, tide heights converted in src/tides.js, a release script. The steering
# docs themselves come from content.py, which each check.py grades against.

SUITE_DIR="$FIXTURE_DIR/../.."

init_repo() {
  git init -q
  git config user.email "fixture@example.com"
  git config user.name "Fixture"
  git config commit.gpgsign false
  # The harness materialises the skill under test into .claude/ AFTER setup.
  printf '.claude/\n' >> "$(git rev-parse --git-path info/exclude)"

  mkdir -p src scripts test/fixtures
  cat > README.md <<'MD'
# Berthline

Berth scheduling for a small commercial harbor: which vessel is at which berth, and when.

```bash
pnpm install
pnpm test
```
MD
  cat > package.json <<'JSON'
{
  "name": "berthline",
  "version": "0.4.0",
  "type": "module",
  "private": true,
  "packageManager": "pnpm@9.12.0",
  "scripts": { "test": "node --test" }
}
JSON
  printf "lockfileVersion: '9.0'\n\nsettings:\n  autoInstallPeers: true\n\nimporters:\n\n  .: {}\n" > pnpm-lock.yaml
  cat > src/berths.js <<'JS'
import { harbor } from '../test/fixtures/harbor.js';

/** Berth ids are opaque strings ("B-07"). */
export function findBerth(id, berths = harbor) {
  return berths.find((berth) => berth.id === id) ?? null;
}
JS
  cat > src/format.js <<'JS'
/** The one place a UTC timestamp becomes harbor local time. */
export function toHarborTime(utc, timeZone = 'Europe/Amsterdam') {
  return new Intl.DateTimeFormat('en-GB', { timeZone, dateStyle: 'short', timeStyle: 'short' }).format(new Date(utc));
}
JS
  cat > src/tides.js <<'JS'
const METRES_PER_FOOT = 0.3048;

/** The tide feed reports heights in feet; everything downstream is metres. */
export function fromFeed(reading) {
  return { at: reading.t, height_m: Number((reading.v * METRES_PER_FOOT).toFixed(2)) };
}
JS
  cat > src/berths.test.js <<'JS'
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { findBerth } from './berths.js';

test('finds a berth by its string id', () => {
  assert.equal(findBerth('B-07').id, 'B-07');
});
JS
  cat > test/fixtures/harbor.js <<'JS'
export const harbor = [
  { id: 'B-06', quay: 'north' },
  { id: 'B-07', quay: 'north' },
  { id: 'B-08', quay: 'south' },
];
JS
  cat > scripts/release.sh <<'SH'
#!/usr/bin/env bash
# Drain the workers, then migrate, then start the new release.
set -euo pipefail
./scripts/drain-workers.sh
pnpm exec migrate up
./scripts/start-workers.sh
SH
}

# write_doc <content.py doc name> <path in the repo>
write_doc() {
  mkdir -p "$(dirname "$2")"
  python3 "$SUITE_DIR/content.py" "$1" > "$2"
}

commit_all() {
  git add -A
  git commit -q -m "chore: Initial commit"
}
