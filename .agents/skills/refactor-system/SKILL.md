---
name: refactor-system
description: Restructure a system while preserving its observable behavior and contracts.
---

1. Identify the problem and baseline current behavior with contract tests, renders or representative fixtures. Plan significant changes and obtain independent design review and approval as applicable.
2. Use small steps and repeat the same baseline checks. Account for behavior through existing entry points and stored data. In Fleet, a bundle rename can recreate a release and requires a migration plan.
3. Report differences with evidence and explain any deliberately approved behavior changes. Apply the shared review and verification gates.
