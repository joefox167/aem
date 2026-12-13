# Engineering in Austin Entertainment Monitor

Read the [shared workflow](docs/engineering/workflow.md) and the [domain model and architecture](docs/architecture.md). Collectors emit `RawEvent` and ingestion owns change classification and writes. Preserve stable source keys, naive UTC storage, and the rule that failures cannot advance removal counters. Use fixture-backed collector and notification tests.

Use `scripts/verify.sh` for the local lint, test and harness checks, and `scripts/verify.sh --all` for full local verification (it also needs `pip-audit==2.10.1` in the venv, as CI installs). Required GitHub jobs test the PR, scan for secrets, build and scan the image. Main and release tags publish images through CI; deploying one is a separate pin in k8_cluster. Follow the [runtime isolation rules](docs/engineering/runtime.md) and use simulated services and task-local SQLite during development. Keep production credentials, live notifications and production data outside task sessions.

## Flow

Work is agent-led end to end. Use the shared skills (`develop-feature`, `resolve-bug`, `review-changes`, ...) and [PLANS.md](PLANS.md) for significant work.

1. Implement on a branch, run `scripts/verify.sh`, and commit with the provider trailer: Claude uses `Co-Authored-By: Claude <model> <noreply@anthropic.com>`, Codex uses `Co-Authored-By: Codex <noreply@openai.com>`.
2. Get the review from the other provider. Claude's work: `scripts/engineering/codex-review.sh change` and `scripts/engineering/codex-review.sh security`; read the report it prints. Codex's work: the Claude `change-reviewer` and `security-reviewer` agents. Fix real findings, commit and re-review, at most 3 rounds. If Codex can't run (exit 3), use the Claude agents and say so in the PR.
3. Push the branch, open a PR with the review verdicts, and merge it (`gh pr merge --squash`) once the `test`, `secrets` and `build` checks pass. No human step is needed.

AEM has no local review-record gate: the ADR-0005 records, direct-push rules and `integrate.py` evidence checks in the shared workflow don't apply here. CI is the hard gate. Credential access, live notifications and live cluster changes still need explicit authorization.
