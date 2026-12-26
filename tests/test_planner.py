"""Minimal unit tests for LPT planner."""

from __future__ import annotations

import json
from pathlib import Path

from backend.pack import load_pack
from backend.planner import plan_queue


def test_lpt_planner_uses_difficulty_and_history(tmp_path: Path) -> None:
    pack = load_pack("core-72")
    p0 = plan_queue(pack, lane_count=10, runs_dir=tmp_path)
    assert len(p0.queue_order) == 18
    assert len(p0.assignments) == 10
    # cron_next has difficulty 5 (highest), so it must be first without history
    assert p0.queue_order[0] == "cron_next"

    # Write 2 historical summaries where ttl_kv took 25_000ms -> moves to front
    for r in ("r1", "r2"):
        rdir = tmp_path / r
        rdir.mkdir()
        (rdir / "summary.json").write_text(
            json.dumps({"config": {"pack_hash": pack.pack_hash}, "tasks": {"ttl_kv": {"duration_ms": 25000}}}),
            encoding="utf-8",
        )
    p1 = plan_queue(pack, lane_count=10, runs_dir=tmp_path)
    assert p1.history_source_runs == 2
    assert p1.queue_order[0] == "ttl_kv"
