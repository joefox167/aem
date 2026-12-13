# Engineering workflow

Start at the Git root. Read `AGENTS.md` and the relevant architecture, conventions, ADRs and runbooks. Use the existing GitHub issue or PR when one is available. A root `<topic>-plan.md` is the durable local record for significant work. Link an existing ticket instead of opening a duplicate. Agents may create and update PRs and issues for their own work.

## Lifecycle

1. Discover requirements from the owner, existing interfaces and current behavior.
2. Write one specification with requirement IDs, observable acceptance criteria, exclusions and constraints.
3. Describe the architecture, alternatives, failure modes and rollback. Use an ADR for significant decisions.
4. Give the other provider the proposal and original artifacts for independent design review when the architecture is significant.
5. Resolve confirmed design findings and record human approval of significant decisions before implementing them.
6. Order implementation milestones by dependency with their expected checks.
7. Assign each concurrent task an ID, writer, Git branch, isolated directory and explicit file scope.
8. Implement in small increments with a failing regression or contract check first where practical.
9. Freeze the reviewed revision. Get independent cross-provider implementation review for substantial changes and high-risk implementations. Give the reviewer the artifacts without the author's review conclusions.
10. Verify and repair confirmed findings. Allow up to three repair/re-review cycles by default, then report unresolved issues and wait for direction.
11. Run `scripts/verify.sh --all` and link the command results to the exact revision and acceptance criteria. Check the required CI jobs at the integration revision.
12. Either agent can merge an eligible PR once its independent reviews and required CI pass. Significant design and rollout decisions still need the recorded human approval from step 5. A direct push to `main` is allowed once the exact commit has passing verify, change-reviewer and security-reviewer records (ADR 0005). Live cluster mutations outside Git require explicit authorization.

Straightforward local fixes can use one agent, a brief acceptance note, and the relevant deterministic checks. Cross-service interfaces, persistent data, routing/exposure, auth/RBAC, secrets, dependency migrations, deployment and gate changes merit independent review. Any provider may own the design, implementation or review. Use only as many agents as the task requires.

## Task registry and worktrees

Use `scripts/engineering/task.py` from either repository or pass `--repo /path/to/repo` before the command. Git must contain the approved specification as a Markdown file with an Acceptance criteria heading. `--spec-ref` can name a separate local revision if the spec lives on a planning branch. The approval reference names the human decision, and the issue or plan holds the decision text. Multiple `--owns` flags reserve literal files or directory prefixes. `--depends` may be repeated for existing task IDs whose integration must precede implementation.

```bash
scripts/engineering/task.py create issue-42 --owner claude:lane-a --base HEAD \
  --spec example-plan.md --approval 'approved plan, decision 2' \
  --issue 'GH-42' --owns src/example --owns tests/test_example.py
scripts/engineering/task.py list
scripts/engineering/task.py show issue-42
scripts/engineering/task.py run issue-42 --owner claude:lane-a -- claude
scripts/engineering/task.py freeze issue-42 --owner claude:lane-a \
  --evidence 'example-plan.md Verification, QA-42'
scripts/engineering/task.py clean issue-42 --owner claude:lane-a --into main
```

The worktree is a sibling under `<repo>.worktrees/<id>` with branch `task/<id>`. The registry and runtime are in the shared Git common directory. Separate clones need a common durable issue or plan to coordinate owners and paths. Before assigning a second task, check the issue/plan for semantic conflicts such as shared interfaces. The registry rejects overlapping paths within a clone and freeze checks all changed paths, including both sides of a rename.

Run each writer foreground through `task.py run` for the life of the session. Only the registered owner can obtain the writer lease. Keep the primary checkout for coordination. Direct edits, tools launched outside the lease, and separate clones are outside local lock enforcement. A shared Unix account is a cooperative environment. Use a separate credential-free OS/container boundary when you need enforcement against untrusted commands.

Freeze only after committing every file in the proposed snapshot. Review a frozen commit and its documented base. `reopen ID --owner OWNER` releases the freeze for repairs, after which a new exact revision needs review. Read-only reviewers can inspect the snapshot while other tasks run. For task transfer, first stop the old writer and persist a checkpoint in the plan. Then run:

```bash
scripts/engineering/task.py handoff issue-42 --owner claude:lane-a \
  --to codex:lane-a --note 'See the dated Handoff in example-plan.md'
```

Review records and logs belong in the issue, PR, plan or an approved artifact store. The Git-common registry persists on this clone and links to those records. Cleanup removes only clean, inactive, managed worktrees. `--into` verifies that the frozen commit is integrated by ancestry. If CI used a squash or rebase, use `--squash <integration-commit>` after successful integration. This requires the integrated commit to have the identical aggregate patch. Keep the worktree when equivalence cannot be verified. `--abandon` is for explicitly closing a clean unintegrated task. Branches and local evidence are retained.

## Provider tools and independent review

