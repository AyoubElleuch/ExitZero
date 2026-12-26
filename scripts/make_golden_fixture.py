"""Deterministic generator for tests/fixtures/reducer_golden.json.

Covers all 25 event types, retry pass arc, guard rejection, timeout, llm_error,
throttle, budget_exceeded, non-fatal run_error, and clean-room review regression
resulting in checks_passed == 67 and tasks_verified == 1.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.events import EVENT_TYPES, validate_event
from backend.state import fold_events

TASK_DEFS = [
    ("token_bucket", "Token bucket rate limiter", "RATE-LIMIT"),
    ("sliding_window", "Sliding window counter", "RATE-LIMIT"),
    ("ttl_kv", "TTL key-value store", "CACHE"),
    ("lru_ttl", "LRU + TTL cache", "CACHE"),
    ("csv_nested", "RFC 4180 CSV parser", "PARSER"),
    ("cron_next", "5-field cron next-fire", "CRON"),
    ("expr_eval", "Arithmetic expression evaluator", "PARSER"),
    ("topo_sort", "Deterministic topological sort", "GRAPH"),
    ("intervals", "Interval merge & subtract", "INTERVALS"),
    ("retry_policy", "Exponential backoff & jitter", "RETRY"),
    ("json_patch", "RFC 6902 JSON Patch", "JSON-PATCH"),
    ("semver", "SemVer 2.0 & ranges", "SEMVER"),
    ("fsm", "Finite state machine", "FSM"),
    ("md_table", "Markdown table parser", "MARKDOWN"),
    ("mvcc_kv", "Snapshot MVCC KV store", "MVCC"),
    ("bloom", "Bloom filter", "BLOOM"),
    ("haversine", "Haversine geo-index", "GEO"),
    ("config_merge", "Layered config merge", "CONFIG"),
]


def build_golden() -> dict[str, Any]:
    run_id = "20261226-143000-0001"
    model = "deepseek/deepseek-v4.1-flash-1214:floor"
    base_dt = datetime.datetime(2026, 12, 26, 14, 30, 0, tzinfo=datetime.timezone.utc)

    tasks_meta = [
        {
            "task_id": tid,
            "title": title,
            "tag": tag,
            "test_names": [f"test_{tid}_{j}" for j in range(1, 5)],
        }
        for tid, title, tag in TASK_DEFS
    ]

    events: list[dict[str, Any]] = []
    stage = "live"

    def emit(ev_type: str, t_ms: int, data: dict[str, Any]) -> None:
        nonlocal stage
        if ev_type == "stage_changed":
            stage = data["stage"]
        elif ev_type == "run_completed":
            stage = "done" if data["status"] == "completed" else data["status"]
        ts = (
            (base_dt + datetime.timedelta(milliseconds=t_ms))
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
        raw = {
            "v": 1,
            "seq": len(events) + 1,
            "run_id": run_id,
            "ts": ts,
            "t_ms": t_ms,
            "stage": stage,
            "type": ev_type,
            "data": data,
        }
        events.append(validate_event(raw))

    emit(
        "run_started",
        0,
        {
            "pack_id": "core-72",
            "pack_version": "1.0.0",
            "pack_hash": "sha256:golden0001",
            "models": {"executor": model, "orchestrator": None},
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
                model: {
                    "input_per_m": 0.02,
                    "output_per_m": 0.1,
                    "cache_read_per_m": 0.018,
                    "cache_write_per_m": None,
                    "context_length": 1048576,
                    "source": "fallback_snapshot",
                }
            },
            "runner": {"platform": "win32", "python_version": "3.10.11", "pytest_version": "8.3.4"},
            "tasks": tasks_meta,
            "baseline_run_id": None,
        },
    )

    emit("stage_changed", 10, {"stage": "spawn", "reason": "spawning 10 lanes"})
    queue_order = [t["task_id"] for t in tasks_meta]
    emit(
        "plan_created",
        20,
        {
            "policy": "lpt_history",
            "orchestrator_kind": "local_scheduler",
            "queue_order": queue_order,
            "assignments": [{"lane_id": f"exec-{i+1:02d}", "task_id": queue_order[i]} for i in range(10)],
            "estimated_durations_ms": {tid: 5000 for tid in queue_order},
            "history_source_runs": 0,
            "duration_ms": 5,
        },
    )
    for i in range(10):
        emit(
            "worker_spawned",
            30 + i,
            {"worker_id": f"exec-{i+1:02d}", "lane_index": i, "model": model, "effort": "low"},
        )
    emit("stage_changed", 50, {"stage": "run", "reason": "dispatching tasks"})

    # --- Task 0 (token_bucket) on exec-01: R1 fails 2/4, R2 passes 4/4 ---
    t0 = tasks_meta[0]
    emit("task_assigned", 100, {"worker_id": "exec-01", "task_id": t0["task_id"], "tag": t0["tag"], "queue_depth": 17, "lane_task_index": 0})
    emit("worker_status", 110, {"worker_id": "exec-01", "task_id": t0["task_id"], "status": "running", "phase": "generating", "attempt": 1, "detail": "R1 gen"})
    emit("llm_call_started", 120, {"call_id": "call-0001-a1", "worker_id": "exec-01", "task_id": t0["task_id"], "purpose": "code", "attempt": 1, "model": model, "base_url_host": "openrouter.ai", "effort": "low", "max_output_tokens": 4096})
    emit("worker_progress", 300, {"call_id": "call-0001-a1", "worker_id": "exec-01", "task_id": t0["task_id"], "streamed_chars": 640, "streamed_reasoning_chars": 120, "chars_per_sec": 355.5})
    emit("llm_call_finished", 500, {"call_id": "call-0001-a1", "worker_id": "exec-01", "task_id": t0["task_id"], "purpose": "code", "attempt": 1, "model": model, "ok": True, "provider_request_id": "gen-golden-1", "latency_ms": 380, "ttft_ms": 120, "tokens": {"input": 500, "output": 300, "cached_input": 0, "reasoning": 40}, "cost_usd": 0.00004, "cost_source": "provider_reported", "finish_reason": "stop", "http_retries": 0, "param_fallbacks": [], "error_summary": None})
    emit("cost_updated", 505, {"cost_usd_total": 0.00004, "cost_by_model": {model: 0.00004}, "tokens": {"input": 500, "output": 300, "cached_input": 0, "reasoning": 40, "total": 800}, "llm_calls": 1, "exact_cost_ratio": 1.0, "budget_usd": 2.0, "active_llm_limit": 10})
    emit("code_generated", 510, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 1, "code_ref": "artifacts/tasks/token_bucket/attempt_1/code.py", "code_bytes": 640, "sha256": "a" * 64, "extract_method": "fence", "ast_guard_passed": True, "ast_guard_errors": []})
    emit("worker_status", 520, {"worker_id": "exec-01", "task_id": t0["task_id"], "status": "running", "phase": "testing", "attempt": 1, "detail": "R1 pytest"})
    emit("check_started", 530, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 1, "suite": "attempt", "tests": [{"check_index": j, "test_name": t0["test_names"][j]} for j in range(4)], "timeout_s": 15.0, "pid": 4001})
    for j in range(2):
        emit("check_passed", 600 + j, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 1, "suite": "attempt", "check_index": j, "test_name": t0["test_names"][j], "outcome": "passed", "duration_ms": 3, "pytest_exit_code": 1})
    for j in range(2, 4):
        emit("check_failed", 600 + j, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 1, "suite": "attempt", "check_index": j, "test_name": t0["test_names"][j], "reason": "assertion", "outcome": "failed", "duration_ms": 4, "pytest_exit_code": 1, "message": 'File "C:\\Users\\alice\\Music\\ExitZero\\runs\\r1\\solution.py": AssertionError'})
    emit("pytest_finished", 610, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 1, "suite": "attempt", "exit_code": 1, "timed_out": False, "duration_ms": 80, "passed_count": 2, "failed_count": 2, "output_ref": "artifacts/tasks/token_bucket/attempt_1/pytest_output.txt", "stdout_tail": "2 failed, 2 passed"})
    emit("attempt_finished", 615, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 1, "passed_count": 2, "failed_count": 2, "total_checks": 4, "outcome": "failed", "duration_ms": 515})
    emit("retry_scheduled", 620, {"worker_id": "exec-01", "task_id": t0["task_id"], "failed_attempt": 1, "next_attempt": 2, "reason": "failed", "failing_tests": t0["test_names"][2:], "delay_ms": 0})
    emit("worker_status", 630, {"worker_id": "exec-01", "task_id": t0["task_id"], "status": "running", "phase": "repairing", "attempt": 2, "detail": "R2 repair"})
    emit("llm_call_started", 640, {"call_id": "call-0001-a2", "worker_id": "exec-01", "task_id": t0["task_id"], "purpose": "repair", "attempt": 2, "model": model, "base_url_host": "openrouter.ai", "effort": "low", "max_output_tokens": 4096})
    emit("llm_call_finished", 900, {"call_id": "call-0001-a2", "worker_id": "exec-01", "task_id": t0["task_id"], "purpose": "repair", "attempt": 2, "model": model, "ok": True, "provider_request_id": "gen-golden-2", "latency_ms": 260, "ttft_ms": 90, "tokens": {"input": 700, "output": 320, "cached_input": 400, "reasoning": 30}, "cost_usd": 0.000045, "cost_source": "provider_reported", "finish_reason": "stop", "http_retries": 0, "param_fallbacks": [], "error_summary": None})
    emit("cost_updated", 905, {"cost_usd_total": 0.000085, "cost_by_model": {model: 0.000085}, "tokens": {"input": 1200, "output": 620, "cached_input": 400, "reasoning": 70, "total": 1820}, "llm_calls": 2, "exact_cost_ratio": 1.0, "budget_usd": 2.0, "active_llm_limit": 10})
    emit("code_generated", 910, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 2, "code_ref": "artifacts/tasks/token_bucket/attempt_2/code.py", "code_bytes": 700, "sha256": "b" * 64, "extract_method": "fence", "ast_guard_passed": True, "ast_guard_errors": []})
    emit("check_started", 920, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 2, "suite": "attempt", "tests": [{"check_index": j, "test_name": t0["test_names"][j]} for j in range(4)], "timeout_s": 15.0, "pid": 4002})
    for j in range(4):
        emit("check_passed", 980 + j, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 2, "suite": "attempt", "check_index": j, "test_name": t0["test_names"][j], "outcome": "passed", "duration_ms": 2, "pytest_exit_code": 0})
    emit("pytest_finished", 990, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 2, "suite": "attempt", "exit_code": 0, "timed_out": False, "duration_ms": 70, "passed_count": 4, "failed_count": 0, "output_ref": "artifacts/tasks/token_bucket/attempt_2/pytest_output.txt", "stdout_tail": "4 passed"})
    emit("attempt_finished", 995, {"worker_id": "exec-01", "task_id": t0["task_id"], "attempt": 2, "passed_count": 4, "failed_count": 0, "total_checks": 4, "outcome": "passed", "duration_ms": 355})
    emit("task_finished", 1000, {"task_id": t0["task_id"], "worker_id": "exec-01", "status": "verified", "passed": 4, "total_checks": 4, "verified": True, "attempts_used": 2, "total_cost_usd": 0.000085, "total_tokens": 1820, "duration_ms": 900})

    # --- Task 1 (sliding_window) on exec-02: R1 passes 4/4, later fails 1 test in clean-room review ---
    t1 = tasks_meta[1]
    emit("task_assigned", 1050, {"worker_id": "exec-02", "task_id": t1["task_id"], "tag": t1["tag"], "queue_depth": 16, "lane_task_index": 0})
    emit("check_started", 1100, {"worker_id": "exec-02", "task_id": t1["task_id"], "attempt": 1, "suite": "attempt", "tests": [{"check_index": 4 + j, "test_name": t1["test_names"][j]} for j in range(4)], "timeout_s": 15.0, "pid": 4003})
    for j in range(4):
        emit("check_passed", 1150 + j, {"worker_id": "exec-02", "task_id": t1["task_id"], "attempt": 1, "suite": "attempt", "check_index": 4 + j, "test_name": t1["test_names"][j], "outcome": "passed", "duration_ms": 2, "pytest_exit_code": 0})
    emit("attempt_finished", 1160, {"worker_id": "exec-02", "task_id": t1["task_id"], "attempt": 1, "passed_count": 4, "failed_count": 0, "total_checks": 4, "outcome": "passed", "duration_ms": 110})
    emit("task_finished", 1170, {"task_id": t1["task_id"], "worker_id": "exec-02", "status": "verified", "passed": 4, "total_checks": 4, "verified": True, "attempts_used": 1, "total_cost_usd": 0.00004, "total_tokens": 800, "duration_ms": 120})

    # --- Task 2 (ttl_kv) on exec-03: R1 guard_rejected, R2 timeout, R3 llm_error + throttle ---
    t2 = tasks_meta[2]
    emit("task_assigned", 1200, {"worker_id": "exec-03", "task_id": t2["task_id"], "tag": t2["tag"], "queue_depth": 15, "lane_task_index": 0})
    emit("llm_throttled", 1220, {"worker_id": "exec-03", "model": model, "scope": "http_429", "retry_after_ms": 500, "http_attempt": 1, "concurrency_limit": 7, "message": "429 throttle"})
    emit("code_generated", 1250, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 1, "code_ref": "artifacts/tasks/ttl_kv/attempt_1/code.py", "code_bytes": 120, "sha256": "c" * 64, "extract_method": "fence", "ast_guard_passed": False, "ast_guard_errors": ["Forbidden import: os"]})
    for j in range(4):
        emit("check_failed", 1260 + j, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 1, "suite": "attempt", "check_index": 8 + j, "test_name": t2["test_names"][j], "reason": "guard_rejected", "outcome": "guard_rejected", "duration_ms": 0, "pytest_exit_code": None, "message": "Forbidden import: os"})
    emit("attempt_finished", 1270, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 1, "passed_count": 0, "failed_count": 4, "total_checks": 4, "outcome": "guard_rejected", "duration_ms": 70})
    emit("check_started", 1300, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 2, "suite": "attempt", "tests": [{"check_index": 8 + j, "test_name": t2["test_names"][j]} for j in range(4)], "timeout_s": 2.0, "pid": 4004})
    for j in range(4):
        emit("check_failed", 1350 + j, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 2, "suite": "attempt", "check_index": 8 + j, "test_name": t2["test_names"][j], "reason": "timeout", "outcome": "timeout", "duration_ms": 2000, "pytest_exit_code": -1, "message": "pytest timed out"})
    emit("pytest_finished", 1360, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 2, "suite": "attempt", "exit_code": -1, "timed_out": True, "duration_ms": 2000, "passed_count": 0, "failed_count": 4, "output_ref": "artifacts/tasks/ttl_kv/attempt_2/pytest_output.txt", "stdout_tail": "TIMEOUT"})
    emit("attempt_finished", 1365, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 2, "passed_count": 0, "failed_count": 4, "total_checks": 4, "outcome": "timeout", "duration_ms": 65})
    emit("llm_call_started", 1380, {"call_id": "call-0003-a3", "worker_id": "exec-03", "task_id": t2["task_id"], "purpose": "repair", "attempt": 3, "model": model, "base_url_host": "openrouter.ai", "effort": "low", "max_output_tokens": 4096})
    emit("llm_call_finished", 1420, {"call_id": "call-0003-a3", "worker_id": "exec-03", "task_id": t2["task_id"], "purpose": "repair", "attempt": 3, "model": model, "ok": False, "provider_request_id": None, "latency_ms": 40, "ttft_ms": None, "tokens": {"input": 0, "output": 0, "cached_input": 0, "reasoning": 0}, "cost_usd": 0.0, "cost_source": "unavailable", "finish_reason": None, "http_retries": 4, "param_fallbacks": [], "error_summary": "HTTP 503"})
    for j in range(4):
        emit("check_failed", 1430 + j, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 3, "suite": "attempt", "check_index": 8 + j, "test_name": t2["test_names"][j], "reason": "llm_error", "outcome": "llm_error", "duration_ms": 0, "pytest_exit_code": None, "message": "HTTP 503"})
    emit("attempt_finished", 1440, {"worker_id": "exec-03", "task_id": t2["task_id"], "attempt": 3, "passed_count": 0, "failed_count": 4, "total_checks": 4, "outcome": "llm_error", "duration_ms": 60})
    emit("task_finished", 1450, {"task_id": t2["task_id"], "worker_id": "exec-03", "status": "failed", "passed": 0, "total_checks": 4, "verified": False, "attempts_used": 3, "total_cost_usd": 0.0, "total_tokens": 0, "duration_ms": 250})

    # --- Tasks 3..17 (15 tasks * 4 = 60 checks) pass R1 cleanly, plus exercise budget_exceeded & run_error ---
    base_t = 1500
    for idx in range(3, 18):
        tm = tasks_meta[idx]
        wid = f"exec-{(idx % 10) + 1:02d}"
        emit("task_assigned", base_t, {"worker_id": wid, "task_id": tm["task_id"], "tag": tm["tag"], "queue_depth": max(0, 17 - idx), "lane_task_index": idx // 10})
        for j in range(4):
            emit("check_passed", base_t + 10 + j, {"worker_id": wid, "task_id": tm["task_id"], "attempt": 1, "suite": "attempt", "check_index": idx * 4 + j, "test_name": tm["test_names"][j], "outcome": "passed", "duration_ms": 2, "pytest_exit_code": 0})
        emit("attempt_finished", base_t + 20, {"worker_id": wid, "task_id": tm["task_id"], "attempt": 1, "passed_count": 4, "failed_count": 0, "total_checks": 4, "outcome": "passed", "duration_ms": 20})
        emit("task_finished", base_t + 25, {"task_id": tm["task_id"], "worker_id": wid, "status": "failed" if idx >= 3 else "verified", "passed": 4, "total_checks": 4, "verified": False, "attempts_used": 1, "total_cost_usd": 0.0, "total_tokens": 0, "duration_ms": 25})
        base_t += 30

    # Exercise budget_exceeded and non-fatal run_error so all 25 event types appear in fixture
    emit("budget_exceeded", base_t + 10, {"budget_usd": 2.0, "spent_usd": 2.0, "pending_task_ids": []})
    emit("run_error", base_t + 20, {"message": "non-fatal notice", "fatal": False})

    # --- Review stage: Task 0 clean-room OK, Task 1 clean-room REGRESSION (1 check fails -> 67 passed, 1 verified) ---
    emit("stage_changed", base_t + 50, {"stage": "review", "reason": "clean-room re-verification"})
    emit("review_started", base_t + 60, {"candidate_task_ids": [t0["task_id"], t1["task_id"]], "clean_room": True, "llm_review_enabled": False, "orchestrator_model": None})
    emit("review_task_result", base_t + 100, {"task_id": t0["task_id"], "clean_room_ok": True, "clean_room_passed": 4, "exit_code": 0, "timed_out": False, "duration_ms": 40, "output_tail": "4 passed"})
    emit("check_failed", base_t + 120, {"worker_id": None, "task_id": t1["task_id"], "attempt": 1, "suite": "review", "check_index": 7, "test_name": t1["test_names"][3], "reason": "assertion", "outcome": "failed", "duration_ms": 3, "pytest_exit_code": 1, "message": "clean-room regression"})
    emit("review_task_result", base_t + 130, {"task_id": t1["task_id"], "clean_room_ok": False, "clean_room_passed": 3, "exit_code": 1, "timed_out": False, "duration_ms": 30, "output_tail": "1 failed, 3 passed"})
    emit("review_completed", base_t + 150, {"clean_room_ok_tasks": 1, "total_candidates": 2, "tasks_verified_total": 1, "orchestrator_summary": None, "root_causes": [], "duration_ms": 90, "orchestrator_cost_usd": 0.0})

    # Retire lanes
    for i in range(10):
        emit("worker_status", base_t + 160 + i, {"worker_id": f"exec-{i+1:02d}", "task_id": None, "status": "done", "phase": "idle", "attempt": 0, "detail": "done"})

    emit("stage_changed", base_t + 200, {"stage": "done", "reason": "run completed"})
    prefix_bytes = b"".join(
        json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        for e in events
    )
    prefix_sha = hashlib.sha256(prefix_bytes).hexdigest()
    emit(
        "run_completed",
        base_t + 210,
        {
            "status": "completed",
            "wall_time_ms": base_t + 210,
            "sum_task_durations_ms": 1645,
            "speedup_vs_sum": round(1645 / (base_t + 210), 8),
            "checks_passed": 67,
            "tasks_verified": 1,
            "task_count": 18,
            "first_pass_tasks": 0,
            "retries_used": 3,
            "retry_success_tasks": 1,
            "cost_usd": 0.000085,
            "tokens": {"input": 1200, "output": 620, "cached_input": 400, "reasoning": 70, "total": 1820},
            "llm_calls": 2,
            "events_sha256": prefix_sha,
        },
    )

    seen_types = {e["type"] for e in events}
    assert seen_types == set(EVENT_TYPES), f"Missing event types: {set(EVENT_TYPES) - seen_types}"

    expected = fold_events(events)
    return {"events": events, "expected": expected}


def main() -> int:
    golden = build_golden()
    out_path = PROJECT_ROOT / "tests" / "fixtures" / "reducer_golden.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(golden, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    passed = sum(1 for c in golden["expected"]["checks"] if c["status"] == "passed")
    verified = sum(1 for t in golden["expected"]["tasks"].values() if t["verified"])
    print(f"Wrote {out_path} ({len(golden['events'])} events, checks_passed={passed}, tasks_verified={verified})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
