"""Historical-duration LPT (Longest Processing Time first) local task scheduler."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from backend.pack import TaskPack


@dataclass(frozen=True)
class PlanResult:
    policy: str
    orchestrator_kind: str
    queue_order: list[str]
    assignments: list[dict[str, str]]
    estimated_durations_ms: dict[str, int]
    history_source_runs: int
    duration_ms: int


def plan_queue(
    pack: TaskPack,
    lane_count: int,
    runs_dir: Optional[Path] = None,
) -> PlanResult:
    """Order tasks descending by expected duration using historical samples (n>=2) or difficulty prior."""
    t0 = time.perf_counter()
    samples_by_task: dict[str, list[int]] = {tid: [] for tid in pack.task_ids}
    source_runs = 0

    if runs_dir is not None and runs_dir.exists():
        for summary_path in sorted(runs_dir.glob("*/summary.json")):
            try:
                data = json.loads(summary_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            cfg = data.get("config") or {}
            if cfg.get("pack_hash") != pack.pack_hash:
                continue
            tasks = data.get("tasks") or {}
            used = False
            for tid in pack.task_ids:
                tinfo = tasks.get(tid)
                if isinstance(tinfo, dict) and isinstance(tinfo.get("duration_ms"), (int, float)):
                    dur = int(tinfo["duration_ms"])
                    if dur > 0:
                        samples_by_task[tid].append(dur)
                        used = True
            if used:
                source_runs += 1

    est: dict[str, int] = {}
    for tid in pack.task_ids:
        spec = pack.tasks[tid]
        s = samples_by_task[tid]
        if len(s) >= 2:
            est[tid] = int(round(sum(s) / len(s)))
        else:
            est[tid] = int(spec.difficulty * 1000 + 4000)

    # Sort descending by estimated duration, tie-break by stable pack order
    pack_pos = {tid: i for i, tid in enumerate(pack.task_ids)}
    queue_order = sorted(pack.task_ids, key=lambda tid: (-est[tid], pack_pos[tid]))

    assignments = [
        {"lane_id": f"exec-{i + 1:02d}", "task_id": queue_order[i]}
        for i in range(min(lane_count, len(queue_order)))
    ]
    dur_ms = int((time.perf_counter() - t0) * 1000)

    return PlanResult(
        policy="lpt_history",
        orchestrator_kind="local_scheduler",
        queue_order=queue_order,
        assignments=assignments,
        estimated_durations_ms=est,
        history_source_runs=source_runs,
        duration_ms=dur_ms,
    )
