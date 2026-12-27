"""Tests for concurrency sweep CLI helpers."""

from __future__ import annotations

import pytest

from backend.cli import format_sweep_markdown, parse_sessions_arg


def test_parse_sessions_arg():
    assert parse_sessions_arg("1,2,4") == [1, 2, 4]
    assert parse_sessions_arg("1, 2, 2, 4") == [1, 2, 4]
    with pytest.raises(ValueError):
        parse_sessions_arg("")
    with pytest.raises(ValueError):
        parse_sessions_arg("0,2")


def test_format_sweep_markdown():
    rows = [
        {
            "sessions": 1,
            "checks_passed": 72,
            "check_count": 72,
            "tasks_verified": 18,
            "task_count": 18,
            "first_pass_tasks": 16,
            "first_pass_pct": 88.9,
            "retries_used": 2,
            "wall_time_ms": 36000,
            "time_per_solved_task_ms": 2000,
            "speedup_vs_sum": 1.0,
            "tokens_total": 45000,
            "cost_usd": 0.05,
        },
        {
            "sessions": 4,
            "checks_passed": 72,
            "check_count": 72,
            "tasks_verified": 18,
            "task_count": 18,
            "first_pass_tasks": 16,
            "first_pass_pct": 88.9,
            "retries_used": 2,
            "wall_time_ms": 10000,
            "time_per_solved_task_ms": 556,
            "speedup_vs_sum": 3.6,
            "tokens_total": 45000,
            "cost_usd": 0.05,
        },
    ]
    md = format_sweep_markdown(rows, pack_id="core-72", model_id="test/model", effort="low")
    assert "| 1 | 72/72 | 18/18 | 16 (88.9%) | 2 | 36.00 | 2.00 | 1.00x | 45,000 | $0.0500 |" in md
    assert "| 4 | 72/72 | 18/18 | 16 (88.9%) | 2 | 10.00 | 0.56 | 3.60x | 45,000 | $0.0500 |" in md
