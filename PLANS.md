# Execution plans

Use the existing root `<topic>-plan.md` convention. The file is the specification and the living execution record. Start from the [template](docs/engineering/execplan-template.md). Small local fixes need only a clear regression or acceptance check and a short evidence record.

Write a plan before complex features, significant refactors, architectural or cross-service changes, large dependency migrations, and long-running work. Reuse an active plan for the topic. Link an ADR for a significant approved decision and record the reason and approval in the plan.

1. Establish facts from versioned config, observed failures and authoritative docs for the versions in use. Mark assumptions and unknowns. State goals and exclusions. Obtain approval before implementing significant requirements or architectural decisions and record who approved what.
2. Assign stable requirement IDs and observable acceptance criteria. Use the project's terms. Identify affected components and interfaces, dependencies, failure modes and rollback limits. Include a design review for significant work.
3. Order milestones by dependency and give each a file scope, owner, verification command and expected result. Prefer an initially failing check for changed behavior. Record commands with the working directory and prerequisites so a new session can run them.
4. Maintain `## Status` during the work. Record dated progress, discoveries, decisions, current risks, and the next runnable step. Capture relevant errors and recovery attempts with secrets redacted. Keep evidence tied to the revision or diff reviewed.
5. Before closing, reconcile every requirement against executed evidence. Record reviews, regressions, unresolved checks and rollout/rollback state separately. Never equate local verification with a deployed or healthy release.

Resume by reading this file and the plan, then inspect Git status and the proposed diff. Revalidate assumptions if the base revision or dependencies changed. Update the durable plan using the handoff skill before transferring to a fresh session.

Track the issue reference, task ID, owner, dependencies, branch, worktree and file ownership in the plan. Use the [shared workflow](docs/engineering/workflow.md) for assignment, cross-provider review, bounded repairs, and review-and-CI-gated integration.
