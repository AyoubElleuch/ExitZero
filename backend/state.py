"""Pure deterministic Python RunState reducer (mirrored 1:1 in frontend/src/state/reducer.ts)."""

from __future__ import annotations

import copy
from typing import Any, Optional


def r8(x: float) -> float:
    """Normalize float to 8 decimal places and eliminate -0.0."""
    val = round(float(x), 8)
    return 0.0 if val == 0.0 else val


def initial_state() -> dict[str, Any]:
    """Return an empty RunState with every field explicitly present."""
    return {
        "run_id": None,
        "status": "running",
        "stage": "live",
        "last_seq": 0,
        "t_ms": 0,
        "config": None,
        "check_count": 0,
        "task_count": 0,
        "tasks": {},
        "checks": [],
        "lanes": [],
        "attempts": {},
        "cost": {
            "cost_usd_total": 0.0,
            "cost_by_model": {},
            "tokens": {
                "input": 0,
                "output": 0,
                "cached_input": 0,
                "reasoning": 0,
                "total": 0,
            },
            "llm_calls": 0,
            "exact_cost_ratio": 1.0,
            "budget_usd": 0.0,
            "active_llm_limit": 0,
        },
        "wall_time_ms": None,
        "sum_task_durations_ms": 0,
        "speedup_vs_sum": None,
        "review": {
            "active": False,
            "clean_room_ok": 0,
            "total_reviewed": 0,
            "total_to_review": 0,
            "orchestrator_summary": None,
            "root_causes": [],
            "duration_ms": None,
        },
        "review_by_task": {},
        "lane_segments": {},
        "active_calls": {},
        "recent_calls": [],
        "plan": None,
        "totals": None,
        "log": [],
        "ticker": [],
    }


def _open_lane_segment(state: dict[str, Any], lane_id: str, t_ms: int, phase: str, status: str) -> None:
    segs = state["lane_segments"].setdefault(lane_id, [])
    if segs and segs[-1]["to_t_ms"] is None:
        if segs[-1]["phase"] == phase and segs[-1]["status"] == status:
            return
        segs[-1]["to_t_ms"] = t_ms
    segs.append(
        {
            "from_t_ms": t_ms,
            "to_t_ms": None,
            "phase": phase,
            "status": status,
        }
    )


def _find_lane(state: dict[str, Any], worker_id: Optional[str]) -> Optional[dict[str, Any]]:
    if not worker_id:
        return None
    for lane in state["lanes"]:
        if lane["lane_id"] == worker_id:
            return lane
    return None


def _resolve_check_idx(state: dict[str, Any], task_id: str, test_name: str, hint_idx: Optional[int]) -> Optional[int]:
    checks = state["checks"]
    if hint_idx is not None and 0 <= hint_idx < len(checks):
        c = checks[hint_idx]
        if c["task_id"] == task_id and c["test_name"] == test_name:
            return hint_idx
    for c in checks:
        if c["task_id"] == task_id and c["test_name"] == test_name:
            return c["index"]
    return None


