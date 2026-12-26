"""Atomic scrubbed static-replay exporter for frontend/public/replays/."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
from pathlib import Path
from typing import Any, Optional

from backend.config import PROJECT_ROOT, Settings
from backend.inspectors import (
    build_bench_summary,
    build_overview_inspector,
    build_task_inspector,
    truncate_head_tail,
)
from backend.models_cfg import load_models_config
from backend.pack import load_pack
from backend.recorder import compute_prefix_sha256, read_events, utc_now_iso_ms, write_json_atomic
from backend.scrub import ScrubContext, audit_bundle, build_scrub_context, scrub_value

EXPORTER_VERSION = "1.0.0"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_BUNDLE_BYTES = 4 * 1024 * 1024


def _truncate_task_inspector(ti: dict[str, Any]) -> dict[str, Any]:
    for att in ti.get("attempts") or []:
        if isinstance(att.get("prompt"), str):
            att["prompt"] = truncate_head_tail(att["prompt"], head=10_000, tail=14_000)
        if isinstance(att.get("pytest_output"), str):
            att["pytest_output"] = truncate_head_tail(att["pytest_output"], head=6_000, tail=18_000)
    rev = ti.get("review")
    if isinstance(rev, dict) and isinstance(rev.get("output"), str):
        rev["output"] = truncate_head_tail(rev["output"], head=6_000, tail=18_000)
    return ti


def _rebuild_catalog_files(
    replays_dir: Path,
    ctx: ScrubContext,
    settings: Settings,
    featured_slug_override: Optional[str] = None,
) -> None:
    """Rebuild index.json, bench.json, and site-config.json from all valid bundles in replays_dir."""
    entries: list[dict[str, Any]] = []
    bundle_dirs: list[Path] = []
    merged_models: dict[str, dict[str, Any]] = {}
    registry = load_models_config(settings)
    pack = load_pack("core-72", tasks_dir=settings.tasks_dir)

    for child in sorted(replays_dir.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        mpath = child / "manifest.json"
        opath = child / "overview.json"
        if not mpath.exists() or not opath.exists():
            continue
        m = json.loads(mpath.read_text(encoding="utf-8"))
        ov = json.loads(opath.read_text(encoding="utf-8"))
        tot = m.get("totals") or {}
        cfg = m.get("config") or {}
        prov = m.get("provenance") or {}
        slug = child.name
        is_featured = slug == featured_slug_override or bool(m.get("featured", False))
        entries.append(
            {
                "slug": slug,
                "run_id": m.get("run_id") or slug,
                "label": m.get("title") or f"{slug} ({tot.get('checks_passed', 0)}/72)",
                "title": m.get("title") or slug,
                "featured": is_featured,
                "started_at": m.get("started_at"),
                "ended_at": m.get("ended_at"),
                "recorded_at": m.get("started_at"),
                "pack_id": m.get("pack_id", "core-72"),
                "pack_hash": m.get("pack_hash", ""),
                "executor_model": (m.get("models") or {}).get("executor", ""),
                "effort": cfg.get("effort", "low"),
                "max_output_tokens": int(cfg.get("max_output_tokens") or 4096),
                "status": m.get("status", "completed"),
                "wall_time_ms": m.get("wall_time_ms"),
                "sum_task_durations_ms": tot.get("sum_task_durations_ms", 0),
                "checks_passed": int(tot.get("checks_passed") or 0),
                "check_count": int(tot.get("task_count") or 18) * 4,
                "tasks_verified": int(tot.get("tasks_verified") or 0),
                "task_count": int(tot.get("task_count") or 18),
                "retries_used": int(tot.get("retries_used") or 0),
                "retry_success_tasks": int(tot.get("retry_success_tasks") or 0),
                "first_pass_tasks": int(tot.get("first_pass_tasks") or 0),
                "cost_usd": float(tot.get("cost_usd") or 0.0),
                "tokens_total": int((tot.get("tokens") or {}).get("total") or 0),
                "llm_calls": int(tot.get("llm_calls") or 0),
                "lane_count": int(cfg.get("lane_count") or 10),
                "is_active": False,
                "event_count": int((ov.get("provenance") or {}).get("event_count") or 0),
                "exported_events_sha256": prov.get("exported_events_sha256"),
            }
        )
        bundle_dirs.append(child)

        # Merge pricing snapshots for site-config.json
        for mid, pinfo in (m.get("pricing_snapshot") or {}).items():
            prof_label = registry.resolve_profile(mid).label if registry.has_model(mid) else mid
            prof_short = registry.resolve_profile(mid).short_label if registry.has_model(mid) else mid.split("/")[-1][:16]
            merged_models[mid] = {
                "label": prof_label,
                "short_label": prof_short,
                "provider": "openrouter",
                "context_length": int(pinfo.get("context_length") or 1048576),
                "allowed_efforts": ["low", "high", "max"],
                "key_configured": False,
                "pricing": pinfo,
            }

    entries.sort(key=lambda e: (not e["featured"], e.get("started_at") or ""), reverse=False)
    featured_slug = entries[0]["slug"] if entries else None

    index_obj = {
        "schema_version": 1,
        "featured_slug": featured_slug,
        "python_version": "3.10.11",
        "pack_id": "core-72",
        "replays": entries,
    }
    bench_obj = scrub_value(
        build_bench_summary(bundle_dirs, pack_hash=None, generated_from="exported_public_replays"),
        ctx,
    )
    default_model = entries[0]["executor_model"] if entries else registry.default_executor_model
    site_config_obj = {
        "default_executor_model": default_model,
        "default_orchestrator_model": default_model,
        "models": merged_models,
        "pricing_source": "recorded_snapshot",
        "pricing_fetched_at": utc_now_iso_ms(),
        "packs": [
            {
                "pack_id": pack.pack_id,
                "version": pack.version,
                "title": pack.title,
                "pack_hash": pack.pack_hash,
                "task_count": len(pack.task_ids),
                "check_count": pack.check_count,
                "tasks": [
                    {
                        "task_id": tid,
                        "title": pack.tasks[tid].title,
                        "tag": pack.tasks[tid].tag,
                        "difficulty": pack.tasks[tid].difficulty,
                        "test_names": list(pack.tasks[tid].test_names),
                    }
                    for tid in pack.task_ids
                ],
            }
        ],
        "defaults": {
            "effort": "low",
            "max_output_tokens": 4096,
            "budget_usd": 1.0,
            "concurrency_cap": 10,
            "lane_count": 10,
        },
    }

    write_json_atomic(replays_dir / "index.json", scrub_value(index_obj, ctx))
    write_json_atomic(replays_dir / "bench.json", bench_obj)
    write_json_atomic(replays_dir / "site-config.json", scrub_value(site_config_obj, ctx))
    audit_bundle(replays_dir, ctx)


def export_run(
    run_id: str,
    *,
    slug: str,
    title: Optional[str] = None,
    featured: bool = False,
    runs_dir: Optional[Path] = None,
    replays_dir: Optional[Path] = None,
    settings: Optional[Settings] = None,
) -> dict[str, Any]:
    """Export one raw run into a scrubbed, audited static bundle under frontend/public/replays/<slug>/."""
    if not SLUG_RE.match(slug):
        raise ValueError(f"Invalid slug '{slug}': must match [a-z0-9][a-z0-9-]{{0,63}}")

    cfg = settings or Settings()
    src_root = runs_dir or cfg.runs_dir
    dst_root = (replays_dir or (cfg.frontend_dir / "public" / "replays")).resolve()
    dst_root.mkdir(parents=True, exist_ok=True)

    target_dir = (dst_root / slug).resolve()
    target_dir.relative_to(dst_root)

    run_dir = (src_root / run_id).resolve()
    if not run_dir.exists():
        raise FileNotFoundError(f"Run directory not found: {run_dir}")

    raw_events = read_events(run_dir)
    if not raw_events or raw_events[-1].get("type") != "run_completed":
        raise ValueError(f"Refusing to export non-terminal run '{run_id}'")

    raw_prefix_sha = compute_prefix_sha256(run_dir)
    expected_sha = raw_events[-1]["data"]["events_sha256"]
    if raw_prefix_sha != expected_sha:
        raise ValueError("Raw events.jsonl SHA-256 mismatch — run log may have been modified")

    ctx = build_scrub_context(run_dir=run_dir, settings=cfg)
    pack = load_pack("core-72", tasks_dir=cfg.tasks_dir)

    tmp_dir = dst_root / f".tmp-{slug}-{secrets.token_hex(4)}"
    tmp_dir.mkdir(parents=True, exist_ok=False)
    try:
        # 1. Scrub events first to compute exported_events_sha256
        scrubbed_lines = [
            json.dumps(scrub_value(ev, ctx), ensure_ascii=False, separators=(",", ":"))
            for ev in raw_events
        ]
        events_bytes = ("\n".join(scrubbed_lines) + "\n").encode("utf-8")
        exported_sha = hashlib.sha256(events_bytes).hexdigest()
        (tmp_dir / "events.jsonl").write_bytes(events_bytes)

        # 2. Manifest & overview with provenance
        raw_manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        manifest = scrub_value(raw_manifest, ctx)
        if title:
            manifest["title"] = title
        manifest["featured"] = featured
        manifest["provenance"] = {
            "events_sha256_raw_prefix": raw_prefix_sha,
            "exported_events_sha256": exported_sha,
            "exporter_version": EXPORTER_VERSION,
            "scrubbed_for_public": True,
            "scrub_stats": dict(ctx.stats),
        }
        write_json_atomic(tmp_dir / "manifest.json", manifest)

        overview = scrub_value(build_overview_inspector(run_dir), ctx)
        overview["manifest"] = manifest
        overview["provenance"]["exported_events_sha256"] = exported_sha
        overview["provenance"]["scrubbed_for_public"] = True
        overview["provenance"]["scrub_stats"] = dict(ctx.stats)
        write_json_atomic(tmp_dir / "overview.json", overview)

        # 3. Task inspector JSONs (18 files)
        tasks_out_dir = tmp_dir / "tasks"
        tasks_out_dir.mkdir(parents=True, exist_ok=True)
        for tid in pack.task_ids:
            ti = _truncate_task_inspector(scrub_value(build_task_inspector(run_dir, tid), ctx))
            write_json_atomic(tasks_out_dir / f"{tid}.json", ti)

        # 4. Size cap check + fail-closed scrub audit
        total_bytes = sum(p.stat().st_size for p in tmp_dir.rglob("*") if p.is_file())
        if total_bytes > MAX_BUNDLE_BYTES:
            raise ValueError(f"Exported bundle size {total_bytes} exceeds 4 MiB cap")
        audit_bundle(tmp_dir, ctx)

        # 5. Windows-safe two-step directory swap
        bak_dir: Optional[Path] = None
        if target_dir.exists():
            bak_dir = dst_root / f".bak-{slug}-{secrets.token_hex(3)}"
            shutil.move(str(target_dir), str(bak_dir))
        try:
            shutil.move(str(tmp_dir), str(target_dir))
        except Exception:
            if bak_dir and bak_dir.exists():
                shutil.move(str(bak_dir), str(target_dir))
            raise
        if bak_dir and bak_dir.exists():
            shutil.rmtree(bak_dir, ignore_errors=True)
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    _rebuild_catalog_files(dst_root, ctx, cfg, featured_slug_override=slug if featured else None)
    return {
        "slug": slug,
        "run_id": run_id,
        "total_bytes": total_bytes,
        "exported_events_sha256": exported_sha,
        "scrub_stats": ctx.stats,
    }
