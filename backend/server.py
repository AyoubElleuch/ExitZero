"""FastAPI application factory, security middleware, REST API, WS endpoint, and SPA serving."""

from __future__ import annotations

import json
import platform
import re
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.config import Settings, mask_secret, update_env_file
from backend.custom_pack import (
    CUSTOM_PACK_ID,
    delete_custom_task,
    export_custom_pack_bundle,
    get_custom_pack_snapshot,
    import_custom_pack_bundle,
    update_custom_pack_title,
    upsert_custom_task,
    verify_custom_task_code,
)
from backend.engine import RunConfig
from backend.inspectors import (
    build_bench_summary,
    build_overview_inspector,
    build_run_comparison,
    build_task_inspector,
)
from backend.manager import EngineManager
from backend.models_cfg import ConcurrencyCapError, load_models_config
from backend.pack import list_available_packs, load_pack
from backend.native import require_native_runner
from backend.sandbox import SandboxError
from backend.recorder import read_events, write_json_atomic
from backend.state import fold_events
from backend.ws import WsHub, handle_run_ws

RUN_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")


class PromptOptionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec: Literal[True] = True
    sig: bool = True
    trace: bool = True


class UserPreferencesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    favorite_models: Optional[list[str]] = None
    selected_model: Optional[str] = None
    selected_pack: Optional[str] = None
    selected_effort: Optional[Literal["low", "medium", "high", "max"]] = None
    max_output_tokens: Optional[int] = Field(default=None, ge=1024, le=16384)
    prompt_sig: Optional[bool] = None
    prompt_trace: Optional[bool] = None
    low_fx: Optional[bool] = None
    active_theme: Optional[str] = None
    custom_themes: Optional[list[dict[str, Any]]] = None


class SaveReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    markdown: str = Field(max_length=500_000)


class CustomPackMetaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=48)


class CustomTaskUpsertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: Optional[str] = Field(default=None, max_length=64)
    original_task_id: Optional[str] = Field(default=None, max_length=64)
    title: str = Field(min_length=1, max_length=80)
    tag: str = Field(default="", max_length=24)
    difficulty: int = Field(default=2, ge=1, le=3)
    signature: str = Field(min_length=1, max_length=2000)
    prompt: str = Field(min_length=1, max_length=20_000)
    test_code: str = Field(min_length=1, max_length=100_000)
    ref_code: str = Field(default="", max_length=100_000)
    pytest_timeout_s: float = Field(default=15.0, ge=2.0, le=60.0)


class CustomTaskVerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    test_code: str = Field(min_length=1, max_length=100_000)
    ref_code: str = Field(default="", max_length=100_000)
    pytest_timeout_s: float = Field(default=15.0, ge=2.0, le=60.0)


class CustomPackImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bundle: dict[str, Any]
    mode: Literal["merge", "replace"] = "merge"


class ApiKeysUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    openrouter_api_key: Optional[str] = Field(default=None, max_length=512)
    openai_api_key: Optional[str] = Field(default=None, max_length=512)
    openai_base_url: Optional[str] = Field(default=None, max_length=512)
    gemini_api_key: Optional[str] = Field(default=None, max_length=512)
    anthropic_api_key: Optional[str] = Field(default=None, max_length=512)
    infron_api_key: Optional[str] = Field(default=None, max_length=512)
    vercel_api_key: Optional[str] = Field(default=None, max_length=512)
    custom_api_base_url: Optional[str] = Field(default=None, max_length=512)
    custom_api_key: Optional[str] = Field(default=None, max_length=512)
    custom_provider_name: Optional[str] = Field(default=None, max_length=64)
    # Per-provider dollar limits: None=unchanged, 0=unlimited/clear, >0=set limit
    provider_budgets: Optional[dict[str, Optional[float]]] = None
    reset_spend_providers: Optional[list[str]] = None


class StartRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pack_id: str = "core-72"
    model: str
    effort: Literal["low", "medium", "high", "max"] = "low"
    max_output_tokens: int = Field(4096, ge=1024, le=16384)
    budget_usd: float = Field(2.0, gt=0.0, le=25.0)
    concurrency_cap: int = Field(10, ge=1, le=10)
    llm_review: bool = False
    orchestrator_model: Optional[str] = None
    cache_ttl: Literal["5m", "1h"] = "5m"
    prompt_options: PromptOptionsIn = Field(default_factory=PromptOptionsIn)
    baseline_run_id: Optional[str] = None


def _allowed_origins(settings: Settings) -> set[str]:
    origins = {
        f"http://localhost:{settings.port}",
        f"http://127.0.0.1:{settings.port}",
    }
    if settings.env == "development":
        origins.add("http://localhost:5173")
        origins.add("http://127.0.0.1:5173")
    return origins


