"""Minimal unit tests for AST static guard."""

from __future__ import annotations

from backend.guard import MAX_CODE_BYTES, guard_code
from backend.pack import load_pack


def test_all_18_reference_solutions_pass_guard() -> None:
    pack = load_pack("core-72")
    for tid in pack.task_ids:
        code = pack.tasks[tid].ref_solution_file.read_text(encoding="utf-8")
        res = guard_code(code)
        assert res.ok, f"{tid} reference failed guard: {res.errors}"


def test_guard_rejects_unsafe_constructs() -> None:
    bad_cases = [
        "import os\n",
        "import subprocess\n",
        "import pytest\n",
        "from os.path import join\n",
        "from . import x\n",
        "open('secret.txt')\n",
        "eval('1+1')\n",
        "__import__('os')\n",
        "x = (1).__class__\n",
        "x = (y for y in ()).gi_frame.f_builtins\n",
        "s = '{0.__class__}'.format(1)\n",
        "x = __builtins__\n",
        "a" * (MAX_CODE_BYTES + 10),
    ]
    for snippet in bad_cases:
        res = guard_code(snippet)
        assert res.ok is False, f"Guard unexpectedly allowed: {snippet[:40]!r}"
