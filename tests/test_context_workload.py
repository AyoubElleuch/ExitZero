"""Tests for fixed context-length workload padding."""

from __future__ import annotations

from backend.prompts import CHARS_PER_TOKEN_EST, build_context_padding, build_messages


def test_context_padding_zero_is_empty():
    assert build_context_padding(0) == ""
    assert build_context_padding(-100) == ""


def test_context_padding_deterministic_and_sized():
    p1 = build_context_padding(1000)
    p2 = build_context_padding(1000)
    assert p1 == p2
    assert len(p1) >= 1000 * CHARS_PER_TOKEN_EST
    assert "<reference_codebase_context>" in p1
    assert "</reference_codebase_context>" in p1


def test_build_messages_with_context_tokens():
    prompt = "Implement add(a, b)."
    msgs = build_messages(prompt, context_tokens=2000)
    assert len(msgs) == 2
    assert msgs[1]["content"].endswith(prompt)
    assert len(msgs[1]["content"]) >= 1800 * CHARS_PER_TOKEN_EST
