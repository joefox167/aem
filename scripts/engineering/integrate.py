#!/usr/bin/env python3
"""Check review evidence and required GitHub CI before merging a reviewed PR."""

import argparse
import json
import re
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

PROVIDERS = {"claude", "codex"}
PROVIDER = runpy.run_path(str(Path(__file__).with_name("provider.py")))
SHA = re.compile(r"[0-9a-f]{40}")


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def json_command(*args):
    return json.loads(run(*args))


def review_gate(evidence, head):
    if evidence.get("head") != head or not evidence.get("verification"):
        raise ValueError("verification must cover the current PR head")
    primary = evidence.get("implementer")
    risk = evidence.get("risk")
    if primary not in PROVIDERS or risk not in {"routine", "substantial", "high"}:
        raise ValueError("record the implementing provider and risk")
    reviews = evidence.get("reviews", [])
    if not reviews or any(
        review.get("head") != head or review.get("provider") not in PROVIDERS
        or review.get("verdict") != "pass" or review.get("independent") is not True
        or not review.get("evidence") for review in reviews
    ):
        raise ValueError("all required independent reviews must pass on the current PR head")
    if risk != "routine" and not any(review["provider"] != primary for review in reviews):
        raise ValueError("substantial and high-risk changes require the other provider")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pr", type=int)
    parser.add_argument("--evidence", required=True, type=Path, help="review and local verification JSON")
    parser.add_argument("--merge", action="store_true", help="merge after all checks pass")
    args = parser.parse_args()
    try:
        root = Path(run("git", "rev-parse", "--show-toplevel"))
        config = json.loads((root / ".agents/integration.json").read_text())
        evidence = json.loads(args.evidence.read_text())
        repo = config["repository"]
        origin = run("git", "remote", "get-url", "origin")
        remote = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                              r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?", origin)
        if not remote or remote[1].lower() != repo.lower():
            raise ValueError("configured GitHub repository does not match origin")
        if config["method"] not in {"--merge", "--squash"}:
            raise ValueError("choose a supported non-bypassing merge method")
        common = Path(run("git", "rev-parse", "--path-format=absolute", "--git-common-dir"))
        gh = shutil.which("gh") or str(common / "engineering-tasks/tools/gh")
        if not Path(gh).is_file():
            raise ValueError("GitHub CLI is required in PATH or the Git-common engineering-tasks/tools directory")
        pr = str(args.pr)
        meta = json_command(gh, "pr", "view", pr, "--repo", repo, "--json",
                            "state,isDraft,baseRefName,baseRefOid,headRefOid,mergeStateStatus")
        head = meta.get("headRefOid", "")
        if (meta.get("state") != "OPEN" or meta.get("isDraft") is not False
                or meta.get("baseRefName") != config["base"]
                or meta.get("mergeStateStatus") != "CLEAN" or not SHA.fullmatch(head)):
            raise ValueError("PR must be open, current, mergeable, and target the configured branch")
        review_gate(evidence, head)
        # A merge commit must not combine the reviewed head with base commits the reviews never saw.
        if subprocess.run(["git", "merge-base", "--is-ancestor", meta.get("baseRefOid", ""), head]).returncode:
            raise ValueError("PR head does not contain the current base; rebase, re-verify and re-review")
        # Harness-written records, whatever the (self-declared) evidence file says. Each read once: verdict and provider
        # come from the same snapshot.
        records = common / "claude-reviews" / head
        texts = {}
        for name in ("verify", "change-reviewer", "security-reviewer"):
            record = records / name
            texts[name] = record.read_text() if record.is_file() else ""
            if texts[name].split("\n", 1)[0] != "PASS":
                raise ValueError(f"no passing {name} record for {head[:12]} (scripts/verify.sh --all, reviewers)")
        if any(r.is_file() and r.read_text().split("\n", 1)[0] == "FAIL" for r in records.iterdir() if r.name[0] != "."):
            raise ValueError(f"a review record for {head[:12]} is FAIL; fix and review a new commit")
        # Cross-provider per role (ADR-0006), from commit trailers and the records' provider lines.
        implementer = PROVIDER["range_provider"](f"{meta['baseRefOid']}..{head}")
        for name in ("change-reviewer", "security-reviewer"):
            provider = PROVIDER["record_provider"](texts[name])
            if implementer == "unknown" or provider in (implementer, "unknown"):
                raise ValueError(f"{name} for {head[:12]} is not from the other provider (implementer: {implementer}, "
                                 f"reviewer: {provider}); this needs human approval: push to main directly so the gate asks")
        checks = json_command(gh, "pr", "checks", pr, "--repo", repo, "--required", "--json", "name,bucket")
        if (not config["required_checks"]
                or not set(config["required_checks"]) <= {check["name"] for check in checks}
                or any(check["bucket"] != "pass" for check in checks)):
            raise ValueError("expected GitHub required checks are missing or failing")
        print(f"{repo} PR #{pr}: independent reviews, verification and required CI passed for {head}", flush=True)
        if args.merge:
            subprocess.run([gh, "pr", "merge", pr, "--repo", repo, "--match-head-commit", head,
                            config["method"]], check=True)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"integration: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