- **Merge-gate reviews (Codex for Claude's work).** `scripts/engineering/codex-review.sh change|security` runs the change or security review in Codex with the same rubric as the Claude reviewer agents. Codex runs read-only in a clean directory on a frozen packet (snapshot of HEAD, diff, commits, renders, pinned chart defaults), so the branch's AGENTS.md, `.codex` config and hooks are never loaded. The verdict is recorded through `review_attest.sh`: only a complete `REVIEWED: <full sha>` / `VERDICT:` footer for HEAD counts, records are written under a lock, a FAIL is final, and every report is kept and linked. The script reviews only Claude-attributed commits and refuses a branch that changes the review machinery; the guard asks before running a modified copy. The push gate and `integrate.py` require **each** review to come from the provider that did not implement the change (per commit trailers, see AGENTS.md); same-provider, mixed or unattributed ranges need human approval.
- **Claude implementation → Codex review.** Start Claude with `python3 -I scripts/engineering/claude-codex.py launch`. From the frozen worktree, run `/codex:review --wait --scope branch --base <base-sha>` or `/codex:adversarial-review --wait --scope branch --base <base-sha> <focus>`. Give the adversarial command the plan path and specific design question. For a design with no implementation diff yet, use a fresh standalone Codex session in read-only mode and pass it the plan directly.
- **Codex implementation → Claude review.** Give a fresh Claude review session the approved spec, a redacted `git diff --no-ext-diff --no-textconv <base> <review-head>` and the verification evidence. A foreground packet-only session can run `claude -p --tools "" --strict-mcp-config --mcp-config '{"mcpServers":{}}' --no-session-persistence --permission-prompts none "Review the supplied packet. Return findings with severity, location, trigger, impact and evidence." < review-packet.md`. For a large diff, use a read-only snapshot and a scoped Claude reviewer with Read/Grep/Glob. Share only approved data. Use the same exchange for design review and independent verification.
- **Standalone Codex review.** Use `codex --sandbox read-only --ask-for-approval never` in the frozen checkout. Use `codex exec --ignore-user-config --sandbox read-only` for a bounded prompt from stdin, with the packet or named local files. Native local reviewers under `.claude/agents/` and `.codex/agents/` can provide specialization for either primary workflow. Count independence by provider for required reviews.
- **Delegation and transfers.** Assign implementation to the receiving provider and give it a leased task worktree. Claude's `/codex:rescue --wait --fresh` offers bounded read-only investigation. Start a separate leased Codex writer for implementation. The plugin can transfer an authorized Claude transcript to a resumable Codex thread with `/codex:transfer`. Use the plan by default so either provider can resume without chat history or transcript disclosure. For an explicitly started plugin background job, use `/codex:status`, `/codex:result` and `/codex:cancel`. Keep the launcher open while that job is running.
- **Independent verification.** Give a fresh reviewer the spec, reviewed SHA, expected checks and observed evidence. If a check needs writes or dependency access, it runs in a separate disposable checkout or CI with isolated artifacts and a read-only source snapshot. Record the actual output and limits.
- **Orchestration.** Use foreground native CLI sessions first. Keep delegation one level deep. No review self-dispatch, recursive delegation or unattended recurring automation without explicit authorization. An SDK can help with structured events and metrics when the baseline justifies it. The CLI workflow requires no orchestration service.

Use [runtime isolation](runtime.md) before starting any development service. Plugin commands, auth and background behavior are documented upstream. [OpenAI Codex plugin](https://github.com/openai/codex-plugin-cc). [Claude Code CLI](https://code.claude.com/docs/en/cli-reference). [Codex CLI](https://developers.openai.com/codex/cli).

## Agent-led GitHub integration

Start with an open PR targeting the branch in `.agents/integration.json`. Record actual results from the independent sessions and the full local verifier for the exact head. A routine change can have a brief independent review. Substantial and high-risk changes require the opposite provider. The reviewer gives a verdict on the frozen revision and the owner links the original result. A blocking or stale review requires resolution and fresh evidence.

Create a JSON evidence file in the task runtime or approved artifact store:

```json
{
  "head": "<40-character reviewed commit SHA>",
  "implementer": "claude",
  "risk": "substantial",
  "verification": "Plan verification entry for this SHA and CI run link",
  "reviews": [
    {
      "head": "<same SHA>",
      "provider": "codex",
      "independent": true,
      "verdict": "pass",
      "evidence": "Link or path to the original reviewer result"
    }
  ]
}
```

Run `scripts/engineering/integrate.py PR --evidence PATH` to check eligibility. Add `--merge` to complete the eligible merge without a separate human confirmation. The command requires configured checks to be GitHub-required, the PR to be clean and up to date, and the server to match the reviewed head at merge time. The evidence file is a cooperative record. GitHub branch protection with current-base required checks and without bypass actors supplies the remote enforcement. `integrate.py` also requires the harness-written `verify`, `change-reviewer` and `security-reviewer` PASS records for the PR head (whatever the evidence file says), no FAIL record, and a head that contains the current base. The harness does not configure repository settings. Agents push the branch and open the PR, using a scoped GitHub CLI identity. The binary can be in PATH or in `engineering-tasks/tools/gh` under the Git common directory.
