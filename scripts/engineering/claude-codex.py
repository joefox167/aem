#!/usr/bin/env python3
"""Launch Claude with the pinned OpenAI plugin and its optional Stop hook removed."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def prepare(lock, cache):
    source = cache / lock["revision"]
    if not (source / ".git").is_dir():
        # Stage the fetch separately so interrupted or concurrent fetches cannot publish a partial clone.
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            repo = Path(temp) / "repo"
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            git("-C", str(repo), "fetch", "-q", "--depth=1", lock["repository"], lock["revision"])
            git("-C", str(repo), "checkout", "--detach", "-q", "FETCH_HEAD")
            if git("-C", str(repo), "rev-parse", "HEAD") != lock["revision"]:
                raise ValueError("unexpected OpenAI plugin revision")
            try:
                repo.rename(source)
            except OSError:
                if not (source / ".git").is_dir():
                    raise
    if (git("-C", str(source), "rev-parse", "HEAD") != lock["revision"]
            or git("-C", str(source), "status", "--porcelain", "--untracked-files=all", "--ignored=matching")):
        raise ValueError(f"cached OpenAI plugin source has changed: {source}")
    upstream = source / "plugins/codex"
    manifest = json.loads((upstream / ".claude-plugin/plugin.json").read_text())
    if manifest["name"] != "codex" or manifest["version"] != lock["version"]:
        raise ValueError("OpenAI plugin manifest does not match its pin")
    return upstream


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("launch", "check", "setup"))
    parser.add_argument("claude_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        root = Path(git("rev-parse", "--show-toplevel"))
        common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir"))
        pin = Path(__file__).with_name("codex-plugin.json")
        cache = common / "engineering-tasks" / "plugin"
        cache.mkdir(parents=True, mode=0o700, exist_ok=True)
        upstream = prepare(json.loads(pin.read_text()), cache)
        with tempfile.TemporaryDirectory(prefix="session-", dir=cache) as temp:
            plugin = Path(temp) / "codex"
            shutil.copytree(upstream, plugin)
            hooks_file = plugin / "hooks/hooks.json"
            hooks = json.loads(hooks_file.read_text())
            removed = hooks["hooks"].pop("Stop", None)
            if not removed or any(event not in {"SessionStart", "SessionEnd"} for event in hooks["hooks"]):
                raise ValueError("upstream hook layout changed; review the new release")
            hooks_file.write_text(json.dumps(hooks, indent=2) + "\n")
            # Version managers can give Node a different PATH than the launcher's shell.
            # Keep Node, the plugin, and the calling shell on the same Codex executable.
            bindir = Path(temp) / "bin"
            bindir.mkdir()
            codex = shutil.which("codex")
            if not codex:
                raise ValueError("Codex is missing from PATH")
            node = subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip()
            (bindir / "node").symlink_to(node)
            (bindir / "codex").symlink_to(codex)
            env = dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ["PATH"])
            if args.mode == "check":
                return subprocess.call(["claude", "plugin", "validate", str(plugin)], cwd=root)
            if args.mode == "setup":
                command = ["node", str(plugin / "scripts/codex-companion.mjs"), "setup", "--json"]
                result = subprocess.run(command, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                        text=True, capture_output=True, timeout=30)
                if result.returncode:
                    raise ValueError("plugin readiness check failed")
                status = json.loads(result.stdout)
                print(f"Node {status['node']['detail']}")
                print(status["codex"]["detail"])
                print(f"Codex authentication ready: {status['auth']['loggedIn']}")
                print("Plugin Stop hook omitted by the launcher")
                return 0 if status["ready"] else 1
            extra = args.claude_args
            if extra[:1] == ["--"]:
                extra = extra[1:]
            return subprocess.call(["claude", "--plugin-dir", str(plugin), *extra], cwd=root, env=env)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"claude-codex: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
