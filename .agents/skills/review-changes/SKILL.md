---
name: review-changes
description: Review a Git diff for correctness, architecture, trust boundaries and test adequacy.
---

1. Resolve the exact base and reviewed commit. For a requested working-tree review, include the index, unstaged changes and relevant untracked files. Read acceptance criteria and check the actual diff against existing contracts.
2. Use the [shared review workflow](../../../docs/engineering/workflow.md) for provider independence and scope. Prioritize concrete regressions, gate weakening, security assumptions and missing failure-path tests.
   - **Reviewing work you implemented yourself is not independent.** Get the review from the other provider instead:
     - Claude's committed work → Codex: `scripts/engineering/codex-review.sh change` and `scripts/engineering/codex-review.sh security`. They record the merge-gate verdict for the exact commit; read the report path each prints and summarize only the findings.
     - Codex's committed work → the Claude `change-reviewer` and `security-reviewer` agents (or a fresh Claude session given the diff).
     - Uncommitted work or a quick mid-task look → `/codex:review --wait` (Claude with the Codex plugin) or `codex exec --sandbox read-only`; these don't count for the merge gate.
3. Return findings with severity, location, condition, consequence and evidence. Record scope and limits. When repair is authorized, fix confirmed findings within the three-cycle default and request review of the revised commit.
