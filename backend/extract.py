"""5-step deterministic Python code extractor from LLM content strings."""

from __future__ import annotations

import ast
import json
import re
from typing import Optional

_CLOSED_FENCE_RE = re.compile(
    r"(?ms)^```[ \t]*(?:python|py)?[ \t]*\r?\n(.*?)^```[ \t]*$"
)
_OPEN_FENCE_RE = re.compile(r"(?m)^```[ \t]*(?:python|py)?[ \t]*\r?\n")


def _parses_with_def_or_class(code: str) -> bool:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for n in tree.body)


def extract_code(content: str) -> tuple[Optional[str], str]:
    """Extract Python source from LLM content.

    Returns (code_or_None, method) where method in:
    'fence' | 'fence_unclosed' | 'json' | 'raw' | 'none'.
    """
    if not content or not content.strip():
        return None, "none"

    # 1. Closed fenced blocks (check in reverse order — final answer tends to be last)
    closed_matches = list(_CLOSED_FENCE_RE.finditer(content))
    for m in reversed(closed_matches):
        body = m.group(1).strip("\r\n")
        if body and _parses_with_def_or_class(body):
            return body + "\n", "fence"

    # 2. Unclosed last fence (e.g. model truncated at max_tokens)
    open_matches = list(_OPEN_FENCE_RE.finditer(content))
    if open_matches:
        last_open = open_matches[-1]
        tail = content[last_open.end() :]
        if not re.search(r"(?m)^```[ \t]*$", tail):
            body = tail.strip("\r\n")
            if body:
                return body + "\n", "fence_unclosed"

    # 3. JSON object fallback: {"files": {"solution.py": "..."}} or {"code": "..."}
    stripped = content.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                files = obj.get("files")
                if isinstance(files, dict) and isinstance(files.get("solution.py"), str):
                    return files["solution.py"].strip("\r\n") + "\n", "json"
                if isinstance(obj.get("code"), str):
                    return obj["code"].strip("\r\n") + "\n", "json"
        except json.JSONDecodeError:
            pass

    # 4. Raw Python code fallback
    if _parses_with_def_or_class(stripped):
        return stripped + "\n", "raw"

    # 5. If closed fences existed but none parsed, return last closed fence so AST guard reports exact SyntaxError
    if closed_matches:
        body = closed_matches[-1].group(1).strip("\r\n")
        if body:
            return body + "\n", "fence"

    return None, "none"

def extract_for_language(content: str, language: str = "python") -> tuple[Optional[str], str]:
    """Preserve Python extraction; native malformed code goes to its compiler."""
    if language == "python":
        return extract_code(content)
    if language not in ("go", "typescript"):
        raise ValueError(f"unsupported source language {language}")
    if not content or not content.strip():
        return None, "none"
    label = r"(?:go|golang)" if language == "go" else r"(?:typescript|ts)"
    fences = re.compile(r"(?ms)^```[ \t]*(?:" + label + r")?[ \t]*\r?\n(.*?)^```[ \t]*$")
    for match in reversed(list(fences.finditer(content))):
        body = match.group(1).strip("\r\n")
        if body:
            return body + "\n", "fence"
    opens = list(re.finditer(r"(?m)^```[ \t]*(?:" + label + r")?[ \t]*\r?\n", content))
    if opens:
        tail = content[opens[-1].end():].strip("\r\n")
        if tail and not re.search(r"(?m)^```[ \t]*$", tail):
            return tail + "\n", "fence_unclosed"
    text = content.strip()
    if text.startswith("{") and text.endswith("}"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                files = obj.get("files")
                key = "solution.go" if language == "go" else "solution.ts"
                if isinstance(files, dict) and isinstance(files.get(key), str):
                    return files[key].strip("\r\n") + "\n", "json"
                if isinstance(obj.get("code"), str):
                    return obj["code"].strip("\r\n") + "\n", "json"
        except ValueError:
            pass
    if language == "go" and re.search(r"(?m)^package\s+solution\b", text):
        return text + "\n", "raw"
    if language == "typescript" and re.search(r"(?m)^export\s+", text):
        return text + "\n", "raw"
    return None, "none"
