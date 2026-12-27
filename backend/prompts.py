"""Cache-friendly prompt builders for initial generation, repair, and review triage."""

from __future__ import annotations

from typing import Any

from backend.pack import TaskSpec
from backend.native import RUNNER_NAMES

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


def system_prompt(language: str = "python") -> str:
    if language == "python":
        return SYSTEM_PROMPT_TEMPLATE
    if language == "go":
        return ("Implement a single standalone Go file solution.go, package solution, using only the Go standard library. "
                "Return exactly one go code block containing the entire file. Implement the exact requested API; "
                "do not inspect tests, files or environment, use networking or start external processes.")
    if language == "typescript":
        return ("Implement a standalone TypeScript file solution.ts with exact exports and strict typing. "
                "Return exactly one typescript code block containing the entire file. No dependencies or Node-specific APIs; "
                "do not inspect tests, files or environment, use networking or start external processes.")
    raise ValueError(f"unsupported language {language}")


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
            f"```{spec.language}",
            spec.signature.strip(),
            "```",
        ]
    parts += [
        "",
        f"Respond with only a single ```{spec.language} code block containing the full contents of `{spec.entry_file}`.",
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
            f"```{spec.language}",
            spec.signature.strip(),
            "```",
        ]
    parts += [
        "",
        f"Previous `{spec.entry_file}`:",
        f"```{spec.language}",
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
            "Pytest traceback excerpt:" if spec.language == "python" else f"{RUNNER_NAMES[spec.language]} output excerpt:",
            "```text",
            excerpt,
            "```",
        ]

    parts += [
        "",
        f"Fix `{spec.entry_file}` so ALL 4 tests pass while keeping already-passing behavior. "
        f"Output ONLY the complete updated file in one ```{spec.language} code block.",
    ]
    return "\n".join(parts)


CHARS_PER_TOKEN_EST = 4


def build_context_padding(target_tokens: int) -> str:
    """Generate deterministic synthetic codebase reference context sized to ~target_tokens.

    Designed for fixed 100K / 256K context-length stress benchmarks (KV-cache friendly,
    reproducible across runs and concurrent sessions).
    """
    if target_tokens <= 0:
        return ""
    target_chars = target_tokens * CHARS_PER_TOKEN_EST
    header = (
        "<reference_codebase_context>\n"
        "# Synthetic repository reference context for fixed context-length benchmarking.\n"
        "# Focus on the Task Specification at the end of this prompt.\n\n"
    )
    footer = "\n</reference_codebase_context>\n\n"
    chunks: list[str] = [header]
    total_len = len(header) + len(footer)
    idx = 0
    while total_len < target_chars:
        block = (
            f"# --- module: pkg/service_{idx:04d}.py ---\n"
            f"class ServiceNode{idx:04d}:\n"
            f'    """Deterministic reference service node {idx:04d} for context-length evaluation."""\n'
            f"    VERSION = {idx % 97 + 1}\n"
            f"    def __init__(self, key: str, limit: int = {(idx % 16 + 1) * 64}) -> None:\n"
            f"        self.key = key\n"
            f"        self.limit = limit\n"
            f"        self.state = {{'id': {idx}, 'active': True, 'retries': 0}}\n"
            f"    def compute_digest(self, payload: str) -> int:\n"
            f"        acc = {idx * 31 + 7}\n"
            f"        for ch in payload:\n"
            f"            acc = (acc * 131 + ord(ch)) & 0xFFFFFFFF\n"
            f"        return acc % max(1, self.limit)\n\n"
        )
        chunks.append(block)
        total_len += len(block)
        idx += 1
    chunks.append(footer)
    return "".join(chunks)


def build_messages(user_prompt: str, language: str = "python", *, context_tokens: int = 0) -> list[dict[str, str]]:
    """Return stateless [system, user] messages with byte-identical system prefix."""
    sys_prompt = system_prompt(language)
    if context_tokens > 0:
        base_tokens = (len(sys_prompt) + len(user_prompt)) // CHARS_PER_TOKEN_EST
        pad_tokens = max(0, context_tokens - base_tokens)
        if pad_tokens > 0:
            user_prompt = build_context_padding(pad_tokens) + user_prompt
    return [
        {"role": "system", "content": sys_prompt},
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
