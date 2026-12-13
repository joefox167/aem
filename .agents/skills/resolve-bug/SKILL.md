---
name: resolve-bug
description: Diagnose and fix a reproducible regression in software, infrastructure configuration, or engineering tooling.
---

1. Establish expected behavior and reproduce the symptom with authorized evidence. Use a fixture, render, or local check where practical. Trace the real path for the affected revision and test a small number of plausible causes.
2. Add a failing regression check where practical. Make the smallest fix that preserves adjacent contracts, then repeat the check and run relevant failure-path tests.
3. Apply the [shared review rules](../../../docs/engineering/workflow.md) according to risk. Record the reproduction, cause, fix and verification. For diagnosis-only requests, return the evidence and proposed fix.
