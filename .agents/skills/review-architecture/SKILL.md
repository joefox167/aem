---
name: review-architecture
description: Independently challenge a proposed design, ADR, or existing system boundary.
---

1. Inspect the actual proposal, acceptance criteria, constraints, current implementation and versioned interface contracts. Use the [shared review workflow](../../../docs/engineering/workflow.md) for provider selection and read-only scope.
2. Trace failures, retries, dependency outages, state transitions, migration and rollback. Compare the proposal with the smallest viable design and identify decisions that are difficult to reverse.
3. Return evidence-backed findings with severity, location, trigger, impact and a verification check. State open assumptions. The design owner records dispositions and obtains human approval for significant decisions.
