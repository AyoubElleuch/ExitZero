"""Headless CLI for ExitZero (`python -m backend.cli <smoke|verify-pack|run|list>`)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from backend.config import Settings
from backend.engine import RunConfig, RunEngine
from backend.export import export_run
from backend.models_cfg import load_models_config
from backend.recorder import compute_prefix_sha256, read_events
from backend.state import fold_events, format_log_line
from backend.verify_pack import verify_pack

console = Console()


def _cmd_verify_pack(args: argparse.Namespace) -> int:
    ok = verify_pack(args.pack, quiet=False)
    return 0 if ok else 1


def _cmd_list(args: argparse.Namespace) -> int:
    settings = Settings()
    runs_dir = settings.runs_dir
    table = Table(title="ExitZero Recorded Runs")
    table.add_column("Run ID", style="cyan")
    table.add_column("Status")
    table.add_column("Model")
    table.add_column("Checks", justify="right")
    table.add_column("Tasks", justify="right")
    table.add_column("Wall (s)", justify="right")
    table.add_column("Cost ($)", justify="right")

    if runs_dir.exists():
        dirs = sorted(
            [d for d in runs_dir.iterdir() if d.is_dir() and (d / "manifest.json").exists()],
            reverse=True,
        )[: args.limit]
        for d in dirs:
            try:
                m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
                tot = m.get("totals") or {}
                wall_s = f"{(m.get('wall_time_ms') or 0) / 1000:.1f}"
                checks = f"{tot.get('checks_passed', '-')}/{tot.get('task_count', 18) * 4}" if tot else "-"
                tasks = f"{tot.get('tasks_verified', '-')}/{tot.get('task_count', 18)}" if tot else "-"
                cost = f"{tot.get('cost_usd', 0.0):.4f}" if tot else "-"
                table.add_row(
                    m.get("run_id", d.name),
                    str(m.get("status", "-")),
                    str((m.get("models") or {}).get("executor", "-")),
                    checks,
                    tasks,
                    wall_s,
                    cost,
                )
            except Exception:
                continue
    console.print(table)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    settings = Settings()
    reg = load_models_config(settings)
    model_id = args.model or settings.executor_model or reg.default_executor_model

    cfg = RunConfig(
        pack_id=args.pack,
        executor_model=model_id,
        orchestrator_model=args.orchestrator_model,
        lane_count=args.lanes,
        concurrency_cap=args.concurrency,
        effort=args.effort,
        max_output_tokens=args.max_tokens,
        budget_usd=args.budget,
        pytest_timeout_s=args.timeout,
        llm_review=args.llm_review,
    )

    def _on_ev(ev: dict[str, Any]) -> None:
        line = format_log_line(ev)
        if line is None:
            return
        lvl = line["level"]
        color = {"ok": "green", "warn": "yellow", "error": "red"}.get(lvl, "dim")
        console.print(f"[{color}][{ev['t_ms']/1000:6.2f}s] {line['text']}[/{color}]")

    engine = RunEngine(settings, cfg, registry=reg, on_event=_on_ev)
    state = asyncio.run(engine.run())

    # Self-audit parity check
    folded = fold_events(read_events(engine.run_dir))
    assert state == folded, "Incremental engine state diverged from folded WAL!"
    tot = state["totals"] or {}
    sha = compute_prefix_sha256(engine.run_dir)
    assert sha == tot.get("events_sha256"), "events_sha256 mismatch!"

    summary_text = (
        f"Run ID:      {engine.run_id}\n"
        f"Status:      {tot.get('status')}\n"
        f"Model:       {model_id} (effort={cfg.effort}, lanes={cfg.lane_count})\n"
        f"Verified:    {tot.get('checks_passed')}/{tot.get('task_count', 18) * 4} checks · "
        f"{tot.get('tasks_verified')}/{tot.get('task_count', 18)} tasks "
        f"(first-pass {tot.get('first_pass_tasks')}, retries {tot.get('retries_used')})\n"
        f"Timing:      wall {tot.get('wall_time_ms', 0)/1000:.2f}s · "
        f"sum-tasks {tot.get('sum_task_durations_ms', 0)/1000:.2f}s · "
        f"speedup {tot.get('speedup_vs_sum', 0):.2f}x\n"
        f"Cost:        ${tot.get('cost_usd', 0.0):.5f} ({tot.get('llm_calls')} calls, "
        f"{tot.get('tokens', {}).get('total', 0)} tok, "
        f"{tot.get('tokens', {}).get('cached_input', 0)} cached)\n"
        f"Events SHA:  {sha[:24]}...\n"
        f"Directory:   {engine.run_dir}"
    )
    console.print(Panel(summary_text, title="ExitZero Run Summary", border_style="green" if tot.get("status") == "completed" else "red"))
    return 0 if tot.get("status") == "completed" else 1


def _cmd_smoke(args: argparse.Namespace) -> int:
    from scripts.smoke_api import run_smoke

    return asyncio.run(run_smoke(live=args.live, max_total_usd=args.max_total_usd))


def _cmd_export(args: argparse.Namespace) -> int:
    res = export_run(
        args.run_id,
        slug=args.slug,
        title=args.title,
        featured=args.featured,
    )
    console.print(
        f"[green]Exported {res['run_id']} -> frontend/public/replays/{res['slug']}/ "
        f"({res['total_bytes'] / 1024:.1f} KiB, sha256={res['exported_events_sha256'][:16]}...)[/green]"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.cli", description="ExitZero CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_smoke = sub.add_parser("smoke", help="Run Phase 0 live API smoke probe")
    p_smoke.add_argument("--live", action="store_true")
    p_smoke.add_argument("--max-total-usd", type=float, default=0.50)
    p_smoke.set_defaults(func=_cmd_smoke)

    p_vp = sub.add_parser("verify-pack", help="Verify reference solutions for a task pack")
    p_vp.add_argument("pack", nargs="?", default="core-72")
    p_vp.set_defaults(func=_cmd_verify_pack)

    p_run = sub.add_parser("run", help="Execute a headless parallel swarm run")
    p_run.add_argument("--pack", default="core-72")
    p_run.add_argument("--model", default=None)
    p_run.add_argument("--effort", choices=["low", "high", "max"], default="low")
    p_run.add_argument("--max-tokens", type=int, default=4096)
    p_run.add_argument("--lanes", type=int, default=10)
    p_run.add_argument("--concurrency", type=int, default=10)
    p_run.add_argument("--budget", type=float, default=1.0)
    p_run.add_argument("--timeout", type=float, default=15.0)
    p_run.add_argument("--llm-review", action="store_true")
    p_run.add_argument("--orchestrator-model", default=None)
    p_run.set_defaults(func=_cmd_run)

    p_list = sub.add_parser("list", help="List recent recorded runs")
    p_list.add_argument("--limit", type=int, default=20)
    p_list.set_defaults(func=_cmd_list)

    p_exp = sub.add_parser("export", help="Export and scrub a recorded run for static-replay")
    p_exp.add_argument("run_id")
    p_exp.add_argument("--slug", required=True)
    p_exp.add_argument("--title", default=None)
    p_exp.add_argument("--featured", action="store_true")
    p_exp.set_defaults(func=_cmd_export)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
