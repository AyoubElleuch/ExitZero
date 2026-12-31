"""Async multi-lane RunEngine with real pytest verification, clean-room review, and WAL recording."""

from __future__ import annotations

import asyncio
import hashlib
import json
import platform
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import pytest

from backend.config import Settings
from backend.extract import extract_for_language
from backend.guard import GuardResult, guard_code
from backend.native import RUNNER_NAMES, guard_native_code, require_native_runner, run_native_sandbox
from backend.llm import AimdLimiter, CallResult, LlmClient, sanitize_error_text
from backend.models_cfg import ModelRegistry, load_models_config
from backend.pack import TaskPack, TaskSpec, load_pack
from backend.planner import plan_queue
from backend.prompts import (
    build_initial_user_prompt,
    build_messages,
    build_repair_user_prompt,
    build_review_triage_messages,
)
from backend.recorder import (
    RunRecorder,
    compute_prefix_sha256,
    make_run_id,
    read_events,
    utc_now_iso_ms,
    write_json_atomic,
)
from backend.sandbox import ActiveSandboxRegistry, SandboxResult, run_pytest_sandbox
from backend.state import apply_event_in_place, initial_state, r8
from backend.stream_metrics import aggregate_stream_measurements


@dataclass
class RunConfig:
    pack_id: str = "core-72"
    executor_model: Optional[str] = None
    orchestrator_model: Optional[str] = None
    lane_count: int = 10
    concurrency_cap: int = 10
    effort: str = "low"
    max_output_tokens: int = 4096
    budget_usd: float = 2.0
    max_attempts: int = 3
    pytest_timeout_s: float = 15.0
    llm_review: bool = False
    cache_ttl: str = "5m"
    context_tokens: int = 0
    sandbox_mode: str = "local"
    docker_image: str = "python:3.11-slim"
    prompt_options: dict[str, bool] = field(
        default_factory=lambda: {"spec": True, "sig": True, "trace": True}
    )
    baseline_run_id: Optional[str] = None


