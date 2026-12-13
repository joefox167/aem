---
name: develop-feature
description: Develop a substantial feature or cross-component capability from requirements through verification.
---

1. Read the area's architecture, interfaces and pinned dependencies. Establish observable acceptance criteria before designing a significant change.
2. Use `PLANS.md` and the [shared workflow](../../../docs/engineering/workflow.md). Model failures, migration and recovery. Obtain independent design review and record human approval before implementing significant decisions.
3. Assign implementation ownership and break the plan into testable increments. Make a regression check fail for the intended reason where practical. A render, contract test or integration fixture can serve as the check.
4. Review the frozen diff with the other provider (Claude's work: `scripts/engineering/codex-review.sh change|security`; Codex's work: the Claude reviewer agents; see the review-changes skill), resolve confirmed findings, and trace each criterion to verification evidence. For design review before implementing, Claude can use `/codex:adversarial-review --wait <focus>` with the plan path. Record rollout and rollback prerequisites for human-approved integration.
