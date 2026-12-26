"""Cache-friendly prompt builders for initial generation, repair, and review triage."""

from __future__ import annotations

from typing import Any

from backend.pack import TaskSpec

SYSTEM_PROMPT_TEMPLATE = (
    "You are an expert Python engineer implementing a single self-contained module `solution.py`.\n"
    "Rules:\n"
    "- Output ONLY one complete ```python code block. No prose, no explanations, no markdown outside that block.\n"
    "- Pure Python standard library only. Do NOT import os, sys, subprocess, pathlib, socket, urllib, requests,\n"
    "  httpx, ctypes, pytest, threading, multiprocessing, importlib, builtins, shutil, glob, or io.\n"
    "- Do NOT use eval, exec, compile, __import__, or open. Do NOT inspect or modify files, tests, or environment.\n"
    "- Implement ONLY the requested API in solution.py (you may define private helper functions/classes).\n"
    "- Respect exact boundary conditions, exception types, and return types stated in the specification."
)


def build_initial_user_prompt(spec: TaskSpec, prompt_options: dict[str, bool]) -> str:
    """Build stateless initial generation user prompt."""
    parts = [
        f"Task: {spec.title} (`{spec.task_id}`)",
        "",
        "Specification:",
        spec.prompt.strip(),
    ]
    if prompt_options.get("sig", True):
        parts += [
            "",
            "Required signature:",
            "```python",
            spec.signature.strip(),
            "```",
        ]
    parts += [
        "",
        "Respond with only a single ```python code block containing the full contents of `solution.py`.",
    ]
    return "\n".join(parts)


def build_repair_user_prompt(
    spec: TaskSpec,
    prev_code: str,
    failure_summaries: list[dict[str, Any]],
    pytest_output: str,
    prompt_options: dict[str, bool],
) -> str:
    """Build stateless repair user prompt with real failure feedback."""
    parts = [
        f"Task: {spec.title} (`{spec.task_id}`)",
        "",
        "Specification:",
        spec.prompt.strip(),
    ]
    if prompt_options.get("sig", True):
        parts += [
            "",
            "Required signature:",
            "```python",
            spec.signature.strip(),
            "```",
        ]
    parts += [
        "",
        "Previous `solution.py`:",
        "```python",
        prev_code.strip(),
        "```",
        "",
        "Failures from previous attempt:",
    ]
    for f in failure_summaries:
        parts.append(f"- {f['test_name']} ({f['reason']}): {f.get('message') or 'failed'}")

    if prompt_options.get("trace", True) and pytest_output.strip():
        tail_lines = pytest_output.strip().splitlines()[-35:]
        excerpt = "\n".join(tail_lines)[-2000:]
        parts += [
            "",
            "Pytest traceback excerpt:",
            "```text",
            excerpt,
            "```",
        ]

    parts += [
        "",
        "Fix `solution.py` so ALL 4 tests pass while keeping already-passing behavior. "
        "Output ONLY the complete updated file in one ```python code block.",
    ]
    return "\n".join(parts)


def build_messages(user_prompt: str) -> list[dict[str, str]]:
    """Return stateless [system, user] messages with byte-identical system prefix."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT_TEMPLATE},
        {"role": "user", "content": user_prompt},
    ]


def build_review_triage_messages(failed_summaries: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Build concise 1-call orchestrator review triage prompt for unresolved failures."""
    lines = ["Summarize the unresolved test failures below in JSON: {\"summary\": \"...\", \"root_causes\": [{\"task_id\": \"...\", \"summary\": \"...\"}]}."]
    for item in failed_summaries:
        lines.append(f"- {item['task_id']}: {item['passed']}/4 passed; errors={item['errors']}")
    return [
        {"role": "system", "content": "You are a concise engineering reviewer. Reply with valid JSON only."},
        {"role": "user", "content": "\n".join(lines)},
    ]
