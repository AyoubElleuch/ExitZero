"""Minimal unit tests for 5-step code extraction."""

from __future__ import annotations

from backend.extract import extract_code


def test_extract_code_variants() -> None:
    prose_two = "Here is a draft:\n```python\ndef wrong(): pass\n```\nFinal:\n```python\ndef right(x):\n    return x + 1\n```\n"
    code, method = extract_code(prose_two)
    assert method == "fence" and code is not None and "def right" in code

    unclosed = "```python\ndef partial(x):\n    return x"
    code, method = extract_code(unclosed)
    assert method == "fence_unclosed" and code is not None and "def partial" in code

    js = '{"files": {"solution.py": "def from_json():\\n    return 1"}}'
    code, method = extract_code(js)
    assert method == "json" and code is not None and "def from_json" in code

    raw = "def raw_fn():\n    return 42\n"
    code, method = extract_code(raw)
    assert method == "raw" and code is not None and "def raw_fn" in code

    code, method = extract_code("Just plain prose with no code.")
    assert code is None and method == "none"
