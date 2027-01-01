"""Shared inspector and bench summary builders (used by both live FastAPI and static export)."""

from __future__ import annotations

import difflib
import json
import statistics
from pathlib import Path
from typing import Any, Optional

from backend.config import PROJECT_ROOT
from backend.pack import load_pack
from backend.prompts import system_prompt
from backend.recorder import read_events
from backend.state import fold_events, r8
from backend.stream_metrics import aggregate_stream_measurements

HEAD_CAP = 6 * 1024
TAIL_CAP = 18 * 1024


def truncate_head_tail(text: str, head: int = HEAD_CAP, tail: int = TAIL_CAP) -> str:
    """Cap long strings to head + tail with an explicit byte-count marker."""
    raw = text.encode("utf-8")
    if len(raw) <= head + tail:
        return text
    h_str = raw[:head].decode("utf-8", errors="ignore")
    t_str = raw[-tail:].decode("utf-8", errors="ignore")
    omitted = len(raw) - head - tail
    return f"{h_str}\n... [truncated {omitted} bytes] ...\n{t_str}"


def _unified_diff(prev_code: str, cur_code: str, attempt: int, entry_file: str = "solution.py") -> str:
    prev_label = "(empty)" if attempt == 1 else f"attempt_{attempt - 1}/{entry_file}"
    cur_label = f"attempt_{attempt}/{entry_file}"
    lines = list(
        difflib.unified_diff(
            prev_code.splitlines(keepends=True),
            cur_code.splitlines(keepends=True),
            fromfile=prev_label,
            tofile=cur_label,
        )
    )
    return "".join(lines)


