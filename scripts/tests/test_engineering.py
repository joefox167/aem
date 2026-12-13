"""Regression checks for worktree ownership and exact-revision integration."""

import fcntl
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASK = ROOT / "scripts/engineering/task.py"
REVIEW = runpy.run_path(str(ROOT / "scripts/engineering/integrate.py"))["review_gate"]


class WorktreeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo space"
        self.root.mkdir()
        self.env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        self.git(self.root, "init", "-q", "-b", "main")
        self.git(self.root, "config", "user.email", "fixture@example.invalid")
        self.git(self.root, "config", "user.name", "Fixture")
        (self.root / "plan.md").write_text("# Test\n\n## Acceptance criteria\n\n- keep results isolated\n")
        (self.root / ".gitignore").write_text("scratch\n")
        self.git(self.root, "add", ".")
        self.git(self.root, "commit", "-qm", "spec")

    def git(self, path, *args):
        return subprocess.check_output(["git", "-C", str(path), *args], env=self.env, text=True).strip()

    def task(self, *args, error=None):
        command = [sys.executable, "-I", str(TASK), "--repo", str(self.root), *args]
        result = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=5)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def create(self, task_id, scope, *args, error=None):
        path = self.task("create", task_id, "--owner", "codex:a", "--base", "main",
                         "--spec", "plan.md", "--approval", "Fixture owner", "--owns", scope, *args, error=error)
        return Path(path)

    def test_ownership_lease_handoff_and_dirty_cleanup(self):
        path = self.create("first", "folder")
        self.create("overlap", "folder/example", error="overlaps")
        second = self.create("second", "folder-other", "--depends", "first")
        self.assertNotEqual(path, second)
        self.task("run", "second", "--owner", "codex:a", "--", "true", error="dependencies await integration")
        self.task("run", "first", "--owner", "claude:b", "--", "true", error="assigned to codex:a")
        lock = self.root / ".git/engineering-tasks/writer-first.lock"
        with lock.open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            for action in ("run", "handoff", "clean"):
                extra = {"run": ("--", "true"), "handoff": ("--to", "claude:b", "--note", "plan"),
                         "clean": ("--abandon",)}[action]
                self.task(action, "first", "--owner", "codex:a", *extra, error="active writer")
        self.task("handoff", "first", "--owner", "codex:a", "--to", "claude:b", "--note", "plan")
        command = (
            'import os; from pathlib import Path; assert os.environ["KUBECONFIG"] == "/dev/null"; '
            'Path("scratch").write_text(os.environ["TASK_RUNTIME_DIR"])'
        )
        self.task("run", "first", "--owner", "claude:b", "--", sys.executable, "-c", command)
        self.task("clean", "first", "--owner", "claude:b", "--abandon", error="ignored changes")
        (path / "scratch").unlink()
        (path / "untracked").write_text("keep")
        self.task("clean", "first", "--owner", "claude:b", "--abandon", error="untracked")
        self.assertTrue((path / "untracked").exists())
        (path / "untracked").unlink()
        self.task("clean", "first", "--owner", "claude:b", "--abandon")
        self.assertFalse(path.exists())
        self.assertTrue(self.git(self.root, "rev-parse", "task/first"))

    def test_merge_command_follows_exact_head_and_required_checks(self):
        self.git(self.root, "remote", "add", "origin", "git@github.com:fixture/repo.git")
        base = self.git(self.root, "rev-parse", "HEAD")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "codex work", "-m",
                 "Co-Authored-By: Codex <noreply@openai.com>")
        head = self.git(self.root, "rev-parse", "HEAD")
        config = self.root / ".agents"
        config.mkdir()
        (config / "integration.json").write_text(json.dumps({
            "repository": "fixture/repo", "base": "main", "method": "--merge",
            "required_checks": ["validate"],
        }))
        evidence = self.root / "evidence.json"
        evidence.write_text(json.dumps({
            "head": head, "verification": "fixture", "implementer": "codex", "risk": "high",
            "reviews": [{"head": head, "verdict": "pass", "provider": "claude",
                         "independent": True, "evidence": "fixture"}],
        }))
        commands = self.root / "commands"
        commands.mkdir()
        fake = commands / "gh"
        fake.write_text(
            f"#!{sys.executable}\n"
            "import json, os, pathlib, sys\n"
            "command = sys.argv[2]\n"
            "if command == 'view':\n"
            f"    print(json.dumps(dict(headRefOid={head!r}, baseRefOid={base!r}, baseRefName='main', "
            "state='OPEN', isDraft=False, mergeStateStatus='CLEAN')))\n"
            "elif command == 'checks':\n"
            "    print(json.dumps([dict(name='validate', bucket=os.environ['FIXTURE_CHECK'])]))\n"
            "elif command == 'merge':\n"
            "    pathlib.Path('merge.json').write_text(json.dumps(sys.argv[1:]))\n"
        )
        fake.chmod(0o755)
        argv = [sys.executable, "-I", str(ROOT / "scripts/engineering/integrate.py"),
                "1", "--evidence", str(evidence)]
        env = dict(self.env, PATH=str(commands) + os.pathsep + self.env["PATH"], FIXTURE_CHECK="pass")
        missing = subprocess.run(argv, cwd=self.root, env=env, text=True, capture_output=True, timeout=5)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("no passing verify record", missing.stderr)
        record = self.root / ".git/claude-reviews" / head
        record.mkdir(parents=True)
        (record / "verify").write_text("PASS\n")
        reviews = subprocess.run(argv, cwd=self.root, env=env, text=True, capture_output=True, timeout=5)
        self.assertIn("no passing change-reviewer record", reviews.stderr)   # even though evidence says codex
        (record / "change-reviewer").write_text("PASS\nprovider: codex\n")
        (record / "security-reviewer").write_text("PASS\nprovider: claude\n")
        same = subprocess.run(argv, cwd=self.root, env=env, text=True, capture_output=True, timeout=5)
        self.assertIn("change-reviewer", same.stderr)   # Codex reviewing Codex's work
        self.assertIn("not from the other provider", same.stderr)
        for name in ("change-reviewer", "security-reviewer"):
            (record / name).write_text("PASS\nprovider: claude\n")
        env = dict(self.env, PATH=str(commands) + os.pathsep + self.env["PATH"])
        for check, mutate in (("pass", False), ("pending", True), ("pass", True)):
            process = subprocess.run(argv + (["--merge"] if mutate else []), cwd=self.root,
                                     env=dict(env, FIXTURE_CHECK=check), text=True,
                                     capture_output=True, timeout=5)
            self.assertEqual(process.returncode, int(check != "pass"), process.stderr)
            self.assertEqual((self.root / "merge.json").exists(), check == "pass" and mutate)
        flags = json.loads((self.root / "merge.json").read_text())
        self.assertEqual(flags, ["pr", "merge", "1", "--repo", "fixture/repo",
                                 "--match-head-commit", head, "--merge"])

    def test_review_scope_and_squash(self):
        path = self.create("scoped", "deliverable")
        (path / "deliverable").write_text("change\n")
        (path / "outside").write_text("outside\n")
        self.git(path, "add", ".")
        self.git(path, "commit", "-qm", "outside scope")
        freeze = ("freeze", "scoped", "--owner", "codex:a", "--evidence", "local verification")
        self.task(*freeze, error="outside task ownership")
        self.git(path, "rm", "-q", "outside")
        self.git(path, "commit", "-qm", "restore scope")
        reviewed = self.task(*freeze)
        self.task("run", "scoped", "--owner", "codex:a", "--", "true", error="frozen")
        self.task("clean", "scoped", "--owner", "codex:a", "--into", "main", error="merge-base")
        self.git(self.root, "merge", "--squash", "-q", reviewed)
        self.git(self.root, "commit", "-qm", "integrated fixture")
        self.task("clean", "scoped", "--owner", "codex:a", "--squash", "main")
        record = json.loads(self.task("show", "scoped"))
        self.assertEqual(record["closed_as"], "integrated")
        self.assertEqual(record["review_head"], reviewed)


