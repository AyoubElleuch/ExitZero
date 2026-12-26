"""Minimal end-to-end RunEngine tests with scripted fake LLM + real pytest sandbox."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import psutil

from backend.config import Settings
from backend.engine import RunConfig, RunEngine
from backend.llm import CallResult
from backend.pack import TaskPack, load_pack
from backend.recorder import compute_prefix_sha256, read_events
from backend.state import fold_events


class _FakeLlmClient:
    def __init__(self, script_fn) -> None:
        self._script_fn = script_fn

    def base_url_host(self, model_id: str) -> str:
        return "mock.local"

    async def aclose(self) -> None:
        return None

    async def complete(self, *, call_id: str, model_id: str, messages: list[dict[str, str]], **kwargs) -> CallResult:
        return await self._script_fn(call_id, model_id, messages, kwargs)


def _mini_pack(base_pack: TaskPack, tids: list[str]) -> TaskPack:
    return TaskPack(
        pack_id=base_pack.pack_id,
        version=base_pack.version,
        title=base_pack.title,
        check_count=len(tids) * 4,
        task_ids=tuple(tids),
        tasks={t: base_pack.tasks[t] for t in tids},
        pack_hash=base_pack.pack_hash,
        pack_dir=base_pack.pack_dir,
    )


def test_engine_retry_guard_fail_and_fold_parity(tmp_path: Path) -> None:
    full_pack = load_pack("core-72")
    pack = _mini_pack(full_pack, ["token_bucket", "ttl_kv", "fsm"])
    tb_ref = full_pack.tasks["token_bucket"].ref_solution_file.read_text(encoding="utf-8")
    attempts_seen: dict[str, int] = {}

    async def script(call_id, model_id, messages, kwargs) -> CallResult:
        user_msg = messages[-1]["content"]
        tid = "token_bucket" if "token_bucket" in user_msg else ("ttl_kv" if "ttl_kv" in user_msg else "fsm")
        att = attempts_seen.get(tid, 0) + 1
        attempts_seen[tid] = att

        if tid == "token_bucket":
            # R1 fails, R2 passes with reference solution
            content = "```python\nclass TokenBucket:\n    def __init__(self, r, c, start_time=0.0): pass\n    def allow(self, t=1.0, now=0.0): return False\n    def available(self, now=0.0): return 0.0\n```" if att == 1 else f"```python\n{tb_ref}\n```"
        elif tid == "ttl_kv":
            # Guard rejected on R1, still broken on R2/R3
            content = "```python\nimport os\nclass TTLStore: pass\n```" if att == 1 else "```python\nclass TTLStore: pass\n```"
        else:
            # Always fails
            content = "```python\nclass StateMachine: pass\n```"

        return CallResult(
            ok=True,
            content=content,
            error_summary=None,
            status_code=200,
            call_id=call_id,
            tokens={"input": 100, "output": 80, "cached_input": 0, "reasoning": 0},
            cost_usd=0.0001,
            cost_source="provider_reported",
            latency_ms=10,
            ttft_ms=5,
            provider_request_id=f"mock-{call_id}",
            finish_reason="stop",
            http_retries=0,
        )

    engine = RunEngine(
        Settings(),
        RunConfig(lane_count=3, concurrency_cap=3, budget_usd=1.0, max_attempts=3),
        llm_client=_FakeLlmClient(script),
        pack=pack,
        runs_dir=tmp_path,
    )
    final_state = asyncio.run(engine.run())
    events = read_events(engine.run_dir)
    folded = fold_events(events)

    assert final_state == folded
    assert json.loads((engine.run_dir / "summary.json").read_text(encoding="utf-8")) == folded
    assert final_state["status"] == "completed"
    assert final_state["tasks"]["token_bucket"]["verified"] is True
    assert final_state["tasks"]["token_bucket"]["attempts_used"] == 2
    assert final_state["tasks"]["ttl_kv"]["verified"] is False
    assert final_state["tasks"]["fsm"]["verified"] is False
    assert all(c["status"] in ("passed", "failed") for c in final_state["checks"])
    assert compute_prefix_sha256(engine.run_dir) == final_state["totals"]["events_sha256"]

    # Guard-rejected attempt never ran pytest
    ttl_a1_pytests = [e for e in events if e["type"] == "pytest_finished" and e["data"]["task_id"] == "ttl_kv" and e["data"]["attempt"] == 1]
    assert len(ttl_a1_pytests) == 0


def test_engine_budget_cap_and_cancellation(tmp_path: Path) -> None:
    full_pack = load_pack("core-72")
    pack = _mini_pack(full_pack, ["token_bucket", "ttl_kv"])

    async def cheap_script(call_id, model_id, messages, kwargs) -> CallResult:
        await asyncio.sleep(0.05)
        return CallResult(
            ok=True,
            content="```python\nclass TokenBucket: pass\n```",
            error_summary=None,
            status_code=200,
            call_id=call_id,
            tokens={"input": 10, "output": 10, "cached_input": 0, "reasoning": 0},
            cost_usd=0.0005,
            cost_source="provider_reported",
            latency_ms=50,
            ttft_ms=10,
            provider_request_id="mock-b",
            finish_reason="stop",
            http_retries=0,
        )

    # Tiny budget triggers budget_exceeded cleanly
    eng_b = RunEngine(
        Settings(),
        RunConfig(lane_count=2, concurrency_cap=2, budget_usd=0.00001),
        llm_client=_FakeLlmClient(cheap_script),
        pack=pack,
        runs_dir=tmp_path / "b",
    )
    st_b = asyncio.run(eng_b.run())
    ev_b = read_events(eng_b.run_dir)
    assert any(e["type"] == "budget_exceeded" for e in ev_b)
    assert all(c["status"] in ("passed", "failed") for c in st_b["checks"])

    # Mid-run cancel leaves zero child processes and contiguous seq
    eng_c = RunEngine(
        Settings(),
        RunConfig(lane_count=2, concurrency_cap=2, budget_usd=1.0),
        llm_client=_FakeLlmClient(cheap_script),
        pack=pack,
        runs_dir=tmp_path / "c",
    )

    async def _run_and_cancel():
        task = asyncio.create_task(eng_c.run())
        await asyncio.sleep(0.03)
        eng_c.request_cancel()
        return await task

    st_c = asyncio.run(_run_and_cancel())
    assert st_c["status"] == "cancelled"
    ev_c = read_events(eng_c.run_dir)
    assert [e["seq"] for e in ev_c] == list(range(1, len(ev_c) + 1))
    assert len(psutil.Process().children(recursive=True)) == 0
