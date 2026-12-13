#!/usr/bin/env bash
# Ask Codex to review Claude's committed work (cross-provider review). An attempt, not a gate.
#   scripts/engineering/codex-review.sh change|security
# Codex reviews origin/main...HEAD read-only with the rubric from .claude/agents/<role>-reviewer.md.
# Exit 0: passing verdict. 1: blocking verdict (fix, commit, re-run; at most 3 rounds). 3: Codex could not run or
# gave no verdict: say so to the user and carry on.
set -euo pipefail
role="${1:-}"
case "$role" in change | security) ;; *) echo "usage: $0 change|security" >&2; exit 2 ;; esac
root="$(git rev-parse --show-toplevel)"
cd "$root"
command -v codex >/dev/null || { echo "codex-review: codex is not installed; review not run" >&2; exit 3; }
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || echo "codex-review: uncommitted changes are not reviewed" >&2

git fetch -q origin main 2>/dev/null || echo "codex-review: could not fetch origin/main; using the local copy" >&2
base="$(git merge-base origin/main HEAD)"
sha="$(git rev-parse HEAD)"
reports="$(git rev-parse --path-format=absolute --git-common-dir)/codex-reviews"
mkdir -p "$reports"
report="$reports/${sha:0:12}-$role-$(date +%Y%m%dT%H%M%S).md"
prompt="$(mktemp)"; trap 'rm -f "$prompt"' EXIT
{
  awk '/^---$/ { n++; next } n >= 2' ".claude/agents/$role-reviewer.md"
  cat <<EOF

## This review

Review the committed change $base...$sha (\`git diff $base $sha\`, \`git log $base..$sha\`) in this repository.
You are read-only: do not edit files, run the app or contact live services. End with the two required lines,
REVIEWED with the full sha $sha and VERDICT, and nothing after them.
EOF
} >"$prompt"

echo "codex-review: $role review of ${base:0:12}...${sha:0:12}" >&2
if ! timeout 1800 codex exec --sandbox read-only --ephemeral -C "$root" -o "$report" - <"$prompt" >/dev/null 2>&1 \
    || [[ ! -s "$report" ]]; then
  echo "codex-review: codex failed or returned nothing (rate limit?); review not run" >&2
  exit 3
fi
verdict="$(grep -E '^[*_` ]*VERDICT:' "$report" | tail -1 | sed -E 's/^[*_` ]*VERDICT:[*_` ]*//; s/[*_` ]+$//')"
echo "codex-review: report $report" >&2
echo "codex-review: verdict ${verdict:-<none>}" >&2
case "$verdict" in
  READY | "READY WITH NITS" | "NO BLOCKING ISSUES") exit 0 ;;
  "NOT READY" | "BLOCKING ISSUES PRESENT") exit 1 ;;
  *) echo "codex-review: no verdict line; read the report" >&2; exit 3 ;;
esac