def _sha256_str(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class RunEngine:
    """Executes one ExitZero run end-to-end with WAL events and on-disk artifacts."""

    def __init__(
        self,
        settings: Settings,
        cfg: RunConfig,
        *,
        registry: Optional[ModelRegistry] = None,
        llm_client: Optional[LlmClient] = None,
        pack: Optional[TaskPack] = None,
        runs_dir: Optional[Path] = None,
        run_id: Optional[str] = None,
        on_event: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        self.settings = settings
        self.cfg = cfg
        self.registry = registry or load_models_config(settings)
        self.registry.validate_concurrency_cap(cfg.concurrency_cap)
        self._owns_llm_client = llm_client is None
        self.llm_client = llm_client or LlmClient(settings, self.registry)
        self.pack = pack or load_pack(cfg.pack_id, tasks_dir=settings.tasks_dir)
        # Native workers must qualify before any generation/model spend.
        self.native_runners = [
            require_native_runner(language)
            for language in sorted({spec.language for spec in self.pack.tasks.values()} - {"python"})
        ]
        self.runs_dir = runs_dir or settings.runs_dir
        self.run_id = run_id or make_run_id()
        self.run_dir = self.runs_dir / self.run_id
        self._external_on_event = on_event

        self.executor_model = (
            cfg.executor_model or settings.executor_model or self.registry.default_executor_model
        )
        self.orchestrator_model = (
            cfg.orchestrator_model
            if cfg.orchestrator_model is not None
            else (
                (settings.orchestrator_model or self.registry.default_orchestrator_model)
                if cfg.llm_review
                else None
            )
        )
        if not self.orchestrator_model:
            self.cfg.llm_review = False

        self.recorder = RunRecorder(self.run_id, self.run_dir, on_event=self._handle_recorded_event)
        self.state: dict[str, Any] = initial_state()
        self.cancel_event = asyncio.Event()
        self.active_sandboxes = ActiveSandboxRegistry()
        self.limiter = AimdLimiter(min(cfg.concurrency_cap, cfg.lane_count))

        self._budget_lock = asyncio.Lock()
        self._reserved_usd: float = 0.0
        self._budget_exceeded_flag = False
        self._budget_event_emitted = False

        self._call_counter = 0
        self._cost_lock = asyncio.Lock()
        self._cost_usd_total = 0.0
        self._cost_by_model: dict[str, float] = {}
        self._tokens_total = {"input": 0, "output": 0, "cached_input": 0, "reasoning": 0, "total": 0}
        self._llm_calls_count = 0
        self._provider_reported_calls = 0

        self._passing_code_by_task: dict[str, str] = {}
        self._last_checkpoint_t = 0.0
        self._manifest: dict[str, Any] = {}
        self._check_index_map: dict[tuple[str, str], int] = {}
        idx = 0
        for tid in self.pack.task_ids:
            for tn in self.pack.tasks[tid].test_names:
                self._check_index_map[(tid, tn)] = idx
                idx += 1

    def _handle_recorded_event(self, ev: dict[str, Any]) -> None:
        apply_event_in_place(self.state, ev)
        now = time.monotonic()
        if (now - self._last_checkpoint_t) >= 5.0:
            self._last_checkpoint_t = now
            try:
                write_json_atomic(self.run_dir / "summary.json", self.state)
            except Exception:
                pass
        if self._external_on_event is not None:
            self._external_on_event(ev)

    async def emit(self, event_type: str, data: dict[str, Any]) -> dict[str, Any]:
        return await self.recorder.emit(event_type, data)

    def request_cancel(self) -> None:
        """Signal cooperative cancellation and immediately kill active sandbox processes."""
        self.cancel_event.set()
        self.active_sandboxes.terminate_all()
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.limiter.wake_all())
        except RuntimeError:
            pass

    def _next_call_id(self, attempt: int) -> str:
        self._call_counter += 1
        return f"call-{self._call_counter:04d}-a{attempt}"

    async def _try_reserve_budget(self, model_id: str, max_out: int) -> tuple[bool, float]:
        est = self.registry.estimate_worst_case_call_usd(model_id, max_out)
        async with self._budget_lock:
            if self._budget_exceeded_flag:
                return False, 0.0
            first_call = self._cost_usd_total == 0.0 and self._reserved_usd == 0.0
            if (self._cost_usd_total + self._reserved_usd + est) > self.cfg.budget_usd:
                if not (first_call and est <= self.cfg.budget_usd):
                    self._budget_exceeded_flag = True
                    return False, 0.0
            self._reserved_usd += est
            return True, est

    async def _release_budget(self, est: float) -> None:
        async with self._budget_lock:
            self._reserved_usd = max(0.0, self._reserved_usd - est)

    async def _record_cost_and_emit(self, model_id: str, res: CallResult) -> None:
        async with self._cost_lock:
            self._llm_calls_count += 1
            if res.cost_source == "provider_reported":
                self._provider_reported_calls += 1
            self._cost_usd_total += res.cost_usd
            self._cost_by_model[model_id] = self._cost_by_model.get(model_id, 0.0) + res.cost_usd
            self._tokens_total["input"] += res.tokens["input"]
            self._tokens_total["output"] += res.tokens["output"]
            self._tokens_total["cached_input"] += res.tokens["cached_input"]
            self._tokens_total["reasoning"] += res.tokens["reasoning"]
            self._tokens_total["total"] = self._tokens_total["input"] + self._tokens_total["output"]
            exact_ratio = round(self._provider_reported_calls / max(1, self._llm_calls_count), 3)
            payload = {
                "cost_usd_total": r8(self._cost_usd_total),
                "cost_by_model": {k: r8(v) for k, v in self._cost_by_model.items()},
                "tokens": dict(self._tokens_total),
                "llm_calls": self._llm_calls_count,
                "exact_cost_ratio": exact_ratio,
                "budget_usd": r8(self.cfg.budget_usd),
                "active_llm_limit": self.limiter.current_limit,
            }
        await self.emit("cost_updated", payload)

    async def _emit_budget_exceeded_once(self, pending_ids: list[str]) -> None:
        async with self._budget_lock:
            if self._budget_event_emitted:
                return
            self._budget_event_emitted = True
            spent = r8(self._cost_usd_total)
        await self.emit(
            "budget_exceeded",
            {
                "budget_usd": r8(self.cfg.budget_usd),
                "spent_usd": spent,
                "pending_task_ids": pending_ids,
            },
        )

    def _artifact_attempt_dir(self, task_id: str, attempt: int) -> Path:
        d = self.run_dir / "artifacts" / "tasks" / task_id / f"attempt_{attempt}"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _persist_llm_artifact(self, call_id: str, payload: dict[str, Any]) -> None:
        p = self.run_dir / "artifacts" / "llm" / f"{call_id}.json"
        write_json_atomic(p, payload)

    async def _emit_unresolved_checks(
        self,
        task_id: str,
        worker_id: Optional[str],
        attempt: int,
        reason: str,
        message: str,
    ) -> None:
        spec = self.pack.tasks[task_id]
        for tn in spec.test_names:
            c_idx = self._check_index_map[(task_id, tn)]
            cur = self.state["checks"][c_idx]
            if cur["status"] in ("pending", "testing"):
                await self.emit(
                    "check_failed",
                    {
                        "worker_id": worker_id,
                        "task_id": task_id,
                        "attempt": max(1, attempt),
                        "suite": "attempt",
                        "check_index": c_idx,
                        "test_name": tn,
                        "reason": reason,
                        "outcome": reason,
                        "duration_ms": 0,
                        "pytest_exit_code": None,
                        "message": message[:500],
                    },
                )

    async def _run_lane(
        self,
        lane_idx: int,
        task_queue: asyncio.Queue[str],
        executor: ThreadPoolExecutor,
    ) -> None:
        lane_id = f"exec-{lane_idx + 1:02d}"
        lane_task_count = 0
        last_verified: Optional[bool] = None
        loop = asyncio.get_running_loop()

        while not self.cancel_event.is_set():
            try:
                task_id = task_queue.get_nowait()
            except asyncio.QueueEmpty:
                status = "failed" if last_verified is False else "done"
                detail = (
                    "last task unresolved; queue empty"
                    if last_verified is False
                    else "no tasks remaining"
                )
                await self.emit(
                    "worker_status",
                    {
                        "worker_id": lane_id,
                        "task_id": None,
                        "status": status,
                        "phase": "idle",
                        "attempt": 0,
                        "detail": detail,
                    },
                )
                break

            try:
                spec = self.pack.tasks[task_id]
                lane_task_count += 1
                task_started_t = self.recorder.current_elapsed_ms()
                await self.emit(
                    "task_assigned",
                    {
                        "worker_id": lane_id,
                        "task_id": task_id,
                        "tag": spec.tag,
                        "queue_depth": task_queue.qsize(),
                        "lane_task_index": lane_task_count,
                    },
                )

                task_passed = False
                attempts_run = 0
                task_cost = 0.0
                task_tokens = 0
                prev_code = ""
                prev_failures: list[dict[str, Any]] = []
                prev_pytest_out = ""
                stopped_by_budget = False

                for attempt in range(1, self.cfg.max_attempts + 1):
                    if self.cancel_event.is_set():
                        break

                    ok_budget, reserved = await self._try_reserve_budget(
                        self.executor_model, self.cfg.max_output_tokens
                    )
                    if not ok_budget:
                        stopped_by_budget = True
                        pending = [
                            tid
                            for tid, tinfo in self.state["tasks"].items()
                            if tinfo["status"] == "queued"
                        ]
                        await self._emit_budget_exceeded_once(pending)
                        break

                    attempts_run = attempt
                    att_started_t = self.recorder.current_elapsed_ms()
                    att_dir = self._artifact_attempt_dir(task_id, attempt)
                    purpose = "repair" if attempt > 1 else "code"
                    user_prompt = (
                        build_repair_user_prompt(
                            spec, prev_code, prev_failures, prev_pytest_out, self.cfg.prompt_options
                        )
                        if attempt > 1
                        else build_initial_user_prompt(spec, self.cfg.prompt_options)
                    )
                    messages = build_messages(user_prompt, spec.language, context_tokens=self.cfg.context_tokens)
                    (att_dir / "prompt.txt").write_text(user_prompt, encoding="utf-8")

                    call_id = self._next_call_id(attempt)
                    call_res: Optional[CallResult] = None
                    try:
                        async def _on_queued() -> None:
                            await self.emit(
                                "worker_status",
                                {
                                    "worker_id": lane_id,
                                    "task_id": task_id,
                                    "status": "queued",
                                    "phase": "repairing" if attempt > 1 else "generating",
                                    "attempt": attempt,
                                    "detail": "waiting upstream slot",
                                },
                            )

                        async def _on_acquired() -> None:
                            await self.emit(
                                "worker_status",
                                {
                                    "worker_id": lane_id,
                                    "task_id": task_id,
                                    "status": "running",
                                    "phase": "repairing" if attempt > 1 else "generating",
                                    "attempt": attempt,
                                    "detail": f"R{attempt} {'repair' if attempt > 1 else 'generate'}",
                                },
                            )

                        await self.limiter.acquire(
                            on_queued=_on_queued,
                            on_acquired=_on_acquired,
                            cancel_event=self.cancel_event,
                        )
                        try:
                            await self.emit(
                                "worker_status",
                                {
                                    "worker_id": lane_id,
                                    "task_id": task_id,
                                    "status": "running",
                                    "phase": "repairing" if attempt > 1 else "generating",
                                    "attempt": attempt,
                                    "detail": f"R{attempt} {'repair' if attempt > 1 else 'generate'}",
                                },
                            )
                            await self.emit(
                                "llm_call_started",
                                {
                                    "call_id": call_id,
                                    "worker_id": lane_id,
                                    "task_id": task_id,
                                    "purpose": purpose,
                                    "attempt": attempt,
                                    "model": self.executor_model,
                                    "base_url_host": self.llm_client.base_url_host(self.executor_model),
                                    "effort": self.cfg.effort,
                                    "max_output_tokens": self.cfg.max_output_tokens,
                                },
                            )

                            async def _on_progress(sc: int, sr: int, cps: float) -> None:
                                await self.emit(
                                    "worker_progress",
                                    {
                                        "call_id": call_id,
                                        "worker_id": lane_id,
                                        "task_id": task_id,
                                        "streamed_chars": sc,
                                        "streamed_reasoning_chars": sr,
                                        "chars_per_sec": cps,
                                    },
                                )

                            async def _on_throttled(
                                scope: str, retry_ms: int, http_att: int, lim: int, msg: str
                            ) -> None:
                                await self.emit(
                                    "llm_throttled",
                                    {
                                        "worker_id": lane_id,
                                        "model": self.executor_model,
                                        "scope": scope,
                                        "retry_after_ms": retry_ms,
                                        "http_attempt": http_att,
                                        "concurrency_limit": lim,
                                        "message": msg[:160],
                                    },
                                )

                            call_res = await self.llm_client.complete(
                                call_id=call_id,
                                model_id=self.executor_model,
                                messages=messages,
                                max_output_tokens=self.cfg.max_output_tokens,
                                effort=self.cfg.effort,
                                cache_ttl=self.cfg.cache_ttl,
                                limiter=self.limiter,
                                on_progress=_on_progress,
                                on_throttled=_on_throttled,
                                cancel_event=self.cancel_event,
                            )
                        finally:
                            await self.limiter.release()
                    except asyncio.CancelledError:
                        await self._release_budget(reserved)
                        break
                    finally:
                        await self._release_budget(reserved)

                    assert call_res is not None
                    task_cost += call_res.cost_usd
                    task_tokens += call_res.tokens["input"] + call_res.tokens["output"]

                    # Persist LLM call artifact BEFORE emitting llm_call_finished
                    (att_dir / "raw_response.txt").write_text(call_res.content or "", encoding="utf-8")
                    self._persist_llm_artifact(
                        call_id,
                        {
                            "call_id": call_id,
                            "worker_id": lane_id,
                            "task_id": task_id,
                            "attempt": attempt,
                            "purpose": purpose,
                            "model": self.executor_model,
                            "effort": self.cfg.effort,
                            "ok": call_res.ok,
                            "provider_request_id": call_res.provider_request_id,
                            "gateway_request_id": call_res.gateway_request_id,
                            "latency_ms": call_res.latency_ms,
                            "ttft_ms": call_res.ttft_ms,
                            "stream_timing": call_res.stream_timing,
                            "tokens": call_res.tokens,
                            "cost_usd": call_res.cost_usd,
                            "cost_source": call_res.cost_source,
                            "finish_reason": call_res.finish_reason,
                            "http_retries": call_res.http_retries,
                            "param_fallbacks": call_res.param_fallbacks,
                            "error_summary": call_res.error_summary,
                            "usage_missing": call_res.usage_missing,
                        },
                    )
                    await self.emit(
                        "llm_call_finished",
                        {
                            "call_id": call_id,
                            "worker_id": lane_id,
                            "task_id": task_id,
                            "purpose": purpose,
                            "attempt": attempt,
                            "model": self.executor_model,
                            "ok": call_res.ok,
                            "provider_request_id": call_res.provider_request_id,
                            "latency_ms": call_res.latency_ms,
                            "ttft_ms": call_res.ttft_ms,
                            "stream_timing": call_res.stream_timing,
                            "tokens": call_res.tokens,
                            "cost_usd": r8(call_res.cost_usd),
                            "cost_source": call_res.cost_source,
                            "finish_reason": call_res.finish_reason,
                            "http_retries": call_res.http_retries,
                            "param_fallbacks": call_res.param_fallbacks,
                            "error_summary": call_res.error_summary,
                        },
                    )
                    await self._record_cost_and_emit(self.executor_model, call_res)

                    if self.cancel_event.is_set():
                        break

                    attempt_outcome = "failed"
                    passed_count = 0
                    checks_record: list[dict[str, Any]] = []

                    if not call_res.ok:
                        attempt_outcome = "llm_error"
                        err_msg = (call_res.error_summary or "LLM request failed")[:500]
                        for tn in spec.test_names:
                            c_idx = self._check_index_map[(task_id, tn)]
                            checks_record.append(
                                {"test_name": tn, "status": "failed", "reason": "llm_error", "message": err_msg}
                            )
                        write_json_atomic(att_dir / "checks.json", checks_record)
                        write_json_atomic(
                            att_dir / "meta.json",
                            {"task_id": task_id, "attempt": attempt, "call_id": call_id, "outcome": attempt_outcome},
                        )
                        for tn in spec.test_names:
                            c_idx = self._check_index_map[(task_id, tn)]
                            await self.emit(
                                "check_failed",
                                {
                                    "worker_id": lane_id,
                                    "task_id": task_id,
                                    "attempt": attempt,
                                    "suite": "attempt",
                                    "check_index": c_idx,
                                    "test_name": tn,
                                    "reason": "llm_error",
                                    "outcome": "llm_error",
                                    "duration_ms": 0,
                                    "pytest_exit_code": None,
                                    "message": err_msg,
                                },
                            )
                        prev_failures = checks_record
                        prev_pytest_out = ""
                    else:
                        code, method = extract_for_language(call_res.content, spec.language)
                        guard = (
                            (guard_code(code) if spec.language == "python" else guard_native_code(code, spec.language))
                            if code is not None
                            else GuardResult(ok=False, errors=[f"no {spec.language} code block found"], syntax_error=False)
                        )
                        code_ref: Optional[str] = None
                        code_bytes = 0
                        code_sha: Optional[str] = None
                        if code is not None:
                            code_name = "code" + Path(spec.entry_file).suffix
                            (att_dir / code_name).write_text(code, encoding="utf-8")
                            code_ref = f"artifacts/tasks/{task_id}/attempt_{attempt}/{code_name}"
                            code_bytes = len(code.encode("utf-8"))
                            code_sha = _sha256_str(code)
                            prev_code = code

                        await self.emit(
                            "code_generated",
                            {
                                "worker_id": lane_id,
                                "task_id": task_id,
                                "attempt": attempt,
                                "code_ref": code_ref,
                                "code_bytes": code_bytes,
                                "sha256": code_sha,
                                "extract_method": method,
                                "ast_guard_passed": guard.ok,
                                "ast_guard_errors": guard.errors,
                            },
                        )

                        if code is None or not guard.ok:
                            if code is None:
                                reason = "llm_error"
                            elif guard.syntax_error:
                                reason = "syntax_error"
                            else:
                                reason = "guard_rejected"
                            attempt_outcome = reason
                            err_msg = (guard.errors[0] if guard.errors else "extraction failed")[:500]
                            for tn in spec.test_names:
                                checks_record.append(
                                    {"test_name": tn, "status": "failed", "reason": reason, "message": err_msg}
                                )
                            write_json_atomic(att_dir / "checks.json", checks_record)
                            write_json_atomic(
                                att_dir / "meta.json",
                                {
                                    "task_id": task_id,
                                    "attempt": attempt,
                                    "call_id": call_id,
                                    "extract_method": method,
                                    "guard_errors": guard.errors,
                                    "outcome": attempt_outcome,
                                },
                            )
                            for tn in spec.test_names:
                                c_idx = self._check_index_map[(task_id, tn)]
                                await self.emit(
                                    "check_failed",
                                    {
                                        "worker_id": lane_id,
                                        "task_id": task_id,
                                        "attempt": attempt,
                                        "suite": "attempt",
                                        "check_index": c_idx,
                                        "test_name": tn,
                                        "reason": reason,
                                        "outcome": reason,
                                        "duration_ms": 0,
                                        "pytest_exit_code": None,
                                        "message": err_msg,
                                    },
                                )
                            prev_failures = checks_record
                            prev_pytest_out = ""
                        else:
                            await self.emit(
                                "worker_status",
                                {
                                    "worker_id": lane_id,
                                    "task_id": task_id,
                                    "status": "running",
                                    "phase": "testing",
                                    "attempt": attempt,
                                    "detail": f"R{attempt} {RUNNER_NAMES[spec.language]}",
                                },
                            )
                            tests_ref = [
                                {"check_index": self._check_index_map[(task_id, tn)], "test_name": tn}
                                for tn in spec.test_names
                            ]
                            await self.emit(
                                "check_started",
                                {
                                    "worker_id": lane_id,
                                    "task_id": task_id,
                                    "attempt": attempt,
                                    "suite": "attempt",
                                    "tests": tests_ref,
                                    "timeout_s": self._sandbox_timeout(spec),
                                    "pid": None,
                                },
                            )

                            sb_dir = self.run_dir / "sandbox" / task_id / f"a{attempt}"
                            sres: SandboxResult = await loop.run_in_executor(
                                executor,
                                lambda: self._run_task_sandbox(spec, sb_dir, code),
                            )

                            # Persist pytest artifacts BEFORE emitting pytest_finished
                            (att_dir / "pytest_output.txt").write_text(sres.output_text, encoding="utf-8")
                            write_json_atomic(att_dir / "checks.json", sres.results)
                            write_json_atomic(
                                att_dir / "meta.json",
                                {
                                    "task_id": task_id,
                                    "attempt": attempt,
                                    "call_id": call_id,
                                    "extract_method": method,
                                    "exit_code": sres.exit_code,
                                    "timed_out": sres.timed_out,
                                    "output_truncated": sres.output_truncated,
                                    "pid": sres.pid,
                                },
                            )

                            for r in sres.results:
                                c_idx = self._check_index_map[(task_id, r["test_name"])]
                                if r["status"] == "passed":
                                    await self.emit(
                                        "check_passed",
                                        {
                                            "worker_id": lane_id,
                                            "task_id": task_id,
                                            "attempt": attempt,
                                            "suite": "attempt",
                                            "check_index": c_idx,
                                            "test_name": r["test_name"],
                                            "outcome": "passed",
                                            "duration_ms": r["duration_ms"],
                                            "pytest_exit_code": sres.exit_code,
                                        },
                                    )
                                else:
                                    await self.emit(
                                        "check_failed",
                                        {
                                            "worker_id": lane_id,
                                            "task_id": task_id,
                                            "attempt": attempt,
                                            "suite": "attempt",
                                            "check_index": c_idx,
                                            "test_name": r["test_name"],
                                            "reason": r["reason"],
                                            "outcome": r["outcome"],
                                            "duration_ms": r["duration_ms"],
                                            "pytest_exit_code": sres.exit_code,
                                            "message": (r.get("message") or "failed")[:500],
                                        },
                                    )

                            await self.emit(
                                "pytest_finished",
                                {
                                    "worker_id": lane_id,
                                    "task_id": task_id,
                                    "attempt": attempt,
                                    "suite": "attempt",
                                    "exit_code": sres.exit_code,
                                    "timed_out": sres.timed_out,
                                    "duration_ms": sres.duration_ms,
                                    "passed_count": sres.passed_count,
                                    "failed_count": sres.failed_count,
                                    "output_ref": f"artifacts/tasks/{task_id}/attempt_{attempt}/pytest_output.txt",
                                    "stdout_tail": sres.stdout_tail,
                                },
                            )
                            passed_count = sres.passed_count
                            if sres.suite_passed:
                                attempt_outcome = "passed"
                                self._passing_code_by_task[task_id] = code
                            elif sres.timed_out:
                                attempt_outcome = "timeout"
                            elif any(r["reason"] == "collection_error" for r in sres.results):
                                attempt_outcome = "collection_error"
                            else:
                                attempt_outcome = "failed"
                            prev_failures = [r for r in sres.results if r["status"] != "passed"]
                            prev_pytest_out = sres.output_text

                    att_dur = max(0, self.recorder.current_elapsed_ms() - att_started_t)
                    await self.emit(
                        "attempt_finished",
                        {
                            "worker_id": lane_id,
                            "task_id": task_id,
                            "attempt": attempt,
                            "passed_count": passed_count,
                            "failed_count": 4 - passed_count,
                            "total_checks": 4,
                            "outcome": attempt_outcome,
                            "duration_ms": att_dur,
                        },
                    )

                    if attempt_outcome == "passed":
                        task_passed = True
                        break

                    if (
                        attempt < self.cfg.max_attempts
                        and not self.cancel_event.is_set()
                        and not self._budget_exceeded_flag
                    ):
                        await self.emit(
                            "retry_scheduled",
                            {
                                "worker_id": lane_id,
                                "task_id": task_id,
                                "failed_attempt": attempt,
                                "next_attempt": attempt + 1,
                                "reason": attempt_outcome,
                                "failing_tests": [f["test_name"] for f in prev_failures],
                                "delay_ms": 0,
                            },
                        )

                if task_passed:
                    t_status = "verified"
                    verified_flag = True
                elif self.cancel_event.is_set():
                    t_status = "cancelled"
                    verified_flag = False
                    await self._emit_unresolved_checks(
                        task_id, lane_id, attempts_run, "cancelled", "run cancelled"
                    )
                elif stopped_by_budget or self._budget_exceeded_flag:
                    t_status = "cancelled"
                    verified_flag = False
                    await self._emit_unresolved_checks(
                        task_id, lane_id, attempts_run, "budget_exceeded", "run budget exceeded"
                    )
                else:
                    t_status = "failed"
                    verified_flag = False
                    await self._emit_unresolved_checks(
                        task_id, lane_id, attempts_run, "error", "attempt unresolved"
                    )

                last_verified = verified_flag
                final_passed = sum(
                    1
                    for c in self.state["checks"]
                    if c["task_id"] == task_id and c["status"] == "passed"
                )
                t_dur = max(0, self.recorder.current_elapsed_ms() - task_started_t)
                await self.emit(
                    "task_finished",
                    {
                        "task_id": task_id,
                        "worker_id": lane_id,
                        "status": t_status,
                        "passed": final_passed,
                        "total_checks": 4,
                        "verified": verified_flag,
                        "attempts_used": attempts_run,
                        "total_cost_usd": r8(task_cost),
                        "total_tokens": task_tokens,
                        "duration_ms": t_dur,
                    },
                )
            finally:
                task_queue.task_done()

    async def _run_review_stage(self, executor: ThreadPoolExecutor) -> None:
        candidates = [
            tid
            for tid in self.pack.task_ids
            if self.state["tasks"][tid]["verified"] and tid in self._passing_code_by_task
        ]
        await self.emit("stage_changed", {"stage": "review", "reason": "clean-room re-verification"})
        await self.emit(
            "review_started",
            {
                "candidate_task_ids": candidates,
                "clean_room": True,
                "llm_review_enabled": bool(self.cfg.llm_review and self.orchestrator_model),
                "orchestrator_model": self.orchestrator_model if self.cfg.llm_review else None,
            },
        )
        rev_t0 = time.monotonic()
        sem = asyncio.Semaphore(5)
        loop = asyncio.get_running_loop()

        async def _verify_one(tid: str) -> bool:
            async with sem:
                if self.cancel_event.is_set():
                    return False
                spec = self.pack.tasks[tid]
                code = self._passing_code_by_task[tid]
                att_num = max(1, int(self.state["tasks"][tid]["attempts_used"]))
                tests_ref = [
                    {"check_index": self._check_index_map[(tid, tn)], "test_name": tn}
                    for tn in spec.test_names
                ]
                await self.emit(
                    "check_started",
                    {
                        "worker_id": None,
                        "task_id": tid,
                        "attempt": att_num,
                        "suite": "review",
                        "tests": tests_ref,
                        "timeout_s": self._sandbox_timeout(spec),
                        "pid": None,
                    },
                )
                rev_dir = self.run_dir / "review_sandbox" / tid
                sres: SandboxResult = await loop.run_in_executor(
                    executor,
                    lambda: self._run_task_sandbox(spec, rev_dir, code),
                )
                write_json_atomic(
                    self.run_dir / "artifacts" / "review" / f"{tid}.json",
                    {
                        "task_id": tid,
                        "clean_room_ok": sres.suite_passed,
                        "clean_room_passed": sres.passed_count,
                        "exit_code": sres.exit_code,
                        "timed_out": sres.timed_out,
                        "duration_ms": sres.duration_ms,
                        "output_tail": sres.stdout_tail,
                        "results": sres.results,
                    },
                )
                for r in sres.results:
                    c_idx = self._check_index_map[(tid, r["test_name"])]
                    if r["status"] == "passed":
                        await self.emit(
                            "check_passed",
                            {
                                "worker_id": None,
                                "task_id": tid,
                                "attempt": att_num,
                                "suite": "review",
                                "check_index": c_idx,
                                "test_name": r["test_name"],
                                "outcome": "passed",
                                "duration_ms": r["duration_ms"],
                                "pytest_exit_code": sres.exit_code,
                            },
                        )
                    else:
                        await self.emit(
                            "check_failed",
                            {
                                "worker_id": None,
                                "task_id": tid,
                                "attempt": att_num,
                                "suite": "review",
                                "check_index": c_idx,
                                "test_name": r["test_name"],
                                "reason": r["reason"],
                                "outcome": r["outcome"],
                                "duration_ms": r["duration_ms"],
                                "pytest_exit_code": sres.exit_code,
                                "message": (r.get("message") or "clean-room failure")[:500],
                            },
                        )
                await self.emit(
                    "review_task_result",
                    {
                        "task_id": tid,
                        "clean_room_ok": sres.suite_passed,
                        "clean_room_passed": sres.passed_count,
                        "exit_code": sres.exit_code,
                        "timed_out": sres.timed_out,
                        "duration_ms": sres.duration_ms,
                        "output_tail": sres.stdout_tail,
                    },
                )
                return sres.suite_passed

        async def _triage_llm() -> tuple[Optional[str], list[dict[str, str]], float]:
            if not (self.cfg.llm_review and self.orchestrator_model):
                return None, [], 0.0
            failed_tasks = [
                {
                    "task_id": tid,
                    "passed": self.state["tasks"][tid]["last_passed_count"],
                    "errors": [
                        c["message"]
                        for c in self.state["checks"]
                        if c["task_id"] == tid and c["status"] != "passed" and c["message"]
                    ][:2],
                }
                for tid in self.pack.task_ids
                if not self.state["tasks"][tid]["verified"]
            ]
            if not failed_tasks:
                return "All tasks verified; no unresolved failures.", [], 0.0
            call_id = self._next_call_id(0)
            await self.emit(
                "llm_call_started",
                {
                    "call_id": call_id,
                    "worker_id": None,
                    "task_id": None,
                    "purpose": "review_triage",
                    "attempt": 0,
                    "model": self.orchestrator_model,
                    "base_url_host": self.llm_client.base_url_host(self.orchestrator_model),
                    "effort": "low",
                    "max_output_tokens": 600,
                },
            )
            try:
                res = await asyncio.wait_for(
                    self.llm_client.complete(
                        call_id=call_id,
                        model_id=self.orchestrator_model,
                        messages=build_review_triage_messages(failed_tasks),
                        max_output_tokens=600,
                        effort="low",
                        cancel_event=self.cancel_event,
                    ),
                    timeout=45.0,
                )
            except Exception as exc:
                msg = sanitize_error_text(str(exc))
                return f"LLM triage unavailable ({msg[:80]}); clean-room verification completed", [], 0.0

            await self.emit(
                "llm_call_finished",
                {
                    "call_id": call_id,
                    "worker_id": None,
                    "task_id": None,
                    "purpose": "review_triage",
                    "attempt": 0,
                    "model": self.orchestrator_model,
                    "ok": res.ok,
                    "provider_request_id": res.provider_request_id,
                    "latency_ms": res.latency_ms,
                    "ttft_ms": res.ttft_ms,
                    "stream_timing": res.stream_timing,
                    "tokens": res.tokens,
                    "cost_usd": r8(res.cost_usd),
                    "cost_source": res.cost_source,
                    "finish_reason": res.finish_reason,
                    "http_retries": res.http_retries,
                    "param_fallbacks": res.param_fallbacks,
                    "error_summary": res.error_summary,
                },
            )
            await self._record_cost_and_emit(self.orchestrator_model, res)
            if not res.ok:
                return (
                    f"LLM triage unavailable ({res.status_code}); clean-room verification completed",
                    [],
                    res.cost_usd,
                )
            try:
                parsed = json.loads(res.content.strip())
                summary = str(parsed.get("summary") or res.content[:300])
                rcs = [
                    {"task_id": str(x["task_id"]), "summary": str(x["summary"])}
                    for x in (parsed.get("root_causes") or [])
                    if isinstance(x, dict) and "task_id" in x and "summary" in x
                ]
                return summary, rcs, res.cost_usd
            except Exception:
                return res.content.strip()[:400], [], res.cost_usd

        clean_tasks = [asyncio.create_task(_verify_one(tid)) for tid in candidates]
        triage_task = asyncio.create_task(_triage_llm())
        clean_results = await asyncio.gather(*clean_tasks, return_exceptions=True)
        orch_summary, root_causes, orch_cost = await triage_task

        clean_ok_count = sum(1 for r in clean_results if r is True)
        verified_total = sum(1 for t in self.state["tasks"].values() if t["verified"])
        rev_dur_ms = int((time.monotonic() - rev_t0) * 1000)

        await self.emit(
            "review_completed",
            {
                "clean_room_ok_tasks": clean_ok_count,
                "total_candidates": len(candidates),
                "tasks_verified_total": verified_total,
                "orchestrator_summary": orch_summary,
                "root_causes": root_causes,
                "duration_ms": rev_dur_ms,
                "orchestrator_cost_usd": r8(orch_cost),
            },
        )

    def _sandbox_timeout(self, spec: TaskSpec) -> float:
        if spec.language == "python":
            return self.cfg.pytest_timeout_s
        return max(self.cfg.pytest_timeout_s, spec.pytest_timeout_s)

    def _run_task_sandbox(self, spec: TaskSpec, directory: Path, code: str) -> SandboxResult:
        args = dict(attempt_dir=directory, test_source_file=spec.test_file, code=code,
                    test_names=list(spec.test_names), timeout_s=self._sandbox_timeout(spec),
                    active_registry=self.active_sandboxes)
        if spec.language == "python":
            return run_pytest_sandbox(
                **args,
                sandbox_mode=self.cfg.sandbox_mode,
                docker_image=self.cfg.docker_image,
            )
        return run_native_sandbox(language=spec.language, **args)

    async def run(self) -> dict[str, Any]:
        """Execute full run lifecycle and return final RunState."""
        started_at = utc_now_iso_ms()
        pricing_models = [self.executor_model]
        if self.orchestrator_model and self.orchestrator_model not in pricing_models:
            pricing_models.append(self.orchestrator_model)
        pricing_snap = self.registry.pricing_snapshot(pricing_models)

        runner_info = {
            "platform": sys.platform,
            "python_version": platform.python_version(),
            "pytest_version": pytest.__version__,
        }
        tasks_meta = [
            {
                "task_id": tid,
                "title": self.pack.tasks[tid].title,
                "tag": self.pack.tasks[tid].tag,
                "test_names": list(self.pack.tasks[tid].test_names),
            }
            for tid in self.pack.task_ids
        ]
        cfg_dict = {
            "lane_count": self.cfg.lane_count,
            "concurrency_cap": self.cfg.concurrency_cap,
            "effort": self.cfg.effort,
            "max_output_tokens": self.cfg.max_output_tokens,
            "budget_usd": r8(self.cfg.budget_usd),
            "max_attempts": self.cfg.max_attempts,
            "pytest_timeout_s": r8(self.cfg.pytest_timeout_s),
            "llm_review": bool(self.cfg.llm_review),
            "cache_ttl": self.cfg.cache_ttl,
            "prompt_options": dict(self.cfg.prompt_options),
        }

        self._manifest = {
            "schema_version": 1,
            "run_id": self.run_id,
            "pack_id": self.pack.pack_id,
            "pack_version": self.pack.version,
            "pack_hash": self.pack.pack_hash,
            "status": "running",
            "started_at": started_at,
            "ended_at": None,
            "wall_time_ms": None,
            "models": {
                "executor": self.executor_model,
                "orchestrator": self.orchestrator_model if self.cfg.llm_review else None,
            },
            "config": cfg_dict,
            "configured_runtime_effort_at_start": self.settings.local_profiles().get(self.executor_model, {}).get("runtime_effort"),
            "pricing_snapshot": pricing_snap,
            "runner": runner_info,
            "baseline_run_id": self.cfg.baseline_run_id,
            "totals": None,
            "provenance": {
                "events_sha256_raw_prefix": None,
                "exported_events_sha256": None,
                "exporter_version": None,
                "scrubbed_for_public": False,
            },
        }
        if self.native_runners:
            self._manifest["native_runners"] = self.native_runners
        write_json_atomic(self.run_dir / "manifest.json", self._manifest)

        executor = ThreadPoolExecutor(max_workers=max(12, self.cfg.lane_count + 2))
        terminal_status = "completed"
        try:
            await self.emit(
                "run_started",
                {
                    "pack_id": self.pack.pack_id,
                    "pack_version": self.pack.version,
                    "pack_hash": self.pack.pack_hash,
                    "models": dict(self._manifest["models"]),
                    "config": cfg_dict,
                    "pricing_snapshot": pricing_snap,
                    "runner": runner_info,
                    "tasks": tasks_meta,
                    "baseline_run_id": self.cfg.baseline_run_id,
                },
            )

            plan = plan_queue(self.pack, self.cfg.lane_count, runs_dir=self.runs_dir)
            await self.emit("stage_changed", {"stage": "spawn", "reason": f"spawning {self.cfg.lane_count} lanes"})
            await self.emit(
                "plan_created",
                {
                    "policy": plan.policy,
                    "orchestrator_kind": plan.orchestrator_kind,
                    "queue_order": plan.queue_order,
                    "assignments": plan.assignments,
                    "estimated_durations_ms": plan.estimated_durations_ms,
                    "history_source_runs": plan.history_source_runs,
                    "duration_ms": plan.duration_ms,
                },
            )
            for i in range(self.cfg.lane_count):
                await self.emit(
                    "worker_spawned",
                    {
                        "worker_id": f"exec-{i + 1:02d}",
                        "lane_index": i,
                        "model": self.executor_model,
                        "effort": self.cfg.effort,
                    },
                )

            task_queue: asyncio.Queue[str] = asyncio.Queue()
            for tid in plan.queue_order:
                task_queue.put_nowait(tid)

            await self.emit("stage_changed", {"stage": "run", "reason": f"{len(plan.queue_order)} tasks queued"})

            lane_tasks = [
                asyncio.create_task(self._run_lane(i, task_queue, executor))
                for i in range(self.cfg.lane_count)
            ]
            await asyncio.gather(*lane_tasks)

            # Resolve any tasks left unpicked due to cancellation
            if self.cancel_event.is_set():
                terminal_status = "cancelled"
                for tid in self.pack.task_ids:
                    if self.state["tasks"][tid]["status"] in ("queued", "running"):
                        await self._emit_unresolved_checks(tid, None, 1, "cancelled", "run cancelled")
                        await self.emit(
                            "task_finished",
                            {
                                "task_id": tid,
                                "worker_id": None,
                                "status": "cancelled",
                                "passed": sum(
                                    1
                                    for c in self.state["checks"]
                                    if c["task_id"] == tid and c["status"] == "passed"
                                ),
                                "total_checks": 4,
                                "verified": False,
                                "attempts_used": self.state["tasks"][tid]["attempts_used"],
                                "total_cost_usd": self.state["tasks"][tid]["total_cost_usd"],
                                "total_tokens": self.state["tasks"][tid]["total_tokens"],
                                "duration_ms": 0,
                            },
                        )
            else:
                await self._run_review_stage(executor)
                await self.emit("stage_changed", {"stage": "done", "reason": "all stages complete"})

        except Exception as exc:
            terminal_status = "failed"
            self.active_sandboxes.terminate_all()
            clean_msg = sanitize_error_text(f"Unhandled engine error: {type(exc).__name__}: {exc}")
            for tid in self.pack.task_ids:
                await self._emit_unresolved_checks(tid, None, 1, "error", clean_msg[:500])
            await self.emit("run_error", {"message": clean_msg[:400], "fatal": True})
        finally:
            self.active_sandboxes.terminate_all()
            executor.shutdown(wait=False)
            if self._owns_llm_client:
                await self.llm_client.aclose()

        # Finalize run_completed with exact prefix SHA-256
        wall_ms = max(1, self.recorder.current_elapsed_ms())
        sum_task_ms = sum(int(t["duration_ms"] or 0) for t in self.state["tasks"].values())
        speedup = r8(sum_task_ms / wall_ms) if wall_ms > 0 else 0.0
        checks_passed = sum(1 for c in self.state["checks"] if c["status"] == "passed")
        tasks_verified = sum(1 for t in self.state["tasks"].values() if t["verified"])
        first_pass = sum(
            1 for t in self.state["tasks"].values() if t["verified"] and t["attempts_used"] == 1
        )
        retries_used = sum(max(0, int(t["attempts_used"]) - 1) for t in self.state["tasks"].values())
        retry_success = sum(
            1 for t in self.state["tasks"].values() if t["verified"] and t["attempts_used"] > 1
        )

        prefix_sha = compute_prefix_sha256(self.run_dir)
        totals = {
            "status": terminal_status,
            "wall_time_ms": wall_ms,
            "sum_task_durations_ms": sum_task_ms,
            "speedup_vs_sum": speedup,
            "checks_passed": checks_passed,
            "tasks_verified": tasks_verified,
            "task_count": len(self.pack.task_ids),
            "first_pass_tasks": first_pass,
            "retries_used": retries_used,
            "retry_success_tasks": retry_success,
            "cost_usd": r8(self._cost_usd_total),
            "tokens": dict(self._tokens_total),
            "llm_calls": self._llm_calls_count,
            "events_sha256": prefix_sha,
        }
        await self.emit("run_completed", totals)
        self.recorder.close()

        self._manifest["status"] = terminal_status
        self._manifest["ended_at"] = utc_now_iso_ms()
        self._manifest["wall_time_ms"] = wall_ms
        self._manifest["totals"] = totals
        self._manifest["stream_metrics"] = aggregate_stream_measurements([
            e["data"] for e in read_events(self.run_dir) if e["type"] == "llm_call_finished" and e["data"].get("purpose") in ("code", "repair")
        ])
        self._manifest["provenance"]["events_sha256_raw_prefix"] = prefix_sha
        write_json_atomic(self.run_dir / "manifest.json", self._manifest)
        write_json_atomic(self.run_dir / "summary.json", self.state)

        return self.state