def format_log_line(ev: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Pure deterministic log line formatter mirrored in TypeScript."""
    t = ev["type"]
    d = ev["data"]
    seq = ev["seq"]
    t_ms = ev["t_ms"]

    text: Optional[str] = None
    level = "info"
    task_id: Optional[str] = d.get("task_id")

    if t == "plan_created":
        text = f"plan {d['policy']} · {len(d['queue_order'])} tasks queued ({d['duration_ms']}ms)"
    elif t == "stage_changed":
        if d["stage"] == "spawn":
            text = f"spawn {d['reason']}"
        elif d["stage"] == "review":
            text = "review clean-room re-verification started"
        else:
            text = f"stage -> {d['stage']} ({d['reason']})"
    elif t == "task_assigned":
        text = f"{d['worker_id']} assigned {d['task_id']} [{d['tag']}] (q={d['queue_depth']})"
    elif t == "pytest_finished":
        level = "ok" if d["exit_code"] == 0 else "warn"
        text = (
            f"{d.get('worker_id') or 'review'} pytest {d['task_id']} a{d['attempt']} "
            f"{d['passed_count']}/{d['passed_count'] + d['failed_count']} exit={d['exit_code']} ({d['duration_ms']}ms)"
        )
    elif t == "retry_scheduled":
        level = "warn"
        text = (
            f"{d['worker_id']} retry {d['task_id']} R{d['failed_attempt']}->R{d['next_attempt']} "
            f"({len(d['failing_tests'])} failed)"
        )
    elif t == "llm_throttled":
        level = "warn"
        text = (
            f"{d.get('worker_id') or 'llm'} throttle {d['scope']} "
            f"wait={d['retry_after_ms']}ms lim={d['concurrency_limit']}"
        )
    elif t == "task_finished":
        if d["verified"]:
            level = "ok"
            text = (
                f"merge {d['task_id']} -> assemble {d['passed']}/{d['total_checks']} "
                f"a{d['attempts_used']} ${d['total_cost_usd']:.4f}"
            )
        else:
            level = "error"
            text = (
                f"fail {d['task_id']} ({d['status']}) {d['passed']}/{d['total_checks']} "
                f"a{d['attempts_used']}"
            )
    elif t == "budget_exceeded":
        level = "error"
        text = f"budget cap ${d['budget_usd']:.2f} hit (${d['spent_usd']:.4f} spent)"
    elif t == "review_task_result":
        level = "ok" if d["clean_room_ok"] else "error"
        verdict = "ok" if d["clean_room_ok"] else "REGRESSION"
        text = f"review {d['task_id']} {verdict} ({d['clean_room_passed']}/4, {d['duration_ms']}ms)"
    elif t == "review_completed":
        level = "ok"
        text = (
            f"review done {d['clean_room_ok_tasks']}/{d['total_candidates']} clean-room ok "
            f"({d['duration_ms']}ms)"
        )
    elif t == "cost_updated":
        tok = d["tokens"]
        text = (
            f"tokens in={tok['input']} cached={tok['cached_input']} out={tok['output']} "
            f"calls={d['llm_calls']} ${d['cost_usd_total']:.4f}"
        )
    elif t == "run_completed":
        level = "ok" if d["status"] == "completed" else "error"
        text = (
            f"clock {d['status']} wall={d['wall_time_ms']}ms sum={d['sum_task_durations_ms']}ms "
            f"{d['checks_passed']}/{d['task_count'] * 4} checks ${d['cost_usd']:.4f}"
        )
    elif t == "run_error":
        level = "error"
        text = f"error {d['message']}"

    if text is None:
        return None
    return {
        "seq": seq,
        "t_ms": t_ms,
        "level": level,
        "text": text,
        "task_id": task_id,
    }


def format_ticker_item(ev: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Pure deterministic ticker item formatter mirrored in TypeScript."""
    t = ev["type"]
    d = ev["data"]
    seq = ev["seq"]
    t_ms = ev["t_ms"]

    if t == "task_finished":
        mark = "OK" if d["verified"] else "FAIL"
        return {
            "seq": seq,
            "t_ms": t_ms,
            "task_id": d["task_id"],
            "ok": bool(d["verified"]),
            "text": (
                f"{mark} {d['task_id']} {d['passed']}/{d['total_checks']} · "
                f"{d.get('worker_id') or 'sys'} · {d['duration_ms']}ms · ${d['total_cost_usd']:.4f}"
            ),
        }
    if t == "review_task_result":
        mark = "CR-OK" if d["clean_room_ok"] else "CR-FAIL"
        return {
            "seq": seq,
            "t_ms": t_ms,
            "task_id": d["task_id"],
            "ok": bool(d["clean_room_ok"]),
            "text": f"{mark} {d['task_id']} {d['clean_room_passed']}/4 · {d['duration_ms']}ms",
        }
    return None


def _recompute_task_passed_count(state: dict[str, Any], task_id: str) -> None:
    task = state["tasks"].get(task_id)
    if task is None:
        return
    task["last_passed_count"] = sum(
        1 for c in state["checks"] if c["task_id"] == task_id and c["status"] == "passed"
    )


def apply_event(state: dict[str, Any], ev: dict[str, Any]) -> dict[str, Any]:
    """Pure reducer: returns a new RunState with `ev` applied.

    Idempotent if ev['seq'] <= state['last_seq'].
    Raises ValueError on non-contiguous seq gap.
    """
    if int(ev["seq"]) <= int(state["last_seq"]):
        return state
    snapshot = copy.deepcopy(state)
    apply_event_in_place(snapshot, ev)
    return snapshot


def apply_event_in_place(ns: dict[str, Any], ev: dict[str, Any]) -> None:
    """Advance an exclusively owned state. Use apply_event for retained snapshots."""
    seq = int(ev["seq"])
    last_seq = int(ns["last_seq"])
    if seq <= last_seq:
        return
    if seq != last_seq + 1:
        raise ValueError(f"Non-contiguous event seq: expected {last_seq + 1}, got {seq}")

    ev_type = ev["type"]
    d = ev["data"]
    t_ms = int(ev["t_ms"])

    ns["last_seq"] = seq
    ns["t_ms"] = t_ms
    if ns["run_id"] is None:
        ns["run_id"] = ev["run_id"]

    if ev_type == "run_started":
        ns["run_id"] = ev["run_id"]
        ns["status"] = "running"
        ns["stage"] = "live"
        cfg = d["config"]
        ns["config"] = {
            "lane_count": cfg["lane_count"],
            "concurrency_cap": cfg["concurrency_cap"],
            "effort": cfg["effort"],
            "max_output_tokens": cfg["max_output_tokens"],
            "budget_usd": r8(cfg["budget_usd"]),
            "max_attempts": cfg["max_attempts"],
            "pytest_timeout_s": r8(cfg["pytest_timeout_s"]),
            "llm_review": bool(cfg["llm_review"]),
            "cache_ttl": cfg["cache_ttl"],
            "prompt_options": dict(cfg["prompt_options"]),
            "models": dict(d["models"]),
            "pack_id": d["pack_id"],
            "pack_version": d["pack_version"],
            "pack_hash": d["pack_hash"],
            "baseline_run_id": d.get("baseline_run_id"),
        }
        ns["cost"]["budget_usd"] = r8(cfg["budget_usd"])
        ns["cost"]["active_llm_limit"] = cfg["concurrency_cap"]

        tasks_meta = d["tasks"]
        ns["task_count"] = len(tasks_meta)
        ns["check_count"] = len(tasks_meta) * 4
        ns["tasks"] = {}
        ns["checks"] = []
        check_idx = 0
        for tm in tasks_meta:
            tid = tm["task_id"]
            ns["tasks"][tid] = {
                "task_id": tid,
                "title": tm["title"],
                "tag": tm["tag"],
                "status": "queued",
                "verified": False,
                "attempts_used": 0,
                "current_attempt": 0,
                "last_passed_count": 0,
                "total_cost_usd": 0.0,
                "total_tokens": 0,
                "started_t_ms": None,
                "ended_t_ms": None,
                "duration_ms": None,
                "worker_id": None,
            }
            for test_name in tm["test_names"]:
                ns["checks"].append(
                    {
                        "index": check_idx,
                        "task_id": tid,
                        "test_name": test_name,
                        "tag": tm["tag"],
                        "status": "pending",
                        "outcome": None,
                        "attempt": 0,
                        "suite": None,
                        "worker_id": None,
                        "duration_ms": 0,
                        "message": None,
                        "pytest_exit_code": None,
                    }
                )
                check_idx += 1

        ns["lanes"] = []
        for idx in range(cfg["lane_count"]):
            lid = f"exec-{idx + 1:02d}"
            ns["lanes"].append(
                {
                    "lane_id": lid,
                    "index": idx,
                    "model": d["models"]["executor"],
                    "effort": cfg["effort"],
                    "status": "queued",
                    "phase": "idle",
                    "current_task_id": None,
                    "attempt": 0,
                    "completed_tasks": [],
                    "failed_tasks": [],
                    "last_task_verified": None,
                    "subcaption": "ready",
                    "retry_flash_until_t_ms": None,
                }
            )
            ns["lane_segments"][lid] = []

    elif ev_type == "stage_changed":
        ns["stage"] = d["stage"]

    elif ev_type == "plan_created":
        ns["plan"] = copy.deepcopy(d)

    elif ev_type == "worker_spawned":
        lane = _find_lane(ns, d["worker_id"])
        if lane is None:
            lane = {
                "lane_id": d["worker_id"],
                "index": d["lane_index"],
                "model": d["model"],
                "effort": d["effort"],
                "status": "queued",
                "phase": "idle",
                "current_task_id": None,
                "attempt": 0,
                "completed_tasks": [],
                "failed_tasks": [],
                "last_task_verified": None,
                "subcaption": "queued",
                "retry_flash_until_t_ms": None,
            }
            ns["lanes"].append(lane)
        else:
            lane["model"] = d["model"]
            lane["effort"] = d["effort"]
            lane["status"] = "queued"
            lane["phase"] = "idle"
            lane["current_task_id"] = None
            lane["attempt"] = 0
            lane["subcaption"] = "queued"
        _open_lane_segment(ns, d["worker_id"], t_ms, "idle", "queued")

    elif ev_type == "task_assigned":
        tid = d["task_id"]
        wid = d["worker_id"]
        lane = _find_lane(ns, wid)
        if lane is not None:
            lane["current_task_id"] = tid
            lane["status"] = "running"
            lane["phase"] = "generating"
            lane["attempt"] = 0
            lane["subcaption"] = "R1 gen"
        _open_lane_segment(ns, wid, t_ms, "generating", "running")
        task = ns["tasks"].get(tid)
        if task is not None:
            task["status"] = "running"
            task["worker_id"] = wid
            if task["started_t_ms"] is None:
                task["started_t_ms"] = t_ms

    elif ev_type == "worker_status":
        wid = d["worker_id"]
        lane = _find_lane(ns, wid)
        if lane is not None:
            lane["status"] = d["status"]
            lane["phase"] = d["phase"]
            lane["current_task_id"] = d["task_id"]
            lane["attempt"] = d["attempt"]
            lane["subcaption"] = d["detail"]
        _open_lane_segment(ns, wid, t_ms, d["phase"], d["status"])
        if d["task_id"] and d["attempt"] > 0:
            task = ns["tasks"].get(d["task_id"])
            if task is not None:
                task["current_attempt"] = max(task["current_attempt"], d["attempt"])

    elif ev_type == "llm_call_started":
        cid = d["call_id"]
        ns["active_calls"][cid] = {
            "call_id": cid,
            "worker_id": d["worker_id"],
            "task_id": d["task_id"],
            "attempt": d["attempt"],
            "purpose": d["purpose"],
            "model": d["model"],
            "started_t_ms": t_ms,
            "streamed_chars": 0,
        }
        if d["task_id"] and d["attempt"] > 0:
            akey = f"{d['task_id']}:{d['attempt']}"
            att = ns["attempts"].get(akey)
            if att is None:
                att = {
                    "task_id": d["task_id"],
                    "attempt": d["attempt"],
                    "worker_id": d["worker_id"],
                    "started_t_ms": t_ms,
                    "ended_t_ms": None,
                    "status": "generating",
                    "passed_count": 0,
                    "failed_count": 0,
                    "cost_usd": 0.0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "duration_ms": None,
                    "pytest_exit_code": None,
                    "last_pytest_duration_ms": None,
                    "call_ids": [],
                }
                ns["attempts"][akey] = att
            if cid not in att["call_ids"]:
                att["call_ids"].append(cid)

    elif ev_type == "worker_progress":
        cid = d["call_id"]
        ac = ns["active_calls"].get(cid)
        if ac is not None:
            ac["streamed_chars"] = d["streamed_chars"]

    elif ev_type == "llm_call_finished":
        cid = d["call_id"]
        ac = ns["active_calls"].pop(cid, None)
        started_t = ac["started_t_ms"] if ac is not None else max(0, t_ms - d["latency_ms"])
        tok = d["tokens"]
        ns["recent_calls"].append(
            {
                "call_id": cid,
                "worker_id": d["worker_id"],
                "task_id": d["task_id"],
                "attempt": d["attempt"],
                "purpose": d["purpose"],
                "model": d["model"],
                "ok": bool(d["ok"]),
                "output_tokens": tok["output"],
                "cost_usd": r8(d["cost_usd"]),
                "latency_ms": d["latency_ms"],
                **({"stream_timing": copy.deepcopy(d["stream_timing"])} if d.get("stream_timing") is not None else {}),
                "started_t_ms": started_t,
                "ended_t_ms": t_ms,
            }
        )
        if len(ns["recent_calls"]) > 96:
            ns["recent_calls"] = ns["recent_calls"][-96:]

        if d["task_id"] and d["attempt"] > 0:
            akey = f"{d['task_id']}:{d['attempt']}"
            att = ns["attempts"].get(akey)
            if att is not None:
                att["cost_usd"] = r8(att["cost_usd"] + d["cost_usd"])
                att["input_tokens"] += tok["input"]
                att["output_tokens"] += tok["output"]

    elif ev_type == "llm_throttled":
        ns["cost"]["active_llm_limit"] = d["concurrency_limit"]

    elif ev_type == "code_generated":
        akey = f"{d['task_id']}:{d['attempt']}"
        att = ns["attempts"].get(akey)
        if att is None:
            ns["attempts"][akey] = {
                "task_id": d["task_id"],
                "attempt": d["attempt"],
                "worker_id": d["worker_id"],
                "started_t_ms": t_ms,
                "ended_t_ms": None,
                "status": "generating",
                "passed_count": 0,
                "failed_count": 0,
                "cost_usd": 0.0,
                "input_tokens": 0,
                "output_tokens": 0,
                "duration_ms": None,
                "pytest_exit_code": None,
                "last_pytest_duration_ms": None,
                "call_ids": [],
            }

    elif ev_type == "check_started":
        tid = d["task_id"]
        for entry in d["tests"]:
            idx = _resolve_check_idx(ns, tid, entry["test_name"], entry.get("check_index"))
            if idx is not None:
                c = ns["checks"][idx]
                c["status"] = "testing"
                c["suite"] = d["suite"]
                c["worker_id"] = d["worker_id"]
                c["attempt"] = d["attempt"]
        if d["suite"] == "attempt":
            akey = f"{tid}:{d['attempt']}"
            att = ns["attempts"].get(akey)
            if att is not None:
                att["status"] = "testing"

    elif ev_type == "check_passed":
        tid = d["task_id"]
        idx = _resolve_check_idx(ns, tid, d["test_name"], d.get("check_index"))
        if idx is not None:
            c = ns["checks"][idx]
            c["status"] = "passed"
            c["outcome"] = "passed"
            c["attempt"] = d["attempt"]
            c["suite"] = d["suite"]
            c["worker_id"] = d["worker_id"]
            c["duration_ms"] = d["duration_ms"]
            c["message"] = None
            c["pytest_exit_code"] = d["pytest_exit_code"]
        _recompute_task_passed_count(ns, tid)

    elif ev_type == "check_failed":
        tid = d["task_id"]
        idx = _resolve_check_idx(ns, tid, d["test_name"], d.get("check_index"))
        if idx is not None:
            c = ns["checks"][idx]
            c["status"] = "failed"
            c["outcome"] = d["reason"]
            c["attempt"] = d["attempt"]
            c["suite"] = d["suite"]
            c["worker_id"] = d["worker_id"]
            c["duration_ms"] = d["duration_ms"]
            c["message"] = d["message"]
            c["pytest_exit_code"] = d["pytest_exit_code"]
        _recompute_task_passed_count(ns, tid)

    elif ev_type == "pytest_finished":
        if d["suite"] == "attempt":
            akey = f"{d['task_id']}:{d['attempt']}"
            att = ns["attempts"].get(akey)
            if att is not None:
                att["pytest_exit_code"] = d["exit_code"]
                att["last_pytest_duration_ms"] = d["duration_ms"]

    elif ev_type == "attempt_finished":
        tid = d["task_id"]
        akey = f"{tid}:{d['attempt']}"
        att = ns["attempts"].get(akey)
        if att is None:
            att = {
                "task_id": tid,
                "attempt": d["attempt"],
                "worker_id": d["worker_id"],
                "started_t_ms": max(0, t_ms - d["duration_ms"]),
                "ended_t_ms": t_ms,
                "status": "passed" if d["outcome"] == "passed" else "failed",
                "passed_count": d["passed_count"],
                "failed_count": d["failed_count"],
                "cost_usd": 0.0,
                "input_tokens": 0,
                "output_tokens": 0,
                "duration_ms": d["duration_ms"],
                "pytest_exit_code": None,
                "last_pytest_duration_ms": None,
                "call_ids": [],
            }
            ns["attempts"][akey] = att
        else:
            att["ended_t_ms"] = t_ms
            att["status"] = "passed" if d["outcome"] == "passed" else "failed"
            att["passed_count"] = d["passed_count"]
            att["failed_count"] = d["failed_count"]
            att["duration_ms"] = d["duration_ms"]

        task = ns["tasks"].get(tid)
        if task is not None:
            task["attempts_used"] = max(task["attempts_used"], d["attempt"])

    elif ev_type == "retry_scheduled":
        lane = _find_lane(ns, d["worker_id"])
        if lane is not None:
            lane["retry_flash_until_t_ms"] = t_ms + 1500

    elif ev_type == "task_finished":
        tid = d["task_id"]
        wid = d["worker_id"]
        task = ns["tasks"].get(tid)
        if task is not None:
            task["status"] = d["status"]
            task["verified"] = bool(d["verified"])
            task["attempts_used"] = max(task["attempts_used"], d["attempts_used"])
            task["last_passed_count"] = d["passed"]
            task["total_cost_usd"] = r8(d["total_cost_usd"])
            task["total_tokens"] = d["total_tokens"]
            task["ended_t_ms"] = t_ms
            task["duration_ms"] = d["duration_ms"]
            if task["started_t_ms"] is None:
                task["started_t_ms"] = max(0, t_ms - d["duration_ms"])
        lane = _find_lane(ns, wid)
        if lane is not None:
            if d["verified"]:
                if tid not in lane["completed_tasks"]:
                    lane["completed_tasks"].append(tid)
            else:
                if tid not in lane["failed_tasks"]:
                    lane["failed_tasks"].append(tid)
            lane["last_task_verified"] = bool(d["verified"])
            lane["current_task_id"] = None
            lane["phase"] = "idle"
            _open_lane_segment(ns, wid, t_ms, "idle", lane["status"])

        ns["sum_task_durations_ms"] = sum(
            int(tk["duration_ms"] or 0) for tk in ns["tasks"].values()
        )

    elif ev_type == "cost_updated":
        ns["cost"] = {
            "cost_usd_total": r8(d["cost_usd_total"]),
            "cost_by_model": {k: r8(v) for k, v in d["cost_by_model"].items()},
            "tokens": dict(d["tokens"]),
            "llm_calls": d["llm_calls"],
            "exact_cost_ratio": r8(d["exact_cost_ratio"]),
            "budget_usd": r8(d["budget_usd"]),
            "active_llm_limit": d["active_llm_limit"],
        }

    elif ev_type == "budget_exceeded":
        pass  # Logged via format_log_line; engine resolves remaining tasks via task_finished/check_failed

    elif ev_type == "review_started":
        ns["review"]["active"] = True
        ns["review"]["total_to_review"] = len(d["candidate_task_ids"])
        ns["review"]["total_reviewed"] = 0
        ns["review"]["clean_room_ok"] = 0

    elif ev_type == "review_task_result":
        tid = d["task_id"]
        ns["review_by_task"][tid] = {
            "ok": bool(d["clean_room_ok"]),
            "passed": d["clean_room_passed"],
            "duration_ms": d["duration_ms"],
        }
        ns["review"]["total_reviewed"] += 1
        if d["clean_room_ok"]:
            ns["review"]["clean_room_ok"] += 1
        else:
            task = ns["tasks"].get(tid)
            if task is not None:
                task["verified"] = False
                task["status"] = "failed"
                task["last_passed_count"] = d["clean_room_passed"]

    elif ev_type == "review_completed":
        ns["review"]["active"] = False
        ns["review"]["clean_room_ok"] = d["clean_room_ok_tasks"]
        ns["review"]["orchestrator_summary"] = d["orchestrator_summary"]
        ns["review"]["root_causes"] = copy.deepcopy(d["root_causes"])
        ns["review"]["duration_ms"] = d["duration_ms"]

    elif ev_type == "run_completed":
        ns["status"] = d["status"]
        ns["stage"] = "done" if d["status"] == "completed" else d["status"]
        ns["wall_time_ms"] = d["wall_time_ms"]
        ns["sum_task_durations_ms"] = d["sum_task_durations_ms"]
        ns["speedup_vs_sum"] = r8(d["speedup_vs_sum"])
        ns["totals"] = {
            "status": d["status"],
            "wall_time_ms": d["wall_time_ms"],
            "sum_task_durations_ms": d["sum_task_durations_ms"],
            "speedup_vs_sum": r8(d["speedup_vs_sum"]),
            "checks_passed": d["checks_passed"],
            "tasks_verified": d["tasks_verified"],
            "task_count": d["task_count"],
            "first_pass_tasks": d["first_pass_tasks"],
            "retries_used": d["retries_used"],
            "retry_success_tasks": d["retry_success_tasks"],
            "cost_usd": r8(d["cost_usd"]),
            "tokens": dict(d["tokens"]),
            "llm_calls": d["llm_calls"],
            "events_sha256": d["events_sha256"],
        }
        for segs in ns["lane_segments"].values():
            if segs and segs[-1]["to_t_ms"] is None:
                segs[-1]["to_t_ms"] = t_ms

    elif ev_type == "run_error":
        pass  # Logged via format_log_line; terminal state arrives on run_completed

    log_entry = format_log_line(ev)
    if log_entry is not None:
        ns["log"].append(log_entry)
        if len(ns["log"]) > 300:
            ns["log"] = ns["log"][-300:]

    ticker_item = format_ticker_item(ev)
    if ticker_item is not None:
        ns["ticker"].append(ticker_item)
        if len(ns["ticker"]) > 20:
            ns["ticker"] = ns["ticker"][-20:]


def fold_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Fold an ordered event list into a final RunState."""
    st = initial_state()
    for ev in events:
        apply_event_in_place(st, ev)
    return st
