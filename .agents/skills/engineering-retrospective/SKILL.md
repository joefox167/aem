---
name: engineering-retrospective
description: Analyze observable engineering or agent failures and propose measurable improvements to the harness.
---

1. Establish a time window. Inspect CI results, tests, incidents, reviews and handoffs. Use `scripts/harness_metrics.sh` when available, and report Git proxies separately from measured failures and interventions.
2. Group problems by cause and propose small changes tied to evidence. Give each a baseline, evaluation scenario and success criteria. Compare workflow overhead as well as defects caught.
3. Record results in the repository's evaluation log or issue. Obtain human review before adopting changes to shared instructions, tools or quality gates.
