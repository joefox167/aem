---
name: handoff
description: Record a durable checkpoint when transferring an engineering task to another agent or fresh session.
license: MIT
metadata:
  source: https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/productivity/handoff
  upstream-version: 49dd158d1076134a641b33efb035946536778336
  modified: Record the checkpoint within the shared execution plan and transfer worktree ownership separately.
---

1. Update a dated handoff under the task plan's Status. Include task ID, base and current commit, owner and file scope, done and remaining criteria, next runnable step, review findings and verification. Link evidence and redact sensitive data.
2. Stop the writing session before changing the registered owner. Use the transfer workflow in [the engineering guide](../../../docs/engineering/workflow.md).
3. When no durable plan applies, return a compact handoff with the evidence and next step.
