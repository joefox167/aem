#!/usr/bin/env python3
"""Which provider implemented a commit range, and which provider wrote a review record (ADR-0006 cross-provider rule).

Implementer: every commit in the range must carry exactly one provider's Co-Authored-By trailer, in the exact form from
AGENTS.md, and all commits must agree. Anything else is "unknown". Review records name their provider on a
`provider:` line written by review_attest.sh; a record without one is "unknown".

    provider.py range <rev-range>     print claude|codex|unknown for the commits in the range
"""

import re
import subprocess
import sys

IDENTITIES = {
    "claude": re.compile(r"Claude(?: [^<>\n]+)? <noreply@anthropic\.com>"),
    "codex": re.compile(r"Codex(?: [^<>\n]+)? <noreply@openai\.com>"),
}
SEP = "@@commit@@"


def commit_providers(trailer_blocks):
    """trailer_blocks: one string per commit, its Co-Authored-By values one per line."""
    kinds = set()
    for block in trailer_blocks:
        found = {name for line in block.splitlines() for name, rx in IDENTITIES.items() if rx.fullmatch(line.strip())}
        kinds.add(found.pop() if len(found) == 1 else "unknown")
    return kinds.pop() if len(kinds) == 1 else "unknown"


def range_provider(rev_range, cwd="."):
    out = subprocess.run(["git", "-C", cwd, "log", f"--format={SEP}%(trailers:key=Co-Authored-By,valueonly)", rev_range],
                         capture_output=True, text=True, timeout=10)
    if out.returncode != 0:
        return "unknown"
    blocks = out.stdout.split(SEP)[1:]
    return commit_providers(blocks) if blocks else "unknown"


def record_provider(text):
    m = re.search(r"^provider: (claude|codex)$", text, re.M)
    return m.group(1) if m else "unknown"


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "range":
        print(range_provider(sys.argv[2]))
    else:
        sys.exit(__doc__)
