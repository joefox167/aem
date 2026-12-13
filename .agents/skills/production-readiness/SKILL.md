---
name: production-readiness
description: Audit a service, bundle or coordinated rollout for operational readiness and evidence gaps.
---

1. Inspect relevant config and runbooks for dependencies, image pins/scans, trust boundaries, probes, resource headroom, persistence and recovery, observability, preflight and abort criteria. Check who owns rollout and rollback.
2. Use local evidence first. Obtain authorization before accessing live drift, probe, alert or rollout data. Check that configuration and release revisions match the evidence.
3. Report ready, blocked or unknown per area, with citations, a short list of the highest risks, the evidence remaining and its owner. Keep the audit read-only.