def _load_json_if_exists(path: Path) -> Optional[Any]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_text_if_exists(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def build_task_inspector(run_dir: Path, task_id: str) -> dict[str, Any]:
    """Assemble canonical TaskInspector JSON for a single task from disk artifacts + WAL."""
    manifest = _load_json_if_exists(run_dir / "manifest.json") or {}
    events = read_events(run_dir)
    state = fold_events(events)

    pack_id = manifest.get("pack_id") or (state.get("config") or {}).get("pack_id") or "core-72"
    pack = load_pack(pack_id, tasks_dir=PROJECT_ROOT / "tasks")
    if task_id not in pack.tasks:
        raise KeyError(f"Unknown task_id: {task_id}")
    spec = pack.tasks[task_id]

    check_indices = [c["index"] for c in state["checks"] if c["task_id"] == task_id]
    if not check_indices:
        pos = pack.task_ids.index(task_id)
        check_indices = [pos * 4 + j for j in range(4)]

    # Index events by (attempt) for this task
    llm_by_att: dict[int, dict[str, Any]] = {}
    code_by_att: dict[int, dict[str, Any]] = {}
    pytest_by_att: dict[int, dict[str, Any]] = {}
    att_fin_by_att: dict[int, dict[str, Any]] = {}
    for ev in events:
        t = ev["type"]
        d = ev["data"]
        if d.get("task_id") != task_id:
            continue
        att = int(d.get("attempt") or 0)
        if t == "llm_call_finished" and att > 0:
            llm_by_att[att] = d
        elif t == "code_generated" and att > 0:
            code_by_att[att] = d
        elif t == "pytest_finished" and d.get("suite") == "attempt" and att > 0:
            pytest_by_att[att] = d
        elif t == "attempt_finished" and att > 0:
            att_fin_by_att[att] = d

    task_state = state["tasks"].get(task_id) or {}
    max_att = max(
        [0, int(task_state.get("attempts_used") or 0), int(task_state.get("current_attempt") or 0)]
        + list(llm_by_att.keys())
        + list(code_by_att.keys())
        + list(att_fin_by_att.keys())
    )

    attempts_out: list[dict[str, Any]] = []
    prev_code = ""
    best_attempt: Optional[int] = None
    best_score = -1

    for k in range(1, max_att + 1):
        att_dir = run_dir / "artifacts" / "tasks" / task_id / f"attempt_{k}"
        att_state = state["attempts"].get(f"{task_id}:{k}") or {}
        llm_d = llm_by_att.get(k) or {}
        code_d = code_by_att.get(k) or {}
        py_d = pytest_by_att.get(k) or {}
        fin_d = att_fin_by_att.get(k)

        code_text = _load_text_if_exists(att_dir / ("code" + Path(spec.entry_file).suffix))
        prompt_text = _load_text_if_exists(att_dir / "prompt.txt")
        pytest_text = truncate_head_tail(_load_text_if_exists(att_dir / "pytest_output.txt"))
        checks_raw = _load_json_if_exists(att_dir / "checks.json") or []

        checks_fmt = []
        for item in checks_raw:
            checks_fmt.append(
                {
                    "test_name": item.get("test_name"),
                    "outcome": item.get("outcome") or item.get("status"),
                    "reason": None if item.get("status") == "passed" else item.get("reason"),
                    "duration_ms": int(item.get("duration_ms") or 0),
                    "message": item.get("message"),
                }
            )

        diff_str = _unified_diff(prev_code, code_text, k, spec.entry_file) if code_text else ""
        if code_text:
            prev_code = code_text

        passed_c = int(fin_d["passed_count"]) if fin_d else sum(1 for c in checks_raw if c.get("status") == "passed")
        failed_c = int(fin_d["failed_count"]) if fin_d else max(0, 4 - passed_c)
        if passed_c >= best_score:
            best_score = passed_c
            best_attempt = k

        cfg_eff = (manifest.get("config") or {}).get("effort", "low")
        cfg_model = (manifest.get("models") or {}).get("executor", "")

        attempts_out.append(
            {
                "attempt": k,
                "worker_id": att_state.get("worker_id") or llm_d.get("worker_id") or code_d.get("worker_id"),
                "model": llm_d.get("model") or cfg_model,
                "effort": cfg_eff,
                "status": "completed" if fin_d is not None else "in_progress",
                "outcome": fin_d["outcome"] if fin_d else None,
                "passed_count": passed_c,
                "failed_count": failed_c,
                "checks": checks_fmt,
                "code": code_text,
                "code_sha256": code_d.get("sha256"),
                "diff_from_prev": diff_str,
                "pytest_output": pytest_text,
                "pytest_exit_code": py_d.get("exit_code"),
                "timed_out": bool(py_d.get("timed_out", False)),
                "pytest_duration_ms": py_d.get("duration_ms"),
                "prompt": prompt_text,
                "system_prompt": system_prompt(spec.language),
                "tokens": llm_d.get("tokens") or {"input": 0, "output": 0, "cached_input": 0, "reasoning": 0},
                "cost_usd": r8(llm_d.get("cost_usd") or 0.0),
                "cost_source": llm_d.get("cost_source") or "unavailable",
                "latency_ms": llm_d.get("latency_ms"),
                "ttft_ms": llm_d.get("ttft_ms"),
                "stream_timing": llm_d.get("stream_timing"),
                "provider_request_id": llm_d.get("provider_request_id"),
                "finish_reason": llm_d.get("finish_reason"),
                "http_retries": int(llm_d.get("http_retries") or 0),
                "param_fallbacks": list(llm_d.get("param_fallbacks") or []),
                "ast_guard": {
                    "passed": bool(code_d.get("ast_guard_passed", True)),
                    "errors": list(code_d.get("ast_guard_errors") or []),
                },
                "extract_method": code_d.get("extract_method"),
                "started_t_ms": att_state.get("started_t_ms"),
                "ended_t_ms": att_state.get("ended_t_ms"),
                "duration_ms": fin_d.get("duration_ms") if fin_d else att_state.get("duration_ms"),
            }
        )

    rev_art = _load_json_if_exists(run_dir / "artifacts" / "review" / f"{task_id}.json")
    review_out: Optional[dict[str, Any]] = None
    if isinstance(rev_art, dict):
        rev_out_txt = _load_text_if_exists(run_dir / "review_sandbox" / task_id / "output.txt")
        review_out = {
            "clean_room_ok": bool(rev_art.get("clean_room_ok")),
            "clean_room_passed": int(rev_art.get("clean_room_passed") or 0),
            "exit_code": rev_art.get("exit_code"),
            "timed_out": bool(rev_art.get("timed_out", False)),
            "duration_ms": int(rev_art.get("duration_ms") or 0),
            "checks": [
                {
                    "test_name": r.get("test_name"),
                    "outcome": r.get("outcome") or r.get("status"),
                    "duration_ms": int(r.get("duration_ms") or 0),
                }
                for r in (rev_art.get("results") or [])
            ],
            "output": truncate_head_tail(rev_out_txt or str(rev_art.get("output_tail") or "")),
        }

    return {
        "schema_version": 1,
        "run_id": manifest.get("run_id") or state.get("run_id") or run_dir.name,
        "task_id": task_id,
        "tag": spec.tag,
        "title": spec.title,
        "signature": spec.signature,
        "spec_prompt": spec.prompt,
        "test_names": list(spec.test_names),
        "check_indices": check_indices,
        "attempts": attempts_out,
        "best_attempt": best_attempt,
        "review": review_out,
        "totals": {
            "cost_usd": r8(task_state.get("total_cost_usd") or 0.0),
            "tokens_total": int(task_state.get("total_tokens") or 0),
            "duration_ms": int(task_state.get("duration_ms") or 0),
            "attempts_used": int(task_state.get("attempts_used") or len(attempts_out)),
        },
    }


def build_overview_inspector(run_dir: Path) -> dict[str, Any]:
    """Assemble canonical OverviewInspector JSON from disk manifest + WAL."""
    manifest = _load_json_if_exists(run_dir / "manifest.json") or {}
    events = read_events(run_dir)
    state = fold_events(events)

    budget_events: list[dict[str, Any]] = []
    throttle_count = 0
    total_throttled_ms = 0
    by_scope: dict[str, int] = {}
    call_starts: dict[str, int] = {}
    llm_calls: list[dict[str, Any]] = []
    workers_by_task: dict[str, list[str]] = {}
    review_completed_data: Optional[dict[str, Any]] = None

    for ev in events:
        t = ev["type"]
        d = ev["data"]
        if t == "budget_exceeded":
            budget_events.append({"t_ms": ev["t_ms"], **d})
        elif t == "llm_throttled":
            throttle_count += 1
            total_throttled_ms += int(d.get("retry_after_ms") or 0)
            sc = str(d.get("scope") or "unknown")
            by_scope[sc] = by_scope.get(sc, 0) + 1
        elif t == "llm_call_started":
            call_starts[d["call_id"]] = int(ev["t_ms"])
        elif t == "llm_call_finished":
            cid = d["call_id"]
            tok = d["tokens"]
            llm_calls.append(
                {
                    "call_id": cid,
                    "worker_id": d.get("worker_id"),
                    "task_id": d.get("task_id"),
                    "attempt": d.get("attempt"),
                    "purpose": d.get("purpose"),
                    "model": d.get("model"),
                    "input_tokens": tok["input"],
                    "output_tokens": tok["output"],
                    "cached_input_tokens": tok["cached_input"],
                    "cost_usd": r8(d["cost_usd"]),
                    "cost_source": d["cost_source"],
                    "latency_ms": d["latency_ms"],
                    "ttft_ms": d.get("ttft_ms"),
                    "stream_timing": d.get("stream_timing"),
                    "ok": d.get("ok", False),
                    "provider_request_id": d.get("provider_request_id"),
                    "started_t_ms": call_starts.get(cid, max(0, int(ev["t_ms"]) - int(d["latency_ms"]))),
                    "ended_t_ms": int(ev["t_ms"]),
                }
            )
        elif t == "task_assigned":
            tid = d["task_id"]
            wid = d["worker_id"]
            workers_by_task.setdefault(tid, [])
            if wid not in workers_by_task[tid]:
                workers_by_task[tid].append(wid)
        elif t == "review_completed":
            review_completed_data = d

    tasks_summary = []
    for tid, tinfo in state["tasks"].items():
        tasks_summary.append(
            {
                "task_id": tid,
                "tag": tinfo["tag"],
                "title": tinfo["title"],
                "verified": bool(tinfo["verified"]),
                "attempts_used": int(tinfo["attempts_used"]),
                "best_attempt": int(tinfo["attempts_used"]) if tinfo["attempts_used"] > 0 else None,
                "final_passed_count": int(tinfo["last_passed_count"]),
                "cost_usd": r8(tinfo["total_cost_usd"]),
                "duration_ms": tinfo["duration_ms"],
                "worker_ids": workers_by_task.get(tid, []),
            }
        )

    passed_c = sum(1 for c in state["checks"] if c["status"] == "passed")
    failed_c = sum(1 for c in state["checks"] if c["status"] == "failed")
    prov = manifest.get("provenance") or {}

    return {
        "schema_version": 1,
        "run_id": manifest.get("run_id") or state.get("run_id") or run_dir.name,
        "status": state["status"],
        "stage": state["stage"],
        "started_at": manifest.get("started_at"),
        "ended_at": manifest.get("ended_at"),
        "wall_time_ms": state["wall_time_ms"],
        "sum_task_durations_ms": state["sum_task_durations_ms"],
        "manifest": manifest,
        "plan": state["plan"],
        "review_summary": review_completed_data,
        "budget_events": budget_events,
        "throttle_summary": {
            "throttle_count": throttle_count,
            "total_throttled_ms": total_throttled_ms,
            "by_scope": by_scope,
        },
        "tasks_summary": tasks_summary,
        "checks_summary": {
            "passed": passed_c,
            "failed": failed_c,
            "total": len(state["checks"]),
        },
        "cost": state["cost"],
        "llm_calls": llm_calls,
        "stream_metrics": aggregate_stream_measurements([call for call in llm_calls if call.get("purpose") in ("code", "repair")]),
        "provenance": {
            "events_sha256_raw_prefix": prov.get("events_sha256_raw_prefix"),
            "exported_events_sha256": prov.get("exported_events_sha256"),
            "event_count": len(events),
            "scrubbed_for_public": bool(prov.get("scrubbed_for_public", False)),
            "scrub_stats": None,
        },
    }


def build_bench_summary(
    run_dirs: list[Path],
    pack_id: str = "core-72",
    pack_hash: Optional[str] = None,
    generated_from: str = "local_recorded_runs",
    configured_models: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Aggregate completed runs only within the same benchmark settings.

    Configured models are a separate unranked roster: unavailable, unmeasured,
    cancelled or diagnostic runs must never become fabricated leaderboard zeros.
    """
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    latest: dict[str, dict[str, Any]] = {}
    resolved_pack_hash = pack_hash
    roster = {m["id"]: m for m in configured_models or []}
    pack = load_pack(pack_id, tasks_dir=PROJECT_ROOT / "tasks")
    for rdir in sorted(run_dirs, reverse=True):
        manifest = _load_json_if_exists(rdir / "manifest.json")
        if not isinstance(manifest, dict) or manifest.get("pack_id") != pack_id:
            continue
        if resolved_pack_hash is None:
            resolved_pack_hash = manifest.get("pack_hash")
        if resolved_pack_hash and manifest.get("pack_hash") != resolved_pack_hash:
            continue
        model_id = (manifest.get("models") or {}).get("executor")
        if not model_id or (configured_models is not None and model_id not in roster):
            continue
        cfg = manifest.get("config") or {}
        tot = manifest.get("totals") or {}
        run_id = manifest.get("run_id") or rdir.name
        status = "diagnostic_only" if manifest.get("diagnostic_only") or (manifest.get("provenance") or {}).get("diagnostic_only") else manifest.get("status")
        started = manifest.get("started_at") or ""
        if model_id not in latest or started > latest[model_id]["started_at"]:
            latest[model_id] = {"run_id": run_id, "started_at": started, "status": status,
                                "checks_passed": tot.get("checks_passed"), "check_count": pack.check_count}
        if status != "completed" or cfg.get("lane_count") == 1:
            continue
        # Preserve distinct slots, lane count, effort, token cap, retry/review and
        # prompt settings. Unknown configuration is never grouped with another run.
        keys = ("lane_count", "concurrency_cap", "effort", "max_output_tokens", "budget_usd", "max_attempts", "pytest_timeout_s", "llm_review", "cache_ttl", "prompt_options")
        comparison = {key: cfg.get(key) for key in keys}
        comparison["configured_runtime_effort_at_start"] = manifest.get("configured_runtime_effort_at_start")
        comparison_complete = all(key in cfg and cfg[key] is not None for key in keys)
        cohort_key = json.dumps(comparison, sort_keys=True, separators=(",", ":")) if comparison_complete else f"unknown:{run_id}"
        summary = _load_json_if_exists(rdir / "summary.json") or {}
        metrics = manifest.get("stream_metrics")
        if not isinstance(metrics, dict):
            # Older WAL has no timing; never infer decode from token count/TTFT.
            try:
                calls = [e["data"] for e in read_events(rdir) if e["type"] == "llm_call_finished" and e["data"].get("purpose") in ("code", "repair")]
            except (OSError, ValueError):
                calls = []
            metrics = aggregate_stream_measurements(calls)
            if not calls and tot.get("llm_calls"):
                metrics["total_calls"] = int(tot["llm_calls"])
        wall = int(tot.get("wall_time_ms") or manifest.get("wall_time_ms") or 0)
        verified = int(tot.get("tasks_verified") or 0)
        recorded_output = (tot.get("tokens") or {}).get("output")
        grouped.setdefault((model_id, cohort_key), []).append({
            "run_id": run_id, "started_at": started, "config": comparison, "comparable": comparison_complete,
            "checks_passed": int(tot.get("checks_passed") or 0), "tasks_verified": verified,
            "task_count": int(tot.get("task_count") or len(pack.task_ids)), "first_pass_tasks": tot.get("first_pass_tasks"),
            "cost_usd": float(tot.get("cost_usd") or 0.0), "wall_time_ms": wall,
            "tasks_per_min": verified * 60000.0 / wall if wall > 0 else None,
            # Run-wide effective recorded output includes tests, waits and retries;
            # never label it decode. Some calls in legacy records lack reported usage.
            "recorded_run_output_tps": recorded_output * 1000.0 / wall if isinstance(recorded_output, int) and recorded_output > 0 and wall > 0 else None,
            "stream_metrics": metrics, "tasks": summary.get("tasks") or {},
        })

    def median_present(values):
        values = [v for v in values if isinstance(v, (int, float))]
        return round(statistics.median(values), 3) if values else None

    models_out = []
    for (model_id, cohort_key), runs in grouped.items():
        runs.sort(key=lambda r: r["started_at"], reverse=True)
        n = len(runs)
        cfg = runs[0]["config"]
        fp = [100.0 * r["first_pass_tasks"] / r["task_count"] for r in runs if isinstance(r["first_pass_tasks"], int) and r["task_count"] > 0]
        matrix = [{"task_id": tid, "pass_rate": round(sum((r["tasks"].get(tid) or {}).get("verified") is True for r in runs) / n, 3)} for tid in pack.task_ids]
        models_out.append({
            "model": model_id, "effort": cfg["effort"], "effort_kind": "requested",
            "short_label": roster.get(model_id, {}).get("label") or model_id.split("/")[-1].split("::")[-1][:18],
            "cohort_key": cohort_key, "comparison_config": cfg, "comparable": runs[0]["comparable"],
            "n_runs": n, "median_checks_passed": statistics.median(r["checks_passed"] for r in runs),
            "mean_checks_passed": round(sum(r["checks_passed"] for r in runs) / n, 2),
            "median_checks_pct": round(statistics.median(r["checks_passed"] for r in runs) * 100 / pack.check_count, 1) if pack.check_count else None,
            "median_tasks_verified": statistics.median(r["tasks_verified"] for r in runs),
            "mean_cost_usd": r8(sum(r["cost_usd"] for r in runs) / n),
            "median_wall_time_ms": int(round(statistics.median(r["wall_time_ms"] for r in runs))),
            "mean_first_pass_pct": round(sum(fp) / len(fp), 1) if fp else None,
            "median_tasks_per_min": median_present(r["tasks_per_min"] for r in runs),
            "median_recorded_run_output_tps": median_present(r["recorded_run_output_tps"] for r in runs),
            "median_stream_tps": median_present(r["stream_metrics"].get("median_stream_tps") for r in runs),
            "median_aggregate_stream_tps": median_present(r["stream_metrics"].get("aggregate_stream_tps") for r in runs),
            "measured_calls": sum(int(r["stream_metrics"].get("measured_calls") or 0) for r in runs),
            "total_calls": sum(int(r["stream_metrics"].get("total_calls") or 0) for r in runs),
            "task_pass_matrix": matrix, "run_ids": [r["run_id"] for r in runs], "latest_run_id": runs[0]["run_id"],
        })
    # Sort inside cohorts only; there is no universal rank across unlike settings.
    models_out.sort(key=lambda m: (m["cohort_key"], -m["median_checks_passed"], m["mean_cost_usd"]))
    return {
        "pack_id": pack_id, "pack_hash": resolved_pack_hash or pack.pack_hash,
        "generated_from": generated_from, "check_count": pack.check_count, "task_count": len(pack.task_ids),
        "models": models_out,
        "configured_models": [{"id": mid, "label": m.get("label") or mid, "availability": m.get("availability") or "unknown",
                               "configured_runtime_effort": m.get("configured_runtime_effort"), "latest_run": latest.get(mid)} for mid, m in roster.items()],
    }


def _fast_load_run_state_for_compare(run_dir: Path) -> dict[str, Any]:
    """Load final RunState in O(1) via summary.json, or O(N) zero-deepcopy WAL scan."""
    summary = _load_json_if_exists(run_dir / "summary.json")
    if isinstance(summary, dict) and isinstance(summary.get("tasks"), dict):
        return summary

    # Fast single-pass scan of events.jsonl without deepcopy
    tasks: dict[str, dict[str, Any]] = {}
    cfg: dict[str, Any] = {}
    status = "unknown"
    t_ms = 0
    wall_time_ms: Optional[int] = None
    total_cost_usd = 0.0
    totals: dict[str, Any] = {}

    epath = run_dir / "events.jsonl"
    if epath.exists():
        with epath.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                ev_type = ev.get("type")
                d = ev.get("data") or {}
                t_ms = max(t_ms, int(ev.get("t_ms") or 0))
                if ev_type == "run_started":
                    cfg = dict(d.get("config") or {})
                    cfg["pack_id"] = d.get("pack_id") or cfg.get("pack_id")
                    models_d = d.get("models") or {}
                    if models_d.get("executor"):
                        cfg["executor_model"] = models_d["executor"]
                    for tm in d.get("tasks") or []:
                        tid = tm.get("task_id")
                        if tid:
                            tasks[tid] = {
                                "task_id": tid,
                                "title": tm.get("title") or tid,
                                "tag": tm.get("tag") or "",
                                "verified": False,
                                "attempts_used": 0,
                                "last_passed_count": 0,
                                "total_cost_usd": 0.0,
                                "duration_ms": None,
                            }
                elif ev_type == "task_finished":
                    tid = d.get("task_id")
                    if tid:
                        cur = tasks.setdefault(
                            tid,
                            {"task_id": tid, "title": tid, "tag": ""},
                        )
                        cur["verified"] = bool(d.get("verified"))
                        cur["attempts_used"] = max(int(cur.get("attempts_used") or 0), int(d.get("attempts_used") or 0))
                        cur["last_passed_count"] = int(d.get("passed") or 0)
                        cur["total_cost_usd"] = r8(float(d.get("total_cost_usd") or 0.0))
                        cur["duration_ms"] = d.get("duration_ms")
                elif ev_type == "review_task_result" and not d.get("clean_room_ok"):
                    reviewed = tasks.get(d.get("task_id"))
                    if reviewed is not None:
                        reviewed["verified"] = False
                        reviewed["last_passed_count"] = int(d.get("clean_room_passed") or 0)
                elif ev_type == "cost_updated":
                    total_cost_usd = r8(float(d.get("cost_usd_total") or 0.0))
                elif ev_type == "run_completed":
                    totals = d
                    status = str(d.get("status") or "completed")
                    wall_time_ms = int(d.get("wall_time_ms") or t_ms)

    return {
        "status": status,
        "t_ms": t_ms,
        "wall_time_ms": wall_time_ms,
        "config": cfg,
        "tasks": tasks,
        "task_count": len(tasks),
        "checks_passed_fast": sum(int(t.get("last_passed_count") or 0) for t in tasks.values()),
        "cost": {"cost_usd_total": total_cost_usd},
        "totals": totals,
    }


def _extract_run_for_compare(run_dir: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    manifest = _load_json_if_exists(run_dir / "manifest.json") or {}
    state = _fast_load_run_state_for_compare(run_dir)
    tot = {**(state.get("totals") or {}), **(manifest.get("totals") or {})}
    cfg = {**(state.get("config") or {}), **(manifest.get("config") or {})}
    models_m = manifest.get("models") or cfg.get("models") or {}

    model_id = str(models_m.get("executor") or cfg.get("executor_model") or "unknown")
    effort = str(manifest.get("effort") or cfg.get("effort") or "low")
    pack_id = str(manifest.get("pack_id") or cfg.get("pack_id") or "core-72")
    task_count = int(tot.get("task_count") or state.get("task_count") or len(state.get("tasks") or {}) or 18)
    check_count = task_count * 4
    checks_passed = int(
        tot.get("checks_passed")
        if tot.get("checks_passed") is not None
        else (
            state["checks_passed_fast"]
            if "checks_passed_fast" in state
            else sum(1 for c in state.get("checks") or [] if c.get("status") == "passed")
        )
    )
    tasks_verified = int(
        tot.get("tasks_verified")
        if tot.get("tasks_verified") is not None
        else sum(1 for t in (state.get("tasks") or {}).values() if t.get("verified"))
    )
    cost = state.get("cost") or {}
    cost_usd = r8(float(tot.get("cost_usd", cost.get("cost_usd_total", cost.get("total_usd"))) or 0.0))
    wall_ms = int(tot.get("wall_time_ms") or state.get("wall_time_ms") or state.get("t_ms") or 0)
    retries_used = int(tot.get("retries_used") or 0)
    first_pass_tasks = int(tot.get("first_pass_tasks") or 0)
    tokens_total = int((tot.get("tokens") or {}).get("total") or 0)
    lane_count = int(cfg.get("lane_count") or 10)
    time_per_solved_ms = int(round(wall_ms / tasks_verified)) if tasks_verified > 0 else None

    short = model_id.split("/")[-1].split("::")[-1]
    summary = {
        "run_id": run_dir.name,
        "model": model_id,
        "short_label": short,
        "effort": effort,
        "pack_id": pack_id,
        "lane_count": lane_count,
        "status": str(manifest.get("status") or state.get("status") or "unknown"),
        "checks_passed": checks_passed,
        "check_count": check_count,
        "tasks_verified": tasks_verified,
        "task_count": task_count,
        "first_pass_tasks": first_pass_tasks,
        "first_pass_pct": round((first_pass_tasks / max(1, task_count)) * 100.0, 1),
        "cost_usd": cost_usd,
        "wall_time_ms": wall_ms,
        "time_per_solved_task_ms": time_per_solved_ms,
        "retries_used": retries_used,
        "tokens_total": tokens_total,
    }

    tasks_map: dict[str, dict[str, Any]] = {}
    for tid, t in (state.get("tasks") or {}).items():
        best_att = t.get("best_attempt") or t.get("attempts_used") or 1
        task_dir = run_dir / "artifacts" / "tasks" / tid
        candidates = [task_dir / f"attempt_{best_att}"]
        if task_dir.exists():
            candidates.extend(sorted(task_dir.glob("attempt_*"), reverse=True))
        code_path = next((directory / ("code" + suffix)
                          for directory in candidates
                          for suffix in (".py", ".go", ".ts")
                          if (directory / ("code" + suffix)).is_file()),
                         candidates[0] / "code.py")
        code = truncate_head_tail(_load_text_if_exists(code_path), head=8 * 1024, tail=8 * 1024)
        tasks_map[tid] = {
            "task_id": tid,
            "title": str(t.get("title") or tid),
            "tag": str(t.get("tag") or ""),
            "verified": bool(t.get("verified")),
            "passed": int(t.get("last_passed_count") or t.get("passed_count") or 0),
            "total": 4,
            "attempts": int(t.get("attempts_used") or 0),
            "cost_usd": r8(float(t.get("total_cost_usd") or t.get("cost_usd") or 0.0)),
            "duration_ms": t.get("duration_ms"),
            "code": code,
        }

    return summary, tasks_map


def build_run_comparison(
    run_dir_a: Path,
    run_dir_b: Path,
    tasks_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Build a task-by-task side-by-side comparison and code diff between two recorded runs."""
    sum_a, tasks_a = _extract_run_for_compare(run_dir_a)
    sum_b, tasks_b = _extract_run_for_compare(run_dir_b)

    # Fast pack.json order read (avoids AST-parsing all 18 test_solution.py files)
    ordered_ids: list[str] = []
    pack_json = (tasks_dir or (PROJECT_ROOT / "tasks")) / sum_a["pack_id"] / "pack.json"
    raw_pack = _load_json_if_exists(pack_json)
    if isinstance(raw_pack, dict) and isinstance(raw_pack.get("tasks"), list):
        ordered_ids = [str(x) for x in raw_pack["tasks"]]
    for tid in list(tasks_a.keys()) + list(tasks_b.keys()):
        if tid not in ordered_ids:
            ordered_ids.append(tid)

    counts = {"both_pass": 0, "both_fail": 0, "only_a": 0, "only_b": 0}
    rows: list[dict[str, Any]] = []
    for tid in ordered_ids:
        a = tasks_a.get(tid) or {
            "task_id": tid,
            "title": tid,
            "tag": "",
            "verified": False,
            "passed": 0,
            "total": 4,
            "attempts": 0,
            "cost_usd": 0.0,
            "duration_ms": None,
            "code": "",
        }
        b = tasks_b.get(tid) or {
            "task_id": tid,
            "title": tid,
            "tag": "",
            "verified": False,
            "passed": 0,
            "total": 4,
            "attempts": 0,
            "cost_usd": 0.0,
            "duration_ms": None,
            "code": "",
        }
        if a["verified"] and b["verified"]:
            outcome_diff = "both_pass"
        elif not a["verified"] and not b["verified"]:
            outcome_diff = "both_fail"
        elif a["verified"]:
            outcome_diff = "only_a"
        else:
            outcome_diff = "only_b"
        counts[outcome_diff] += 1

        title = a["title"] if a["title"] != tid else (b["title"] or tid)
        tag = a["tag"] or b["tag"] or ""

        diff_lines = list(
            difflib.unified_diff(
                (a["code"] or "").splitlines(keepends=True),
                (b["code"] or "").splitlines(keepends=True),
                fromfile=f"A: {sum_a['short_label']} ({tid})",
                tofile=f"B: {sum_b['short_label']} ({tid})",
            )
        )
        rows.append(
            {
                "task_id": tid,
                "title": title,
                "tag": tag,
                "outcome_diff": outcome_diff,
                "checks_delta": b["passed"] - a["passed"],
                "a": a,
                "b": b,
                "unified_diff": "".join(diff_lines),
            }
        )

    return {
        "run_a": sum_a,
        "run_b": sum_b,
        "same_pack": sum_a["pack_id"] == sum_b["pack_id"],
        "deltas": {
            "checks": sum_b["checks_passed"] - sum_a["checks_passed"],
            "tasks": sum_b["tasks_verified"] - sum_a["tasks_verified"],
            "cost_usd": r8(sum_b["cost_usd"] - sum_a["cost_usd"]),
            "wall_time_ms": sum_b["wall_time_ms"] - sum_a["wall_time_ms"],
            "retries_used": sum_b["retries_used"] - sum_a["retries_used"],
            "tokens_total": sum_b["tokens_total"] - sum_a["tokens_total"],
        },
        "counts": counts,
        "tasks": rows,
    }