class SkillTests(unittest.TestCase):
    def test_drift_and_missing_manifest(self):
        validate = runpy.run_path(str(ROOT / "scripts/engineering/validate.py"))["skill_files"]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(ROOT / ".agents", root / ".agents", symlinks=True)
            shutil.copytree(ROOT / ".claude/skills", root / ".claude/skills", symlinks=True)
            adapter = root / ".claude/skills/resolve-bug"
            adapter.unlink()
            adapter.symlink_to("../../.agents/skills/handoff")
            with self.assertRaisesRegex(ValueError, "resolve-bug: Claude discovery link"):
                validate(root)
            adapter.unlink()
            adapter.symlink_to("../../.agents/skills/resolve-bug")
            (root / ".agents/skills/resolve-bug/SKILL.md").write_text("# Empty")
            with self.assertRaisesRegex(ValueError, "resolve-bug: invalid"):
                validate(root)


class ReviewTests(unittest.TestCase):
    def test_requires_independent_cross_provider_exact_head_pass(self):
        head = "a" * 40
        review = {"head": head, "provider": "codex", "independent": True,
                  "verdict": "pass", "evidence": "fixture-review-output"}
        evidence = {"head": head, "implementer": "claude", "risk": "high",
                    "verification": "fixture-verification-output", "reviews": [review]}
        REVIEW(evidence, head)
        with self.assertRaisesRegex(ValueError, "current PR head"):
            REVIEW(evidence, "b" * 40)
        review["provider"] = "claude"
        with self.assertRaisesRegex(ValueError, "other provider"):
            REVIEW(evidence, head)
        evidence["risk"] = "routine"
        REVIEW(evidence, head)
        review["verdict"] = "blocked"
        with self.assertRaisesRegex(ValueError, "must pass"):
            REVIEW(evidence, head)


if __name__ == "__main__":
    unittest.main()
