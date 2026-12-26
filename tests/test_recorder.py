"""Minimal unit tests for WAL RunRecorder, concurrency, and prefix SHA-256."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from backend.recorder import RunRecorder, compute_prefix_sha256, read_events


def test_concurrent_emit_contiguous_seq_and_offsets(tmp_path: Path) -> None:
    async def _run() -> RunRecorder:
        rec = RunRecorder("20261226-120000-abcd", tmp_path)

        async def worker(wid: int) -> None:
            for i in range(25):
                await rec.emit(
                    "worker_progress",
                    {
                        "call_id": f"c-{wid}",
                        "worker_id": f"exec-{wid:02d}",
                        "task_id": "token_bucket",
                        "streamed_chars": i * 10,
                        "streamed_reasoning_chars": 0,
                        "chars_per_sec": 100.0,
                    },
                )

        await asyncio.gather(*(worker(w) for w in range(20)))
        rec.close()
        return rec

    rec = asyncio.run(_run())
    events = read_events(tmp_path)
    assert len(events) == 500
    assert [e["seq"] for e in events] == list(range(1, 501))
    t_vals = [e["t_ms"] for e in events]
    assert t_vals == sorted(t_vals)

    with (tmp_path / "events.jsonl").open("rb") as fh:
        for seq in (1, 250, 500):
            fh.seek(rec.byte_offsets[seq])
            parsed = json.loads(fh.readline().decode("utf-8"))
            assert parsed["seq"] == seq


def test_run_completed_stage_and_prefix_hash(tmp_path: Path) -> None:
    async def _run(status: str, sub: str) -> tuple[dict, str]:
        d = tmp_path / sub
        rec = RunRecorder("20261226-120000-ef01", d)
        await rec.emit("stage_changed", {"stage": "run", "reason": "go"})
        expected_hash = compute_prefix_sha256(d)
        ev = await rec.emit(
            "run_completed",
            {
                "status": status,
                "wall_time_ms": 100,
                "sum_task_durations_ms": 100,
                "speedup_vs_sum": 1.0,
                "checks_passed": 0,
                "tasks_verified": 0,
                "task_count": 1,
                "first_pass_tasks": 0,
                "retries_used": 0,
                "retry_success_tasks": 0,
                "cost_usd": 0.0,
                "tokens": {"input": 0, "output": 0, "cached_input": 0, "reasoning": 0, "total": 0},
                "llm_calls": 0,
                "events_sha256": expected_hash,
            },
        )
        rec.close()
        assert compute_prefix_sha256(d) == expected_hash
        return ev, expected_hash

    done_ev, _ = asyncio.run(_run("completed", "c1"))
    assert done_ev["stage"] == "done"
    cancel_ev, _ = asyncio.run(_run("cancelled", "c2"))
    assert cancel_ev["stage"] == "cancelled"
