"""Minimal unit tests for the 25-event Pydantic v2 contract."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.events import EVENT_TYPES, validate_event


def _env(ev_type: str, data: dict, seq: int = 1, t_ms: int = 0, stage: str = "run") -> dict:
    return {
        "v": 1,
        "seq": seq,
        "run_id": "20261226-143012-a7f2",
        "ts": "2026-12-26T14:30:12.104Z",
        "t_ms": t_ms,
        "stage": stage,
        "type": ev_type,
        "data": data,
    }


SAMPLE_DATA: dict[str, dict] = {
    "run_started": {
        "pack_id": "core-72",
        "pack_version": "1.0.0",
        "pack_hash": "sha256:abc",
        "models": {"executor": "deepseek/deepseek-v4.1-flash-1214:floor", "orchestrator": None},
        "config": {
            "lane_count": 10,
            "concurrency_cap": 10,
            "effort": "low",
            "max_output_tokens": 4096,
            "budget_usd": 2.0,
            "max_attempts": 3,
            "pytest_timeout_s": 15.0,
            "llm_review": False,
            "cache_ttl": "5m",
            "prompt_options": {"spec": True, "sig": True, "trace": True},
        },
        "pricing_snapshot": {
            "deepseek/deepseek-v4.1-flash-1214:floor": {
                "input_per_m": 0.02,
                "output_per_m": 0.1,
                "cache_read_per_m": 0.018,
                "cache_write_per_m": None,
                "context_length": 1048576,
                "source": "fallback_snapshot",
            }
        },
        "runner": {"platform": "win32", "python_version": "3.10.11", "pytest_version": "8.3.4"},
        "tasks": [
            {
                "task_id": "token_bucket",
                "title": "Token bucket",
                "tag": "RATE-LIMIT",
                "test_names": ["test_a", "test_b", "test_c", "test_d"],
            }
        ],
        "baseline_run_id": None,
    },
    "stage_changed": {"stage": "spawn", "reason": "starting lanes"},
    "plan_created": {
        "policy": "lpt_history",
        "orchestrator_kind": "local_scheduler",
        "queue_order": ["token_bucket"],
        "assignments": [{"lane_id": "exec-01", "task_id": "token_bucket"}],
        "estimated_durations_ms": {"token_bucket": 5000},
        "history_source_runs": 0,
        "duration_ms": 2,
    },
    "worker_spawned": {
        "worker_id": "exec-01",
        "lane_index": 0,
        "model": "deepseek/deepseek-v4.1-flash-1214:floor",
        "effort": "low",
    },
    "task_assigned": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "tag": "RATE-LIMIT",
        "queue_depth": 7,
        "lane_task_index": 0,
    },
    "worker_status": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "status": "running",
        "phase": "generating",
        "attempt": 1,
        "detail": "R1 generate",
    },
    "llm_call_started": {
        "call_id": "call-0001-a1",
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "purpose": "code",
        "attempt": 1,
        "model": "deepseek/deepseek-v4.1-flash-1214:floor",
        "base_url_host": "openrouter.ai",
        "effort": "low",
        "max_output_tokens": 4096,
    },
    "worker_progress": {
        "call_id": "call-0001-a1",
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "streamed_chars": 400,
        "streamed_reasoning_chars": 120,
        "chars_per_sec": 500.0,
    },
    "llm_call_finished": {
        "call_id": "call-0001-a1",
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "purpose": "code",
        "attempt": 1,
        "model": "deepseek/deepseek-v4.1-flash-1214:floor",
        "ok": True,
        "provider_request_id": "gen-123",
        "latency_ms": 900,
        "ttft_ms": 250,
        "tokens": {"input": 500, "output": 300, "cached_input": 100, "reasoning": 40},
        "cost_usd": 0.00004,
        "cost_source": "provider_reported",
        "finish_reason": "stop",
        "http_retries": 0,
        "param_fallbacks": [],
        "error_summary": None,
    },
    "llm_throttled": {
        "worker_id": "exec-01",
        "model": "deepseek/deepseek-v4.1-flash-1214:floor",
        "scope": "http_429",
        "retry_after_ms": 1000,
        "http_attempt": 1,
        "concurrency_limit": 7,
        "message": "rate limited",
    },
    "code_generated": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "attempt": 1,
        "code_ref": "artifacts/tasks/token_bucket/attempt_1/code.py",
        "code_bytes": 1200,
        "sha256": "deadbeef",
        "extract_method": "fence",
        "ast_guard_passed": True,
        "ast_guard_errors": [],
    },
    "check_started": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "attempt": 1,
        "suite": "attempt",
        "tests": [{"check_index": 0, "test_name": "test_a"}],
        "timeout_s": 15.0,
        "pid": 1234,
    },
    "check_passed": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "attempt": 1,
        "suite": "attempt",
        "check_index": 0,
        "test_name": "test_a",
        "outcome": "passed",
        "duration_ms": 3,
        "pytest_exit_code": 0,
    },
    "check_failed": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "attempt": 1,
        "suite": "attempt",
        "check_index": 1,
        "test_name": "test_b",
        "reason": "assertion",
        "outcome": "failed",
        "duration_ms": 4,
        "pytest_exit_code": 1,
        "message": "AssertionError",
    },
    "pytest_finished": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "attempt": 1,
        "suite": "attempt",
        "exit_code": 1,
        "timed_out": False,
        "duration_ms": 500,
        "passed_count": 3,
        "failed_count": 1,
        "output_ref": "artifacts/tasks/token_bucket/attempt_1/pytest_output.txt",
        "stdout_tail": "1 failed, 3 passed",
    },
    "attempt_finished": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "attempt": 1,
        "passed_count": 3,
        "failed_count": 1,
        "total_checks": 4,
        "outcome": "failed",
        "duration_ms": 1400,
    },
    "retry_scheduled": {
        "worker_id": "exec-01",
        "task_id": "token_bucket",
        "failed_attempt": 1,
        "next_attempt": 2,
        "reason": "failed",
        "failing_tests": ["test_b"],
        "delay_ms": 0,
    },
    "task_finished": {
        "task_id": "token_bucket",
        "worker_id": "exec-01",
        "status": "verified",
        "passed": 4,
        "total_checks": 4,
        "verified": True,
        "attempts_used": 2,
        "total_cost_usd": 0.0001,
        "total_tokens": 1200,
        "duration_ms": 3000,
    },
    "cost_updated": {
        "cost_usd_total": 0.0001,
        "cost_by_model": {"deepseek/deepseek-v4.1-flash-1214:floor": 0.0001},
        "tokens": {"input": 500, "output": 300, "cached_input": 100, "reasoning": 40, "total": 800},
        "llm_calls": 1,
        "exact_cost_ratio": 1.0,
        "budget_usd": 2.0,
        "active_llm_limit": 10,
    },
    "budget_exceeded": {"budget_usd": 2.0, "spent_usd": 2.01, "pending_task_ids": ["bloom"]},
    "review_started": {
        "candidate_task_ids": ["token_bucket"],
        "clean_room": True,
        "llm_review_enabled": False,
        "orchestrator_model": None,
    },
    "review_task_result": {
        "task_id": "token_bucket",
        "clean_room_ok": True,
        "clean_room_passed": 4,
        "exit_code": 0,
        "timed_out": False,
        "duration_ms": 200,
        "output_tail": "4 passed",
    },
    "review_completed": {
        "clean_room_ok_tasks": 1,
        "total_candidates": 1,
        "tasks_verified_total": 1,
        "orchestrator_summary": None,
        "root_causes": [],
        "duration_ms": 250,
        "orchestrator_cost_usd": 0.0,
    },
    "run_completed": {
        "status": "completed",
        "wall_time_ms": 4000,
        "sum_task_durations_ms": 4000,
        "speedup_vs_sum": 1.0,
        "checks_passed": 4,
        "tasks_verified": 1,
        "task_count": 1,
        "first_pass_tasks": 0,
        "retries_used": 1,
        "retry_success_tasks": 1,
        "cost_usd": 0.0001,
        "tokens": {"input": 500, "output": 300, "cached_input": 100, "reasoning": 40, "total": 800},
        "llm_calls": 1,
        "events_sha256": "0" * 64,
    },
    "run_error": {"message": "boom", "fatal": True},
}


def test_all_25_event_types_validate() -> None:
    assert len(EVENT_TYPES) == 25
    assert set(SAMPLE_DATA.keys()) == set(EVENT_TYPES)
    for idx, ev_type in enumerate(EVENT_TYPES, start=1):
        out = validate_event(_env(ev_type, SAMPLE_DATA[ev_type], seq=idx, t_ms=idx * 10))
        assert out["type"] == ev_type
        assert out["seq"] == idx


def test_invalid_payloads_rejected() -> None:
    with pytest.raises(ValidationError):
        validate_event(_env("stage_changed", {"stage": "run", "reason": "ok", "extra": 1}))
    with pytest.raises(ValidationError):
        bad = dict(SAMPLE_DATA["check_passed"])
        del bad["check_index"]
        validate_event(_env("check_passed", bad))
    with pytest.raises(ValidationError):
        validate_event(_env("stage_changed", {"stage": "run", "reason": "ok"}, t_ms=-1))
    with pytest.raises(ValidationError):
        validate_event(_env("unknown_event", {}))
