"""Scan all git-tracked files for leaked secrets, local paths, or leftover export temps."""

from __future__ import annotations

import getpass
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

SECRET_RES = [
    re.compile(r"sk-or-[A-Za-z0-9_-]{10,}"),
    re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"),
    re.compile(r"(?:ghp_|gho_|ghs_|github_pat_)[A-Za-z0-9_]{16,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]

SKIP_DOCS = {"PLAN.md", "ARCHITECTURE.md", "TASKS.md", "DEMO.md"}


def main() -> int:
    replays_dir = PROJECT_ROOT / "frontend" / "public" / "replays"
    if replays_dir.exists():
        leftovers = [p.name for p in replays_dir.iterdir() if p.name.startswith((".tmp-", ".bak-"))]
        if leftovers:
            print(f"FAIL: leftover temp dirs in replays/: {leftovers}")
            return 1

    tracked = subprocess.check_output(["git", "ls-files"], cwd=str(PROJECT_ROOT), text=True).splitlines()
    user = getpass.getuser().lower()
    hits: list[str] = []

    for rel in tracked:
        if rel in SKIP_DOCS or rel.startswith("tests/"):
            continue
        p = PROJECT_ROOT / rel
        if not p.is_file() or p.stat().st_size > 5 * 1024 * 1024:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pat in SECRET_RES:
            if pat.search(text):
                hits.append(f"{rel}: matched secret pattern")
        if len(user) >= 4 and f"users\\{user}" in text.lower():
            hits.append(f"{rel}: contains local Windows user path")
        if len(user) >= 4 and f"users/{user}" in text.lower():
            hits.append(f"{rel}: contains local POSIX user path")

    if hits:
        for h in hits:
            print("FAIL:", h)
        return 1
    print(f"Public tree audit OK ({len(tracked)} tracked files scanned, 0 leaks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
