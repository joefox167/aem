#!/usr/bin/env python3
"""Reserve file ownership and manage isolated, single-writer Git task worktrees."""

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")


def git(cwd, *args):
    result = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return result.stdout.decode(errors="surrogateescape")


def identifier(value):
    if not IDENTIFIER.fullmatch(value):
        raise argparse.ArgumentTypeError("use 1–48 lowercase letters, digits, or hyphens")
    return value


def relative_path(value):
    path = PurePosixPath(value)
    if (not path.parts or path.is_absolute() or ".." in path.parts or ".git" in path.parts
            or path.as_posix() != value or any(ord(char) < 32 for char in value)):
        raise argparse.ArgumentTypeError("use a literal repository-relative path")
    return value


def overlaps(first, second):
    return first == second or first.startswith(second + "/") or second.startswith(first + "/")


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


@contextmanager
def lock(path, *, wait=True):
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError as error:
            raise ValueError(f"active writer for {path.stem}") from error
        yield handle


class Tasks:
    def __init__(self, cwd):
        self.cwd = cwd.resolve()
        common = Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        self.store = common / "engineering-tasks"
        self.store.mkdir(mode=0o700, exist_ok=True)
        primary = git(cwd, "worktree", "list", "--porcelain", "-z").split("\0")[0]
        primary_path = Path(primary.removeprefix("worktree "))
        self.worktrees = primary_path.with_name(primary_path.name + ".worktrees")

    def records(self):
        return [json.loads(path.read_text()) for path in sorted(self.store.glob("*.json"))]

    def get(self, task_id):
        path = self.store / f"{task_id}.json"
        if not path.is_file():
            raise ValueError(f"unknown task {task_id}")
        return json.loads(path.read_text())

    def save(self, task):
        task["updated_at"] = now()
        path = self.store / f"{task['id']}.json"
        pending = path.with_suffix(".tmp")
        with pending.open("w", encoding="utf-8") as handle:
            json.dump(task, handle, indent=2)
            handle.write("\n")
        pending.replace(path)

    def check_checkout(self, task):
        if task["status"] == "closed":
            raise ValueError("task is closed")
        path = Path(task["worktree"])
        if path.is_symlink() or not path.is_dir():
            raise ValueError("task worktree is missing or replaced")
        if (Path(git(path, "rev-parse", "--show-toplevel").rstrip("\n")) != path
                or git(path, "symbolic-ref", "--short", "HEAD").strip() != task["branch"]):
            raise ValueError("worktree or branch does not match the task record")
        common = Path(git(path, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        if common != self.store.parent:
            raise ValueError("worktree belongs to another repository")
        return path

    def create(self, args):
        base = git(self.cwd, "rev-parse", "--verify", "--end-of-options", f"{args.base}^{{commit}}").strip()
        spec_revision = git(self.cwd, "rev-parse", "--verify", "--end-of-options",
                            f"{args.spec_ref or base}^{{commit}}").strip()
        spec = git(self.cwd, "show", f"{spec_revision}:{args.spec}")
        if not re.search(r"(?im)^#{1,6} .*acceptance", spec):
            raise ValueError("specification must include acceptance criteria")
        existing = {task["id"]: task for task in self.records()}
        if args.id in existing:
            raise ValueError(f"task ID already exists: {args.id}")
        unknown = set(args.depends) - existing.keys()
        if unknown:
            raise ValueError("unknown dependencies: " + ", ".join(sorted(unknown)))
        for task in existing.values():
            if task["status"] != "closed":
                for path in args.owns:
                    if any(overlaps(path, reserved) for reserved in task["owns"]):
                        raise ValueError(f"{path} overlaps file ownership of {task['id']}")
        if self.worktrees.is_symlink():
            raise ValueError("worktree parent cannot be a symlink")
        self.worktrees.mkdir(mode=0o700, exist_ok=True)
        path = self.worktrees / args.id
        if path.exists() or path.is_symlink():
            raise ValueError(f"worktree path already exists: {path}")
        branch = f"task/{args.id}"
        git(self.cwd, "worktree", "add", "-b", branch, "--", str(path), base)
        task = {
            "id": args.id, "owner": args.owner, "branch": branch, "worktree": str(path),
            "base": base, "spec": args.spec, "spec_revision": spec_revision,
            "approval": args.approval, "issue": args.issue, "depends": args.depends,
            "owns": sorted(set(args.owns)), "status": "assigned", "evidence": [],
            "handoffs": [], "repair_cycles": 0, "created_at": now(),
        }
        self.save(task)
        print(path)

    def writer(self, task, args, handle):
        path = self.check_checkout(task)
        incomplete = [dep for dep in task["depends"]
                      if self.get(dep).get("closed_as") != "integrated"]
        if incomplete:
            raise ValueError("dependencies await integration: " + ", ".join(incomplete))
        if task["status"] not in {"assigned", "implementing"}:
            raise ValueError("task is frozen for review; reopen before editing")
        argv = args.argv
        if not argv or argv[0] != "--" or len(argv) == 1:
            raise ValueError("use run ID --owner OWNER -- COMMAND [ARG ...]")
        runtime = self.store / "runtime" / task["id"]
        for subdir in ("tmp", "artifacts", "docker", "build"):
            (runtime / subdir).mkdir(parents=True, mode=0o700, exist_ok=True)
        env = {key: os.environ[key] for key in (
            "PATH", "LANG", "LC_ALL", "TERM", "COLORTERM", "USER", "LOGNAME", "SHELL",
        ) if key in os.environ}
        env.update({
            "TMPDIR": str(runtime / "tmp"), "TASK_ARTIFACTS": str(runtime / "artifacts"),
            "TASK_BUILD_DIR": str(runtime / "build"), "TASK_RUNTIME_DIR": str(runtime),
            "TASK_ID": task["id"], "TASK_OWNER": task["owner"], "KUBECONFIG": "/dev/null",
            "DOCKER_CONFIG": str(runtime / "docker"), "GIT_TERMINAL_PROMPT": "0",
        })
        task["status"] = "implementing"
        self.save(task)
        # Keeping the file descriptor in the command keeps the lease if this launcher exits first.
        return subprocess.run(argv[1:], cwd=path, env=env, pass_fds=(handle.fileno(),)).returncode

    def freeze(self, task, evidence):
        path = self.check_checkout(task)
        if git(path, "status", "--porcelain", "--untracked-files=all"):
            raise ValueError("commit the complete review snapshot before freezing")
        head = git(path, "rev-parse", "HEAD").strip()
        git(path, "merge-base", "--is-ancestor", task["base"], head)
        changed = git(path, "diff", "--no-renames", "--name-only", "-z", task["base"], head)
        if not changed:
            raise ValueError("task has no implementation diff")
        outside = [file for file in changed.split("\0") if file and not any(
            file == scope or file.startswith(scope + "/") for scope in task["owns"])]
        if outside:
            raise ValueError("files outside task ownership: " + ", ".join(map(repr, outside)))
        task["status"] = "review"
        task["review_head"] = head
        task["evidence"].append({"head": head, "reference": evidence, "at": now()})
        self.save(task)
        print(head)

    def clean(self, task, args):
        path = self.check_checkout(task)
        if self.cwd == path or path in self.cwd.parents:
            raise ValueError("run clean from a different worktree")
        if git(path, "status", "--porcelain", "--untracked-files=all", "--ignored=matching"):
            raise ValueError("worktree contains tracked, untracked, or ignored changes")
        if args.into or args.squash:
            ref = args.into or args.squash
            integration = git(self.cwd, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()
            head = git(path, "rev-parse", "HEAD").strip()
            if task["status"] != "review" or task.get("review_head") != head:
                raise ValueError("freeze the exact review commit first")
            if args.into:
                git(self.cwd, "merge-base", "--is-ancestor", head, integration)
            else:
                flags = ("--binary", "--full-index", "--no-renames", "--no-ext-diff", "--no-textconv")
                candidate = git(self.cwd, "diff", *flags, task["base"], head)
                integrated = git(self.cwd, "diff", *flags, f"{integration}^", integration)
                if candidate != integrated:
                    raise ValueError("squash commit patch differs from the frozen task")
            task["integration"] = integration
        git(self.cwd, "worktree", "remove", "--", str(path))
        task["status"] = "closed"
        task["closed_as"] = "integrated" if args.into or args.squash else "abandoned"
        self.save(task)
        print(f"Removed {path}; retained {task['branch']} and evidence")


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("create")
    create.add_argument("id", type=identifier)
    create.add_argument("--owner", required=True)
    create.add_argument("--base", required=True)
    create.add_argument("--spec", required=True, type=relative_path)
    create.add_argument("--spec-ref")
    create.add_argument("--approval", required=True, help="recorded human approval reference")
    create.add_argument("--issue", help="existing issue URL or durable ticket reference")
    create.add_argument("--depends", action="append", type=identifier, default=[])
    create.add_argument("--owns", required=True, action="append", type=relative_path)
    sub.add_parser("list")
    show = sub.add_parser("show")
    show.add_argument("id", type=identifier)
    for name in ("run", "handoff", "freeze", "reopen", "clean"):
        action = sub.add_parser(name)
        action.add_argument("id", type=identifier)
        action.add_argument("--owner", required=True)
        if name == "run":
            # parse_known_args collects an explicit -- COMMAND after the owner flags.
            continue
        if name == "handoff":
            action.add_argument("--to", required=True)
            action.add_argument("--note", required=True)
        if name == "freeze":
            action.add_argument("--evidence", required=True)
        if name == "clean":
            condition = action.add_mutually_exclusive_group(required=True)
            condition.add_argument("--into", help="integration ref containing the reviewed commit")
            condition.add_argument("--squash", help="integration commit with an identical aggregate patch")
            condition.add_argument("--abandon", action="store_true", help="close while preserving the branch")
    args, extra = parser.parse_known_args()
    if extra and (args.action != "run" or extra[0] != "--"):
        parser.error("unexpected arguments: " + " ".join(extra))
    args.argv = extra
    return args


def main():
    args = arguments()
    try:
        tasks = Tasks(args.repo)
        registry = tasks.store / "registry.lock"
        if args.action in {"create", "list", "show"}:
            with lock(registry):
                if args.action == "create":
                    tasks.create(args)
                else:
                    records = tasks.records() if args.action == "list" else tasks.get(args.id)
                    print(json.dumps(records, indent=2))
            return 0
        with lock(tasks.store / f"writer-{args.id}.lock", wait=False) as lease:
            with lock(registry):
                task = tasks.get(args.id)
                if task["owner"] != args.owner:
                    raise ValueError(f"task is assigned to {task['owner']}")
                tasks.check_checkout(task)
                if args.action == "handoff":
                    task["handoffs"].append({"from": args.owner, "to": args.to,
                                             "note": args.note, "at": now()})
                    task["owner"] = args.to
                    tasks.save(task)
                elif args.action == "freeze":
                    tasks.freeze(task, args.evidence)
                elif args.action == "reopen":
                    if task["status"] != "review":
                        raise ValueError("only a frozen review snapshot can be reopened")
                    if task.get("repair_cycles", 0) >= 3:
                        raise ValueError("default repair budget exhausted; record unresolved findings")
                    task["repair_cycles"] = task.get("repair_cycles", 0) + 1
                    task["status"] = "assigned"
                    task.pop("review_head")
                    tasks.save(task)
                elif args.action == "clean":
                    tasks.clean(task, args)
            if args.action == "run":
                return tasks.writer(task, args, lease)
        return 0
    except (OSError, ValueError) as error:
        print(f"task: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
