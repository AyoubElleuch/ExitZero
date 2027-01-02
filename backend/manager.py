"""EngineManager: active run singleton, provider/runtime probes, and graceful shutdown."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

import httpx

from backend.config import Settings
from backend.engine import RunConfig, RunEngine
from backend.models_cfg import ModelRegistry, load_models_config
from backend.recorder import utc_now_iso_ms


class EngineManager:
    """Owns the active RunEngine singleton and runtime surface health probes."""

    def __init__(
        self,
        settings: Settings,
        registry: Optional[ModelRegistry] = None,
        on_event: Optional[Callable[[str, dict[str, Any]], None]] = None,
    ) -> None:
        self.settings = settings
        self.registry = registry or load_models_config(settings)
        self._on_event = on_event
        self._lock = asyncio.Lock()
        self._active_engine: Optional[RunEngine] = None
        self._active_task: Optional[asyncio.Task[dict[str, Any]]] = None

        self._status_cache: Optional[dict[str, Any]] = None
        self._status_cached_at: float = 0.0
        self._last_manual_check_at: float = 0.0

    @property
    def active_run_id(self) -> Optional[str]:
        if self._active_engine is not None and self._active_task is not None and not self._active_task.done():
            return self._active_engine.run_id
        return None

    async def start_run(self, cfg: RunConfig) -> tuple[str, RunEngine]:
        """Atomically check-and-start a single active run (raises RuntimeError if busy)."""
        async with self._lock:
            if self._active_task is not None and not self._active_task.done():
                raise RuntimeError(f"run_already_active:{self._active_engine.run_id if self._active_engine else ''}")

            def _event_cb(ev: dict[str, Any]) -> None:
                if self._on_event is not None:
                    self._on_event(ev["run_id"], ev)

            engine = RunEngine(
                self.settings,
                cfg,
                registry=self.registry,
                runs_dir=self.settings.runs_dir,
                on_event=_event_cb,
            )
            self._active_engine = engine
            self._active_task = asyncio.create_task(engine.run())
            return engine.run_id, engine

    async def cancel_run(self, run_id: str, wait_s: float = 5.0) -> bool:
        """Cancel the active run if it matches run_id and wait briefly for terminal state."""
        async with self._lock:
            engine = self._active_engine
            task = self._active_task
        if engine is None or engine.run_id != run_id or task is None or task.done():
            return False
        engine.request_cancel()
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=wait_s)
        except Exception:
            pass
        return True

    async def shutdown(self) -> None:
        """Cancel any active run and terminate active sandboxes on server exit."""
        async with self._lock:
            engine = self._active_engine
            task = self._active_task
        if engine is not None and task is not None and not task.done():
            engine.request_cancel()
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=4.0)
            except Exception:
                task.cancel()

    async def get_providers_status(self, *, force: bool = False) -> dict[str, Any]:
        """Probe OpenRouter, pytest runner, sandbox isolation, and WS hub status."""
        now = time.monotonic()
        if not force and self._status_cache is not None and (now - self._status_cached_at) < 30.0:
            return self._status_cache
        if force and self._status_cache is not None and (now - self._last_manual_check_at) < 5.0:
            return self._status_cache
        if force:
            self._last_manual_check_at = now

        surfaces: list[dict[str, Any]] = []

        # 1. Configured LLM provider probes (OpenRouter, OpenAI, Google, Anthropic, Custom)
        any_configured = False
        probe_specs: list[tuple[str, str, str, dict[str, str], bool]] = []
        if self.settings.is_provider_configured("openrouter"):
            any_configured = True
            or_base = (self.registry.providers.get("openrouter") or {}).get("base_url", "https://openrouter.ai/api/v1")
            probe_specs.append(("openrouter", "openrouter", f"{or_base.rstrip('/')}/models", {}, True))
        if self.settings.is_provider_configured("openai"):
            any_configured = True
            key = self.settings.api_key_for_env("OPENAI_API_KEY") or ""
            probe_specs.append(("openai", "openai", f"{self.settings.openai_base_url.rstrip('/')}/models", {"Authorization": f"Bearer {key}"}, True))
        if self.settings.is_provider_configured("google"):
            any_configured = True
            key = self.settings.api_key_for_env("GEMINI_API_KEY") or ""
            probe_specs.append(("google", "google gemini", "https://generativelanguage.googleapis.com/v1beta/openai/models", {"Authorization": f"Bearer {key}"}, True))
        if self.settings.is_provider_configured("anthropic"):
            any_configured = True
            key = self.settings.api_key_for_env("ANTHROPIC_API_KEY") or ""
            probe_specs.append(("anthropic", "anthropic", "https://api.anthropic.com/v1/models", {"x-api-key": key, "anthropic-version": "2023-06-01"}, True))
        if self.settings.is_provider_configured("infron"):
            base = self.registry.providers["infron"]["base_url"]
            probe_specs.append(("infron", "infron catalog", f"{base}/models", {}, True))
        if self.settings.is_provider_configured("vercel"):
            any_configured = True
            key = self.settings.api_key_for_env("AI_GATEWAY_API_KEY") or ""
            probe_specs.append(("vercel", "vercel", "https://ai-gateway.vercel.sh/v1/models", {"Authorization": f"Bearer {key}"}, True))
        if self.settings.is_provider_configured("custom") and self.settings.custom_api_base_url:
            any_configured = True
            key = self.settings.api_key_for_env("CUSTOM_API_KEY")
            hdrs = {"Authorization": f"Bearer {key}"} if key else {}
            pname = (self.settings.custom_provider_name or "private").lower()
            probe_specs.append(("custom", pname, f"{self.settings.custom_api_base_url.rstrip('/')}/models", hdrs, True))

        if not any_configured:
            surfaces.append(
                {
                    "id": "providers",
                    "label": "llm provider",
                    "status": "no_key",
                    "detail": "No API key configured in .env",
                    "latency_ms": None,
                }
            )
        else:
            for pid, plabel, purl, phdrs, _ in probe_specs:
                t0 = time.perf_counter()
                try:
                    async with httpx.AsyncClient(timeout=6.0) as client:
                        resp = await client.get(purl, headers=phdrs)
                    ms = int((time.perf_counter() - t0) * 1000)
                    if resp.status_code == 200:
                        surfaces.append(
                            {
                                "id": pid,
                                "label": plabel,
                                "status": "ok",
                                "detail": f"API reachable ({ms}ms)",
                                "latency_ms": ms,
                            }
                        )
                    else:
                        surfaces.append(
                            {
                                "id": pid,
                                "label": plabel,
                                "status": "degraded",
                                "detail": f"HTTP {resp.status_code}",
                                "latency_ms": ms,
                            }
                        )
                except Exception as exc:
                    surfaces.append(
                        {
                            "id": pid,
                            "label": plabel,
                            "status": "unavailable",
                            "detail": str(exc)[:100],
                            "latency_ms": None,
                        }
                    )

        # 2. Local pytest runner check
        t0 = time.perf_counter()
        try:
            proc = await asyncio.to_thread(
                subprocess.run,
                [sys.executable, "-m", "pytest", "--version"],
                capture_output=True,
                text=True,
                timeout=6.0,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            ver = (proc.stdout or proc.stderr or "").strip().splitlines()[0][:80]
            surfaces.append(
                {
                    "id": "pytest_runner",
                    "label": "pytest runner",
                    "status": "ok" if proc.returncode == 0 else "unavailable",
                    "detail": ver or f"exit {proc.returncode}",
                    "latency_ms": ms,
                }
            )
        except Exception as exc:
            surfaces.append(
                {
                    "id": "pytest_runner",
                    "label": "pytest runner",
                    "status": "unavailable",
                    "detail": str(exc)[:100],
                    "latency_ms": None,
                }
            )

        # 3. Process sandbox isolation check (Windows Job Objects or POSIX process groups)
        if sys.platform == "win32":
            try:
                import win32job  # noqa: F401

                surfaces.append(
                    {
                        "id": "job_objects",
                        "label": "job objects",
                        "status": "ok",
                        "detail": "Win32 Job Objects active (512MB cap)",
                        "latency_ms": 0,
                    }
                )
            except Exception:
                surfaces.append(
                    {
                        "id": "job_objects",
                        "label": "job objects",
                        "status": "unavailable",
                        "detail": "pywin32 win32job missing",
                        "latency_ms": 0,
                    }
                )
        else:
            surfaces.append(
                {
                    "id": "job_objects",
                    "label": "process sandbox",
                    "status": "ok",
                    "detail": f"POSIX process-group kill ({sys.platform})",
                    "latency_ms": 0,
                }
            )

        # 4. Local WS stream surface
        surfaces.append(
            {
                "id": "ws_stream",
                "label": "ws stream",
                "status": "ok",
                "detail": f"127.0.0.1:{self.settings.port}",
                "latency_ms": 0,
            }
        )

        result = {"checked_at": utc_now_iso_ms(), "surfaces": surfaces}
        self._status_cache = result
        self._status_cached_at = now
        return result

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        """List local runs from runs/*/manifest.json sorted newest-first."""
        runs_dir = self.settings.runs_dir
        if not runs_dir.exists():
            return []
        active_id = self.active_run_id
        items: list[dict[str, Any]] = []
        for rdir in sorted(runs_dir.iterdir(), reverse=True):
            if not rdir.is_dir():
                continue
            mpath = rdir / "manifest.json"
            if not mpath.exists():
                continue
            try:
                m = json.loads(mpath.read_text(encoding="utf-8"))
            except Exception:
                continue
            cfg = m.get("config") or {}
            tot = m.get("totals") or {}
            run_id = str(m.get("run_id") or rdir.name)
            items.append(
                {
                    "run_id": run_id,
                    "status": str(m.get("status") or "running"),
                    "pack_id": str(m.get("pack_id") or "core-72"),
                    "pack_hash": str(m.get("pack_hash") or ""),
                    "executor_model": str((m.get("models") or {}).get("executor") or ""),
                    "effort": str(cfg.get("effort") or "low"),
                    "max_output_tokens": int(cfg.get("max_output_tokens") or 4096),
                    "started_at": m.get("started_at"),
                    "ended_at": m.get("ended_at"),
                    "wall_time_ms": m.get("wall_time_ms"),
                    "checks_passed": int(tot.get("checks_passed") or 0),
                    "check_count": int(tot.get("task_count") or 18) * 4,
                    "tasks_verified": int(tot.get("tasks_verified") or 0),
                    "task_count": int(tot.get("task_count") or 18),
                    "cost_usd": float(tot.get("cost_usd") or 0.0),
                    "retries_used": int(tot.get("retries_used") or 0),
                    "retry_success_tasks": int(tot.get("retry_success_tasks") or 0),
                    "lane_count": int(cfg.get("lane_count") or 10),
                    "is_active": run_id == active_id,
                }
            )
            if len(items) >= limit:
                break
        items.sort(key=lambda x: x.get("started_at") or "", reverse=True)
        return items
