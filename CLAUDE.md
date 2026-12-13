@AGENTS.md

## Claude Code

Claude's commits are reviewed by Codex with `scripts/engineering/codex-review.sh change|security` (see the Flow above). Use the `change-reviewer` and `security-reviewer` agents for Codex's work or when Codex can't run. Launch the session-scoped Codex plugin with `python3 -I scripts/engineering/claude-codex.py launch`.
