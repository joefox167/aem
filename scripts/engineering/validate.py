#!/usr/bin/env python3
"""Validate portable skill discovery and synchronize a standalone repository checkout."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LOCK = Path(".agents/engineering-lock.json")
PROVENANCE = Path(".agents/skill-sources.json")
SHARED = (
    PROVENANCE, Path("docs/engineering/workflow.md"), Path("docs/engineering/runtime.md"),
    Path("docs/engineering/execplan-template.md"), Path("PLANS.md"),
    Path("scripts/tests/test_engineering.py"), Path("scripts/engineering/task.py"), Path("scripts/engineering/integrate.py"), Path("scripts/engineering/validate.py"),
    Path("scripts/engineering/claude-codex.py"), Path("scripts/engineering/codex-plugin.json"),
)
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def digest(path):
    if path.is_symlink():
        return {"link": os.readlink(path)}
    if not path.is_file():
        raise ValueError(f"missing managed file: {path}")
    return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "executable": bool(path.stat().st_mode & 0o111)}


def skill_files(root):
    records = json.loads((root / PROVENANCE).read_text())
    paths = []
    for name, source in sorted(records.items()):
        if not NAME.fullmatch(name) or len(name) > 64:
            raise ValueError(f"invalid skill name: {name}")
        skill = Path(".agents/skills") / name
        path = root / skill
        if not path.is_dir() or path.is_symlink():
            raise ValueError(f"{name}: canonical skill directory is missing or linked")
        adapter = Path(".claude/skills") / name
        link = root / adapter
        if not link.is_symlink() or os.readlink(link) != f"../../.agents/skills/{name}":
            raise ValueError(f"{name}: Claude discovery link has drifted")
        paths.append(adapter)
        entry = path / "SKILL.md"
        text = entry.read_text()
        match = re.fullmatch(r"---\n(.*?)\n---\n\s*(\S.*)", text, re.S)
        fields = yaml.safe_load(match[1]) if match else None
        if not isinstance(fields, dict) or fields.get("name") != name:
            raise ValueError(f"{name}: invalid skill discovery metadata")
        description = fields.get("description")
        if not isinstance(description, str) or not description.strip() or len(description) > 1024:
            raise ValueError(f"{name}: description must have 1–1024 characters")
        if fields.keys() - {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}:
            raise ValueError(f"{name}: provider-specific front matter in shared skill")
        if source.get("license") and (fields.get("license") != source["license"] or not (path / "LICENSE").is_file()):
            raise ValueError(f"{name}: missing license evidence")
        for file in path.rglob("*"):
            if file.is_symlink():
                raise ValueError(f"linked content inside canonical skill: {file}")
            if file.is_file():
                paths.append(file.relative_to(root))
    for adapter in (root / ".claude/skills").iterdir():
        if adapter.is_symlink() and adapter.name not in records:
            raise ValueError(f"unregistered Claude adapter: {adapter.name}")
    for skill in (root / ".agents/skills").iterdir():
        if skill.name not in records and ((skill / "SKILL.md").exists() or skill.is_symlink()):
            raise ValueError(f"unregistered Codex skill: {skill.name}")
    return paths


def manifest(root):
    if "@AGENTS.md" not in (root / "CLAUDE.md").read_text().splitlines():
        raise ValueError("CLAUDE.md must import AGENTS.md")
    paths = (*SHARED, *skill_files(root))
    return {file.as_posix(): digest(root / file) for file in sorted(paths)}


def write_copy(source, dest, target, expected):
    path = target / dest
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as stage:
        temp = Path(stage) / path.name
        if "link" in expected:
            temp.symlink_to(expected["link"], target_is_directory=True)
        else:
            shutil.copy2(source / dest, temp)
        temp.replace(path)


def compare(root, other, write):
    expected = manifest(root)
    lock = other / LOCK
    if not write:
        if manifest(other) != expected or json.loads(lock.read_text()) != expected:
            raise ValueError("vendored harness differs from its authoritative source")
        return
    old = json.loads(lock.read_text()) if lock.is_file() else {}
    for name in old.keys() | expected.keys():
        path = other / name
        if any(parent.is_symlink() for parent in path.parents if parent != other):
            raise ValueError(f"refusing to write through linked parent: {path}")
        if path.exists() or path.is_symlink():
            actual = digest(path)
            if actual not in (old.get(name), expected.get(name)):
                raise ValueError(f"refusing to overwrite local changes: {path}")
    for name in sorted(old.keys() - expected.keys()):
        path = other / name
        path.unlink(missing_ok=True)
        parent = path.parent
        if parent.parent == other / ".agents/skills" and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
    for name, info in expected.items():
        write_copy(root, Path(name), other, info)
    with tempfile.TemporaryDirectory(dir=lock.parent) as stage:
        pending = Path(stage) / lock.name
        pending.write_text(json.dumps(expected, indent=2, sort_keys=True) + "\n")
        pending.replace(lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path, help="compare canonical source with the downstream checkout")
    parser.add_argument("--write", action="store_true", help="update the downstream checkout, preserving local edits")
    args = parser.parse_args()
    if args.write and not args.compare:
        parser.error("--write requires --compare")
    try:
        lock = ROOT / LOCK
        if args.compare:
            other = args.compare.resolve()
            if lock.exists() or other == ROOT or not (other / ".git").exists():
                raise ValueError("synchronize from the canonical checkout to a different Git checkout")
            compare(ROOT, other, args.write)
        else:
            actual = manifest(ROOT)
            if lock.exists() and json.loads(lock.read_text()) != actual:
                raise ValueError("vendored harness differs from its lock; synchronize from k8_cluster")
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"Engineering harness: {error}", file=sys.stderr)
        return 1
    print("Engineering harness: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