def _validate_run_dir(runs_dir: Path, run_id: str) -> Path:
    if not RUN_ID_RE.match(run_id):
        raise HTTPException(status_code=400, detail="invalid_run_id")
    candidate = (runs_dir / run_id).resolve()
    root = runs_dir.resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid_run_path")
    if not candidate.exists() or not candidate.is_dir():
        raise HTTPException(status_code=404, detail="run_not_found")
    return candidate


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    cfg_settings = settings or Settings()
    registry = load_models_config(cfg_settings)
    hub = WsHub()
    manager = EngineManager(cfg_settings, registry=registry, on_event=hub.publish)
    allowed_origins = _allowed_origins(cfg_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Best-effort live pricing refresh on startup (<=5s, falls back cleanly)
        try:
            await registry.refresh_live_pricing(timeout_s=5.0)
        except Exception:
            pass
        yield
        await manager.shutdown()

    app = FastAPI(title="ExitZero", version="0.5.0", lifespan=lifespan)
    app.state.settings = cfg_settings
    app.state.registry = registry
    app.state.hub = hub
    app.state.manager = manager

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1", "testserver"],
    )

    @app.middleware("http")
    async def security_and_headers_middleware(request: Request, call_next):
        if request.method in ("POST", "DELETE"):
            origin = request.headers.get("origin")
            if origin is not None and origin not in allowed_origins:
                return JSONResponse({"detail": "origin_not_allowed"}, status_code=403)
        if request.method == "POST":
            ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                return JSONResponse({"detail": "content_type_must_be_json"}, status_code=415)

        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self' ws://localhost:* ws://127.0.0.1:*; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; object-src 'none'",
        )
        return response

    @app.get("/api/health")
    async def api_health() -> dict[str, Any]:
        return {
            "ok": True,
            "app": "exitzero",
            "version": "0.5.0",
            "python_version": platform.python_version(),
            "platform": sys.platform,
            "active_run_id": manager.active_run_id,
            "env": cfg_settings.env,
        }

    @app.get("/api/config")
    async def api_config() -> dict[str, Any]:
        packs = list_available_packs(tasks_dir=cfg_settings.tasks_dir)
        import asyncio
        availability = {}
        for language in sorted({task.language for pack in packs for task in pack.tasks.values()} - {"python"}):
            try:
                await asyncio.to_thread(require_native_runner, language)
                availability[language] = None
            except SandboxError as exc:
                availability[language] = str(exc)
        models_out: dict[str, Any] = {}
        pricing_source = "fallback_snapshot"
        for mid in registry.model_ids:
            prof = registry.resolve_profile(mid)
            pr = registry.get_pricing(mid)
            if pr.get("source") == "openrouter_live":
                pricing_source = "openrouter_live"
            key_ok = bool(cfg_settings.api_key_for_env(prof.api_key_env))
            models_out[mid] = {
                "label": prof.label,
                "short_label": prof.short_label,
                "provider": prof.provider,
                "context_length": prof.context_length,
                "allowed_efforts": list(prof.allowed_efforts),
                "key_configured": key_ok,
                "pricing": pr,
            }
        if cfg_settings.custom_only:
            for item in registry.list_catalog_models():
                models_out[item["id"]].update({"context_length": item["context_length"], "allowed_efforts": item["efforts"],
                                               "availability": item["availability"], "configured_runtime_effort": item["configured_runtime_effort"],
                                               "key_configured": item["availability"] == "available"})
        default_exec = cfg_settings.executor_model or registry.default_executor_model
        default_orch = cfg_settings.orchestrator_model or registry.default_orchestrator_model
        if cfg_settings.custom_only:
            if not registry.has_model(default_exec):
                default_exec = registry.default_executor_model
            if not registry.has_model(default_orch):
                default_orch = registry.default_orchestrator_model
        return {
            "custom_only": cfg_settings.custom_only,
            "default_executor_model": default_exec,
            "default_orchestrator_model": default_orch,
            "providers": registry.configured_providers(),
            "models": models_out,
            "pricing_source": pricing_source,
            "pricing_fetched_at": registry._fallback_raw.get("fetched_at"),
            "packs": [
                {
                    "pack_id": pack.pack_id,
                    "version": pack.version,
                    "title": pack.title,
                    "pack_hash": pack.pack_hash,
                    "task_count": len(pack.task_ids),
                    "check_count": pack.check_count,
                    "languages": sorted({t.language for t in pack.tasks.values()}),
                    "runner_available": all(availability.get(t.language) is None for t in pack.tasks.values()),
                    "runner_unavailable_reason": next((availability[t.language] for t in pack.tasks.values() if availability.get(t.language)), None),
                    "tasks": [
                        {
                            "task_id": tid,
                            "title": pack.tasks[tid].title,
                            "tag": pack.tasks[tid].tag,
                            "difficulty": pack.tasks[tid].difficulty,
                            "test_names": list(pack.tasks[tid].test_names),
                            "language": pack.tasks[tid].language,
                        }
                        for tid in pack.task_ids
                    ],
                }
                for pack in packs
            ],
            "defaults": {
                "effort": "low",
                "max_output_tokens": 4096,
                "budget_usd": cfg_settings.run_budget_usd,
                "concurrency_cap": registry.default_concurrency_cap,
                "lane_count": 10,
            },
        }

    @app.get("/api/models/catalog")
    async def api_models_catalog(refresh: bool = False) -> dict[str, Any]:
        if refresh or cfg_settings.custom_only or (not registry._all_openrouter and not registry._direct_catalog):
            try:
                await registry.refresh_live_pricing(timeout_s=8.0)
            except Exception:
                pass
        return {
            "count": len(registry.list_catalog_models()),
            "providers": registry.configured_providers(),
            "models": registry.list_catalog_models(),
        }

    @app.get("/api/providers/status")
    async def api_providers_status() -> dict[str, Any]:
        return await manager.get_providers_status(force=False)

    @app.post("/api/providers/check")
    async def api_providers_check(body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="body_must_be_object")
        return await manager.get_providers_status(force=True)

    @app.get("/api/runs")
    async def api_list_runs(limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
        return {"runs": manager.list_runs(limit=limit)}

    @app.post("/api/runs", status_code=202)
    async def api_start_run(req: StartRunRequest) -> dict[str, Any]:
        try:
            registry.validate_concurrency_cap(req.concurrency_cap)
        except ConcurrencyCapError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            loaded_pack = load_pack(req.pack_id, tasks_dir=cfg_settings.tasks_dir)
        except FileNotFoundError:
            raise HTTPException(status_code=422, detail=f"Unknown pack_id: {req.pack_id}")
        if len(loaded_pack.task_ids) == 0:
            raise HTTPException(
                status_code=422,
                detail="This pack has no tests yet. Add at least one custom test before running.",
            )
        try:
            for language in sorted({task.language for task in loaded_pack.tasks.values()} - {"python"}):
                # The engine repeats this preflight for headless callers (cached on success).
                import asyncio
                await asyncio.to_thread(require_native_runner, language)
        except SandboxError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if cfg_settings.custom_only:
            await registry.refresh_live_pricing(timeout_s=3.0)
        if not registry.has_model(req.model):
            raise HTTPException(status_code=422, detail=f"Model not in allowlist: {req.model}")
        prof = registry.resolve_profile(req.model)
        if prof.allowed_efforts and req.effort not in prof.allowed_efforts and req.effort != "low":
            raise HTTPException(status_code=422, detail=f"Effort {req.effort} not allowed for {req.model}")
        if prof.requires_api_key and not cfg_settings.api_key_for_env(prof.api_key_env):
            raise HTTPException(
                status_code=400,
                detail={"detail": "model_key_missing", "provider": prof.provider},
            )
        if req.orchestrator_model is not None and not registry.has_model(req.orchestrator_model):
            raise HTTPException(status_code=422, detail=f"Unknown orchestrator_model: {req.orchestrator_model}")

        effective_budget = req.budget_usd
        prov_usage = _compute_provider_spend().get(prof.provider)
        if prov_usage and prov_usage.get("limit_usd") is not None and prov_usage["limit_usd"] > 0:
            remaining = round(prov_usage["limit_usd"] - prov_usage["spent_usd"], 6)
            if remaining <= 0.0001:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"{prof.provider.title()} spending limit reached "
                        f"(${prov_usage['spent_usd']:.4f} / ${prov_usage['limit_usd']:.2f}). "
                        f"Raise or reset it in Settings -> API Keys."
                    ),
                )
            effective_budget = min(effective_budget, remaining)

        rcfg = RunConfig(
            pack_id=req.pack_id,
            executor_model=req.model,
            orchestrator_model=req.orchestrator_model,
            lane_count=10,  # Hardcoded 10-lane HUD invariant for HTTP-started runs
            concurrency_cap=req.concurrency_cap,
            effort=req.effort,
            max_output_tokens=req.max_output_tokens,
            budget_usd=effective_budget,
            llm_review=req.llm_review,
            cache_ttl=req.cache_ttl,
            prompt_options=req.prompt_options.model_dump(),
            baseline_run_id=req.baseline_run_id,
        )
        try:
            run_id, _ = await manager.start_run(rcfg)
        except RuntimeError as exc:
            msg = str(exc)
            if msg.startswith("run_already_active:"):
                active = msg.split(":", 1)[1]
                raise HTTPException(
                    status_code=409,
                    detail={"detail": "run_already_active", "active_run_id": active},
                )
            raise HTTPException(status_code=500, detail=msg)
        return {"run_id": run_id, "ws_path": f"/ws/runs/{run_id}"}

    @app.post("/api/runs/{run_id}/cancel")
    async def api_cancel_run(run_id: str, body: dict[str, Any]) -> dict[str, Any]:
        _validate_run_dir(cfg_settings.runs_dir, run_id)
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="body_must_be_object")
        ok = await manager.cancel_run(run_id, wait_s=5.0)
        if not ok:
            raise HTTPException(status_code=409, detail="run_not_active")
        return {"cancelled": True, "run_id": run_id}

    @app.delete("/api/runs/{run_id}")
    async def api_delete_run(run_id: str) -> dict[str, Any]:
        import shutil

        rdir = _validate_run_dir(cfg_settings.runs_dir, run_id)
        if manager.active_run_id == run_id:
            raise HTTPException(status_code=409, detail="cannot_delete_active_run")
        shutil.rmtree(rdir)
        return {"deleted": True, "run_id": run_id}

    @app.get("/api/runs/compare")
    async def api_compare_runs(
        run_a: str = Query(...),
        run_b: str = Query(...),
    ) -> dict[str, Any]:
        dir_a = _validate_run_dir(cfg_settings.runs_dir, run_a)
        dir_b = _validate_run_dir(cfg_settings.runs_dir, run_b)
        result = build_run_comparison(dir_a, dir_b, tasks_dir=cfg_settings.tasks_dir)
        if not result.get("same_pack"):
            raise HTTPException(
                status_code=422,
                detail="Cannot compare runs from different benchmark packs.",
            )
        return result

    @app.get("/api/runs/{run_id}")
    async def api_get_run(run_id: str) -> dict[str, Any]:
        rdir = _validate_run_dir(cfg_settings.runs_dir, run_id)
        mpath = rdir / "manifest.json"
        manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}
        events = read_events(rdir)
        summary = fold_events(events) if events else {}
        return {"manifest": manifest, "summary": summary}

    @app.get("/api/runs/{run_id}/events")
    async def api_get_events(run_id: str, after_seq: int = Query(0, ge=0)) -> dict[str, Any]:
        rdir = _validate_run_dir(cfg_settings.runs_dir, run_id)
        events = read_events(rdir, after_seq=after_seq)
        last_seq = events[-1]["seq"] if events else after_seq
        mpath = rdir / "manifest.json"
        status = "running"
        if mpath.exists():
            status = str(json.loads(mpath.read_text(encoding="utf-8")).get("status") or "running")
        terminal = status in ("completed", "cancelled", "failed") or any(
            e.get("type") == "run_completed" for e in events
        )
        return {"run_id": run_id, "events": events, "last_seq": last_seq, "terminal": terminal}

    @app.get("/api/runs/{run_id}/events.jsonl")
    async def api_download_jsonl(run_id: str) -> PlainTextResponse:
        rdir = _validate_run_dir(cfg_settings.runs_dir, run_id)
        epath = rdir / "events.jsonl"
        if not epath.exists():
            raise HTTPException(status_code=404, detail="events_not_found")
        return PlainTextResponse(
            content=epath.read_text(encoding="utf-8"),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="exitzero-{run_id}.jsonl"'},
        )

    @app.get("/api/runs/{run_id}/inspector/overview")
    async def api_inspector_overview(run_id: str) -> dict[str, Any]:
        rdir = _validate_run_dir(cfg_settings.runs_dir, run_id)
        return build_overview_inspector(rdir)

    @app.get("/api/runs/{run_id}/inspector/tasks/{task_id}")
    async def api_inspector_task(run_id: str, task_id: str) -> dict[str, Any]:
        rdir = _validate_run_dir(cfg_settings.runs_dir, run_id)
        run_pack_id = "core-72"
        mpath = rdir / "manifest.json"
        if mpath.exists():
            try:
                m = json.loads(mpath.read_text(encoding="utf-8"))
                if isinstance(m, dict) and m.get("pack_id"):
                    run_pack_id = str(m["pack_id"])
            except Exception:
                pass
        pack = load_pack(run_pack_id, tasks_dir=cfg_settings.tasks_dir)
        if task_id not in pack.tasks:
            raise HTTPException(status_code=404, detail="task_not_found")
        return build_task_inspector(rdir, task_id)

    @app.get("/api/bench")
    async def api_bench(pack_id: str = Query("core-72")) -> dict[str, Any]:
        try:
            pack = load_pack(pack_id, tasks_dir=cfg_settings.tasks_dir)
        except FileNotFoundError:
            if pack_id == CUSTOM_PACK_ID:
                return {
                    "pack_id": CUSTOM_PACK_ID,
                    "pack_hash": "",
                    "generated_from": "empty",
                    "models": [],
                }
            raise HTTPException(status_code=422, detail=f"Unknown pack_id: {pack_id}")
        run_dirs = (
            [d for d in cfg_settings.runs_dir.iterdir() if d.is_dir()]
            if cfg_settings.runs_dir.exists()
            else []
        )
        if cfg_settings.custom_only:
            await registry.refresh_live_pricing(timeout_s=3.0)
        return build_bench_summary(run_dirs, pack_id=pack.pack_id, pack_hash=pack.pack_hash,
                                   configured_models=registry.list_catalog_models() if cfg_settings.custom_only else None)

    @app.get("/api/custom-pack")
    async def api_get_custom_pack() -> dict[str, Any]:
        return get_custom_pack_snapshot(tasks_dir=cfg_settings.tasks_dir)

    @app.get("/api/custom-pack/export")
    async def api_export_custom_pack() -> JSONResponse:
        bundle = export_custom_pack_bundle(tasks_dir=cfg_settings.tasks_dir)
        slug = re.sub(r"[^a-z0-9]+", "-", str(bundle.get("title") or "custom").lower()).strip("-") or "custom"
        return JSONResponse(
            content=bundle,
            headers={"Content-Disposition": f'attachment; filename="{slug}.exitzero-pack.json"'},
        )

    @app.post("/api/custom-pack/import")
    async def api_import_custom_pack(req: CustomPackImportIn) -> dict[str, Any]:
        try:
            return import_custom_pack_bundle(
                req.bundle,
                mode=req.mode,
                tasks_dir=cfg_settings.tasks_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.post("/api/custom-pack/meta")
    async def api_update_custom_pack_meta(req: CustomPackMetaIn) -> dict[str, Any]:
        return update_custom_pack_title(req.title, tasks_dir=cfg_settings.tasks_dir)

    @app.post("/api/custom-pack/tasks")
    async def api_upsert_custom_task(req: CustomTaskUpsertIn) -> dict[str, Any]:
        try:
            return upsert_custom_task(
                task_id=req.task_id,
                original_task_id=req.original_task_id,
                title=req.title,
                tag=req.tag,
                difficulty=req.difficulty,
                signature=req.signature,
                prompt=req.prompt,
                test_code=req.test_code,
                ref_code=req.ref_code,
                pytest_timeout_s=req.pytest_timeout_s,
                tasks_dir=cfg_settings.tasks_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.delete("/api/custom-pack/tasks/{task_id}")
    async def api_delete_custom_task(task_id: str) -> dict[str, Any]:
        try:
            return delete_custom_task(task_id, tasks_dir=cfg_settings.tasks_dir)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/custom-pack/verify")
    async def api_verify_custom_task(req: CustomTaskVerifyIn) -> dict[str, Any]:
        import asyncio

        return await asyncio.to_thread(
            verify_custom_task_code,
            test_code=req.test_code,
            ref_code=req.ref_code,
            pytest_timeout_s=req.pytest_timeout_s,
            runs_dir=cfg_settings.runs_dir,
        )

    @app.post("/api/custom-pack/verify-all")
    async def api_verify_all_custom_tasks(body: dict[str, Any]) -> dict[str, Any]:
        import asyncio

        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="body_must_be_object")
        snap = get_custom_pack_snapshot(tasks_dir=cfg_settings.tasks_dir)
        results_out: list[dict[str, Any]] = []
        all_ok = True
        for t in snap["tasks"]:
            res = await asyncio.to_thread(
                verify_custom_task_code,
                test_code=t["test_code"],
                ref_code=t.get("ref_code") or "",
                pytest_timeout_s=float(t.get("pytest_timeout_s") or 15.0),
                runs_dir=cfg_settings.runs_dir,
            )
            if not res["ok"]:
                all_ok = False
            results_out.append({"task_id": t["task_id"], "title": t["title"], **res})
        return {
            "ok": all_ok and len(results_out) > 0,
            "task_count": len(results_out),
            "results": results_out,
        }

    def _prefs_paths() -> tuple[Path, Path, Path]:
        prefs_dir = cfg_settings.data_dir / "preferences"
        prefs_dir.mkdir(parents=True, exist_ok=True)
        return prefs_dir / "favorites.json", prefs_dir / "settings.json", prefs_dir / "custom_themes.json"

    @app.get("/api/user-data/preferences")
    async def api_get_user_prefs() -> dict[str, Any]:
        fav_path, set_path, themes_path = _prefs_paths()
        favorites: list[str] = []
        settings_obj: dict[str, Any] = {}
        custom_themes: list[dict[str, Any]] = []
        if fav_path.exists():
            try:
                raw = json.loads(fav_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("favorite_models"), list):
                    favorites = [str(x) for x in raw["favorite_models"] if isinstance(x, str)]
            except Exception:
                favorites = []
        if set_path.exists():
            try:
                raw = json.loads(set_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    settings_obj = raw
            except Exception:
                settings_obj = {}
        if themes_path.exists():
            try:
                raw = json.loads(themes_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("custom_themes"), list):
                    custom_themes = [t for t in raw["custom_themes"] if isinstance(t, dict)]
            except Exception:
                custom_themes = []
        return {
            "favorite_models": favorites,
            "settings": settings_obj,
            "custom_themes": custom_themes,
            "data_dir": "data/preferences/",
        }

    @app.post("/api/user-data/preferences")
    async def api_save_user_prefs(req: UserPreferencesIn) -> dict[str, Any]:
        fav_path, set_path, themes_path = _prefs_paths()
        if req.favorite_models is not None:
            clean_favs = list(dict.fromkeys(str(x).strip() for x in req.favorite_models if str(x).strip()))
            write_json_atomic(fav_path, {"favorite_models": clean_favs})

        if req.custom_themes is not None:
            clean_themes: list[dict[str, Any]] = []
            for item in req.custom_themes[:32]:
                if not isinstance(item, dict):
                    continue
                tid = str(item.get("id", "")).strip()
                name = str(item.get("name", "")).strip()[:40]
                sw = item.get("swatches")
                if tid and name and isinstance(sw, list) and len(sw) == 4 and all(isinstance(c, str) for c in sw):
                    clean_themes.append({"id": tid, "name": name, "swatches": [c.strip() for c in sw]})
            write_json_atomic(themes_path, {"custom_themes": clean_themes})

        existing_settings: dict[str, Any] = {}
        if set_path.exists():
            try:
                existing_settings = json.loads(set_path.read_text(encoding="utf-8"))
            except Exception:
                existing_settings = {}
        for k in ("selected_model", "selected_pack", "selected_effort", "max_output_tokens", "prompt_sig", "prompt_trace", "low_fx", "active_theme"):
            val = getattr(req, k)
            if val is not None:
                existing_settings[k] = val
        write_json_atomic(set_path, existing_settings)
        return await api_get_user_prefs()

    @app.post("/api/user-data/reset")
    async def api_reset_user_prefs(body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="body_must_be_object")
        fav_path, set_path, _themes_path = _prefs_paths()
        for p in (fav_path, set_path):
            if p.exists():
                p.unlink()
        return {"reset": True, "favorite_models": [], "settings": {}}

    @app.post("/api/user-data/reports")
    async def api_save_report(req: SaveReportIn) -> dict[str, Any]:
        safe_id = re.sub(r"[^A-Za-z0-9._-]", "_", req.run_id)[:64] or "run"
        reports_dir = cfg_settings.data_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        out_path = (reports_dir / f"exitzero-report-{safe_id}.md").resolve()
        out_path.relative_to(reports_dir.resolve())
        out_path.write_text(req.markdown, encoding="utf-8")
        return {"saved": True, "path": f"data/reports/{out_path.name}"}

    _PROVIDER_BUDGET_MAP: dict[str, tuple[str, str]] = {
        "openrouter": ("OPENROUTER_BUDGET_USD", "openrouter_budget_usd"),
        "openai": ("OPENAI_BUDGET_USD", "openai_budget_usd"),
        "google": ("GEMINI_BUDGET_USD", "gemini_budget_usd"),
        "anthropic": ("ANTHROPIC_BUDGET_USD", "anthropic_budget_usd"),
        "infron": ("INFRON_BUDGET_USD", "infron_budget_usd"),
        "vercel": ("VERCEL_BUDGET_USD", "vercel_budget_usd"),
        "custom": ("CUSTOM_BUDGET_USD", "custom_budget_usd"),
    }

    def _spend_meta_path() -> Path:
        prefs_dir = cfg_settings.data_dir / "preferences"
        prefs_dir.mkdir(parents=True, exist_ok=True)
        return prefs_dir / "spend.json"

    def _load_spend_resets() -> dict[str, str]:
        spath = _spend_meta_path()
        if not spath.exists():
            return {}
        try:
            raw = json.loads(spath.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                by_p = raw.get("by_provider")
                if isinstance(by_p, dict):
                    return {str(k): str(v) for k, v in by_p.items() if isinstance(v, str)}
        except Exception:
            pass
        return {}

    def _provider_from_model_id(model_id: str) -> str:
        if model_id.startswith("openai::"):
            return "openai"
        if model_id.startswith("google::"):
            return "google"
        if model_id.startswith("anthropic::"):
            return "anthropic"
        if model_id.startswith("infron::"):
            return "infron"
        if model_id.startswith("vercel::"):
            return "vercel"
        if model_id.startswith("custom::"):
            return "custom"
        return "openrouter"

    def _effective_provider_limit(prov: str) -> Optional[float]:
        _env_name, attr_name = _PROVIDER_BUDGET_MAP[prov]
        explicit = getattr(cfg_settings, attr_name, None)
        if explicit is not None:
            return float(explicit) if explicit > 0 else None
        # Fallback: if the provider is configured and RUN_BUDGET_USD is set in .env, reflect it
        if cfg_settings.is_provider_configured(prov) and cfg_settings.run_budget_usd:
            return float(cfg_settings.run_budget_usd)
        return None

    def _compute_provider_spend() -> dict[str, dict[str, Any]]:
        resets = _load_spend_resets()
        spent_by: dict[str, float] = {p: 0.0 for p in _PROVIDER_BUDGET_MAP}
        runs_by: dict[str, int] = {p: 0 for p in _PROVIDER_BUDGET_MAP}

        if cfg_settings.runs_dir.exists():
            for rdir in cfg_settings.runs_dir.iterdir():
                if not rdir.is_dir():
                    continue
                mpath = rdir / "manifest.json"
                if not mpath.exists():
                    continue
                try:
                    m = json.loads(mpath.read_text(encoding="utf-8"))
                    exec_model = str((m.get("models") or {}).get("executor") or "")
                    prov = _provider_from_model_id(exec_model)
                    started = str(m.get("started_at") or "")
                    reset_at = resets.get(prov)
                    if reset_at and started and started < reset_at:
                        continue
                    cost = float((m.get("totals") or {}).get("cost_usd") or 0.0)
                    if cost > 0:
                        spent_by[prov] += cost
                    runs_by[prov] += 1
                except Exception:
                    continue

        out: dict[str, dict[str, Any]] = {}
        for prov in _PROVIDER_BUDGET_MAP:
            limit = _effective_provider_limit(prov)
            spent = round(spent_by[prov], 6)
            pct = min(100.0, (spent / limit) * 100.0) if (limit and limit > 0) else 0.0
            out[prov] = {
                "spent_usd": spent,
                "limit_usd": limit,
                "remaining_usd": round(max(0.0, limit - spent), 6) if limit is not None else None,
                "percent": round(pct, 2),
                "runs_counted": runs_by[prov],
            }
        return out

    def _api_keys_snapshot() -> dict[str, Any]:
        gem_key = cfg_settings.gemini_api_key or cfg_settings.google_api_key
        vercel_key = cfg_settings.ai_gateway_api_key or cfg_settings.vercel_api_key
        usage_by = _compute_provider_spend()
        return {
            "env_file": ".env",
            "providers": {
                "openrouter": {
                    "configured": bool(cfg_settings.openrouter_api_key),
                    "masked": mask_secret(cfg_settings.openrouter_api_key),
                    "usage": usage_by["openrouter"],
                },
                "openai": {
                    "configured": bool(cfg_settings.openai_api_key),
                    "masked": mask_secret(cfg_settings.openai_api_key),
                    "base_url": cfg_settings.openai_base_url or "https://api.openai.com/v1",
                    "usage": usage_by["openai"],
                },
                "google": {
                    "configured": bool(gem_key),
                    "masked": mask_secret(gem_key),
                    "usage": usage_by["google"],
                },
                "anthropic": {
                    "configured": bool(cfg_settings.anthropic_api_key),
                    "masked": mask_secret(cfg_settings.anthropic_api_key),
                    "usage": usage_by["anthropic"],
                },
                "infron": {
                    "configured": bool(cfg_settings.infron_api_key),
                    "masked": mask_secret(cfg_settings.infron_api_key),
                    "usage": usage_by["infron"],
                },
                "vercel": {
                    "configured": bool(vercel_key),
                    "masked": mask_secret(vercel_key),
                    "usage": usage_by["vercel"],
                },
                "custom": {
                    "configured": bool(cfg_settings.custom_api_base_url),
                    "base_url": cfg_settings.custom_api_base_url or "",
                    "provider_name": cfg_settings.custom_provider_name or "Private",
                    "has_key": bool(cfg_settings.custom_api_key),
                    "masked": mask_secret(cfg_settings.custom_api_key),
                    "usage": usage_by["custom"],
                },
            },
        }

    @app.get("/api/user-data/api-keys")
    async def api_get_api_keys() -> dict[str, Any]:
        snapshot = _api_keys_snapshot()
        if cfg_settings.custom_only:
            snapshot["providers"] = {"custom": snapshot["providers"]["custom"]}
        return snapshot

    @app.post("/api/user-data/api-keys")
    async def api_save_api_keys(req: ApiKeysUpdateIn) -> dict[str, Any]:
        if cfg_settings.custom_only:
            raise HTTPException(status_code=403, detail="Custom-only runtime provider settings are configured by the operator")
        import os
        from backend.recorder import utc_now_iso_ms

        env_updates: dict[str, Optional[str]] = {}

        def _apply_secret(field_val: Optional[str], env_name: str, attr_name: str) -> None:
            if field_val is None:
                return
            cleaned = field_val.strip()
            env_updates[env_name] = cleaned if cleaned else None
            setattr(cfg_settings, attr_name, cleaned or None)
            if cleaned:
                os.environ[env_name] = cleaned
            else:
                os.environ.pop(env_name, None)

        _apply_secret(req.infron_api_key, "INFRON_API_KEY", "infron_api_key")
        _apply_secret(req.openrouter_api_key, "OPENROUTER_API_KEY", "openrouter_api_key")
        _apply_secret(req.openai_api_key, "OPENAI_API_KEY", "openai_api_key")
        if req.gemini_api_key is not None:
            _apply_secret(req.gemini_api_key, "GEMINI_API_KEY", "gemini_api_key")
            if req.gemini_api_key.strip() == "":
                env_updates["GOOGLE_API_KEY"] = None
                cfg_settings.google_api_key = None
                os.environ.pop("GOOGLE_API_KEY", None)
        _apply_secret(req.anthropic_api_key, "ANTHROPIC_API_KEY", "anthropic_api_key")
        if req.vercel_api_key is not None:
            _apply_secret(req.vercel_api_key, "AI_GATEWAY_API_KEY", "ai_gateway_api_key")
            if req.vercel_api_key.strip() == "":
                env_updates["VERCEL_API_KEY"] = None
                cfg_settings.vercel_api_key = None
                os.environ.pop("VERCEL_API_KEY", None)
        _apply_secret(req.custom_api_key, "CUSTOM_API_KEY", "custom_api_key")

        if req.openai_base_url is not None:
            cleaned = req.openai_base_url.strip()
            effective = cleaned or "https://api.openai.com/v1"
            env_updates["OPENAI_BASE_URL"] = cleaned if cleaned and cleaned != "https://api.openai.com/v1" else None
            cfg_settings.openai_base_url = effective
            if env_updates["OPENAI_BASE_URL"]:
                os.environ["OPENAI_BASE_URL"] = effective
            else:
                os.environ.pop("OPENAI_BASE_URL", None)

        if req.custom_api_base_url is not None:
            cleaned = req.custom_api_base_url.strip()
            env_updates["CUSTOM_API_BASE_URL"] = cleaned or None
            cfg_settings.custom_api_base_url = cleaned or None
            if cleaned:
                os.environ["CUSTOM_API_BASE_URL"] = cleaned
            else:
                os.environ.pop("CUSTOM_API_BASE_URL", None)

        if req.custom_provider_name is not None:
            cleaned = req.custom_provider_name.strip() or "Private"
            env_updates["CUSTOM_PROVIDER_NAME"] = cleaned if cleaned != "Private" else None
            cfg_settings.custom_provider_name = cleaned
            if env_updates["CUSTOM_PROVIDER_NAME"]:
                os.environ["CUSTOM_PROVIDER_NAME"] = cleaned
            else:
                os.environ.pop("CUSTOM_PROVIDER_NAME", None)

        if req.provider_budgets:
            for prov, val in req.provider_budgets.items():
                if prov not in _PROVIDER_BUDGET_MAP:
                    continue
                env_name, attr_name = _PROVIDER_BUDGET_MAP[prov]
                if val is None or val <= 0:
                    # 0 means explicitly unlimited (store 0 so RUN_BUDGET_USD fallback doesn't override)
                    env_updates[env_name] = "0"
                    setattr(cfg_settings, attr_name, 0.0)
                    os.environ[env_name] = "0"
                else:
                    val_str = f"{float(val):.2f}"
                    env_updates[env_name] = val_str
                    setattr(cfg_settings, attr_name, float(val_str))
                    os.environ[env_name] = val_str

        if req.reset_spend_providers:
            resets = _load_spend_resets()
            now_iso = utc_now_iso_ms()
            for prov in req.reset_spend_providers:
                if prov in _PROVIDER_BUDGET_MAP:
                    resets[prov] = now_iso
            write_json_atomic(_spend_meta_path(), {"by_provider": resets})

        if env_updates:
            update_env_file(cfg_settings.project_root / ".env", env_updates)

        # Invalidate cached provider status and re-discover models for all newly configured providers
        manager._status_cache = None
        manager._last_manual_check_at = 0.0
        try:
            await registry.refresh_live_pricing(timeout_s=8.0)
        except Exception:
            pass

        snap = _api_keys_snapshot()
        return {
            "saved": True,
            **snap,
            "configured_providers": registry.configured_providers(),
            "catalog_count": len(registry.list_catalog_models()),
        }

    @app.websocket("/ws/runs/{run_id}")
    async def ws_run_stream(websocket: WebSocket, run_id: str, after_seq: int = 0) -> None:
        origin = websocket.headers.get("origin")
        if origin is not None and origin not in allowed_origins:
            await websocket.close(code=4403, reason="origin not allowed")
            return
        if not RUN_ID_RE.match(run_id):
            await websocket.close(code=4400, reason="invalid run_id")
            return
        rdir = (cfg_settings.runs_dir / run_id).resolve()
        try:
            rdir.relative_to(cfg_settings.runs_dir.resolve())
        except ValueError:
            await websocket.close(code=4400, reason="invalid path")
            return
        await handle_run_ws(websocket, hub, run_id, rdir, after_seq=max(0, after_seq))

    # Static SPA mount for built frontend/dist (single-port production mode)
    dist_dir = cfg_settings.frontend_dir / "dist"

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="not_found")
        if not dist_dir.exists():
            return JSONResponse(
                {"ok": True, "message": "Frontend not built yet. Run npm --prefix frontend run build."},
                status_code=200,
            )
        target = (dist_dir / full_path).resolve() if full_path else (dist_dir / "index.html").resolve()
        try:
            target.relative_to(dist_dir.resolve())
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid_path")
        if target.is_file():
            return FileResponse(target)
        index_html = dist_dir / "index.html"
        if index_html.exists():
            return FileResponse(index_html)
        raise HTTPException(status_code=404, detail="frontend_index_missing")

    return app


app = create_app()
