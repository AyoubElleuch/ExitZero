"""Headless CLI for ExitZero (`python -m backend.cli <smoke|verify-pack|run|ci|list|export>`)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from backend.config import Settings
from backend.engine import RunConfig, RunEngine
from backend.export import export_run
from backend.models_cfg import ConcurrencyCapError, load_models_config
from backend.recorder import compute_prefix_sha256, read_events
from backend.state import fold_events, format_log_line
from backend.verify_pack import verify_pack

console = Console()


def evaluate_ci_gates(
    *,
    status: str,
    checks_passed: int,
    check_count: int,
    tasks_verified: int,
    task_count: int,
    cost_usd: float,
    wall_time_ms: int,
    min_pass_pct: float = 100.0,
    max_cost_usd: Optional[float] = None,
    max_wall_s: Optional[float] = None,
) -> dict[str, Any]:
    """Evaluate pass/cost/time regression gates and return structured CI verdict."""
    pass_pct = round((checks_passed / max(1, check_count)) * 100.0, 2)
    wall_s = round(wall_time_ms / 1000.0, 2)
    gates: list[dict[str, Any]] = []

    gates.append(
        {
            "name": "status",
            "ok": status == "completed",
            "actual": status,
            "threshold": "completed",
        }
    )
    gates.append(
        {
            "name": "pass_rate",
            "ok": pass_pct >= min_pass_pct,
            "actual": f"{pass_pct:.1f}% ({checks_passed}/{check_count})",
            "threshold": f">= {min_pass_pct:.1f}%",
        }
    )
    if max_cost_usd is not None:
        gates.append(
            {
                "name": "max_cost",
                "ok": cost_usd <= max_cost_usd,
                "actual": f"${cost_usd:.4f}",
                "threshold": f"<= ${max_cost_usd:.4f}",
            }
        )
    if max_wall_s is not None:
        gates.append(
            {
                "name": "max_wall_time",
                "ok": wall_s <= max_wall_s,
                "actual": f"{wall_s:.1f}s",
                "threshold": f"<= {max_wall_s:.1f}s",
            }
        )

    passed = all(g["ok"] for g in gates)
    return {
        "passed": passed,
        "status": status,
        "pass_pct": pass_pct,
        "checks_passed": checks_passed,
        "check_count": check_count,
        "tasks_verified": tasks_verified,
        "task_count": task_count,
        "cost_usd": round(cost_usd, 6),
        "wall_time_s": wall_s,
        "gates": gates,
    }


def _format_ci_markdown(report: dict[str, Any]) -> str:
    badge = "PASS" if report["passed"] else "FAIL"
    lines = [
        f"## ExitZero CI Eval — {badge}",
        "",
        f"- **Run ID**: `{report['run_id']}`",
        f"- **Pack**: `{report['pack_id']}`",
        f"- **Model**: `{report['model']}` (`effort={report['effort']}`)",
        f"- **Score**: **{report['checks_passed']}/{report['check_count']}** checks ({report['pass_pct']:.1f}%) · {report['tasks_verified']}/{report['task_count']} tasks (1st-pass: {report.get('first_pass_tasks', 0)}, retries: {report.get('retries_used', 0)})",
        f"- **Cost / Time / Tokens**: `${report['cost_usd']:.4f}` · `{report['wall_time_s']:.1f}s` (`{report['time_per_solved_task_s']:.2f}s/solved`) · `{report.get('tokens_total', 0):,}` tok" if report.get("time_per_solved_task_s") is not None else f"- **Cost / Time / Tokens**: `${report['cost_usd']:.4f}` · `{report['wall_time_s']:.1f}s` · `{report.get('tokens_total', 0):,}` tok",
        "",
        "| Gate | Result | Actual | Threshold |",
        "|------|--------|--------|-----------|",
    ]
    for g in report["gates"]:
        mark = "PASS" if g["ok"] else "FAIL"
        lines.append(f"| `{g['name']}` | **{mark}** | {g['actual']} | {g['threshold']} |")
    failed_tasks = report.get("failed_tasks") or []
    if failed_tasks:
        lines.extend(["", f"**Failed tasks ({len(failed_tasks)}):** " + ", ".join(f"`{t}`" for t in failed_tasks)])
    lines.append("")
    return "\n".join(lines)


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
    table.add_column("1st-Pass", justify="right")
    table.add_column("Retries", justify="right")
    table.add_column("Wall (s)", justify="right")
    table.add_column("s/Solved", justify="right")
    table.add_column("Tokens", justify="right")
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
                wall_ms = int(m.get("wall_time_ms") or tot.get("wall_time_ms") or 0)
                wall_s = f"{wall_ms / 1000:.1f}"
                tasks_ver = int(tot.get("tasks_verified") or 0)
                s_per_solved = f"{(wall_ms / 1000.0) / tasks_ver:.2f}" if tasks_ver > 0 else "-"
                checks = f"{tot.get('checks_passed', '-')}/{tot.get('task_count', 18) * 4}" if tot else "-"
                tasks = f"{tot.get('tasks_verified', '-')}/{tot.get('task_count', 18)}" if tot else "-"
                first_pass = str(tot.get("first_pass_tasks", "-")) if tot else "-"
                retries = str(tot.get("retries_used", "-")) if tot else "-"
                tokens = f"{int((tot.get('tokens') or {}).get('total') or 0):,}" if tot else "-"
                cost = f"{tot.get('cost_usd', 0.0):.4f}" if tot else "-"
                table.add_row(
                    m.get("run_id", d.name),
                    str(m.get("status", "-")),
                    str((m.get("models") or {}).get("executor", "-")),
                    checks,
                    tasks,
                    first_pass,
                    retries,
                    wall_s,
                    s_per_solved,
                    tokens,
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
        context_tokens=args.context_tokens,
        sandbox_mode=args.sandbox,
        docker_image=args.docker_image,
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

    tasks_verified_n = int(tot.get("tasks_verified") or 0)
    wall_ms_n = int(tot.get("wall_time_ms") or 0)
    s_per_solved_str = f"{(wall_ms_n / 1000.0) / tasks_verified_n:.2f}s/solved" if tasks_verified_n > 0 else "n/a"
    summary_text = (
        f"Run ID:      {engine.run_id}\n"
        f"Status:      {tot.get('status')}\n"
        f"Model:       {model_id} (effort={cfg.effort}, lanes={cfg.lane_count})\n"
        f"Verified:    {tot.get('checks_passed')}/{tot.get('task_count', 18) * 4} checks · "
        f"{tasks_verified_n}/{tot.get('task_count', 18)} tasks "
        f"(first-pass {tot.get('first_pass_tasks')}, retries {tot.get('retries_used')})\n"
        f"Timing:      wall {wall_ms_n/1000:.2f}s · {s_per_solved_str} · "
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


def _cmd_ci(args: argparse.Namespace) -> int:
    settings = Settings()
    reg = load_models_config(settings)

    if args.from_run:
        rdir = settings.runs_dir / args.from_run
        mpath = rdir / "manifest.json"
        if not mpath.exists():
            console.print(f"[red]Run not found: {args.from_run}[/red]")
            return 2
        m = json.loads(mpath.read_text(encoding="utf-8"))
        tot = m.get("totals") or {}
        spath = rdir / "summary.json"
        state = json.loads(spath.read_text(encoding="utf-8")) if spath.exists() else fold_events(read_events(rdir))
        run_id = str(m.get("run_id") or args.from_run)
        pack_id = str(m.get("pack_id") or (state.get("config") or {}).get("pack_id") or "core-72")
        model_id = str((m.get("models") or {}).get("executor") or "unknown")
        effort = str(m.get("effort") or (state.get("config") or {}).get("effort") or "low")
        status = str(m.get("status") or state.get("status") or "unknown")
        task_count = int(tot.get("task_count") or state.get("task_count") or 18)
        check_count = task_count * 4
        checks_passed = int(tot.get("checks_passed") or 0)
        tasks_verified = int(tot.get("tasks_verified") or 0)
        cost_usd = float(tot.get("cost_usd") or 0.0)
        wall_ms = int(tot.get("wall_time_ms") or m.get("wall_time_ms") or state.get("wall_time_ms") or 0)
        first_pass_tasks = int(tot.get("first_pass_tasks") or 0)
        retries_used = int(tot.get("retries_used") or 0)
        tokens_total = int((tot.get("tokens") or {}).get("total") or 0)
        failed_tasks = [tid for tid, t in (state.get("tasks") or {}).items() if not t.get("verified")]
    else:
        if args.pack_file:
            from backend.custom_pack import import_custom_pack_bundle

            bundle = json.loads(Path(args.pack_file).read_text(encoding="utf-8"))
            import_custom_pack_bundle(bundle, mode="replace", tasks_dir=settings.tasks_dir)
            pack_id = "custom"
        else:
            pack_id = args.pack

        model_id = args.model or settings.executor_model or reg.default_executor_model
        effort = args.effort
        cfg = RunConfig(
            pack_id=pack_id,
            executor_model=model_id,
            lane_count=args.lanes,
            concurrency_cap=args.concurrency,
            effort=effort,
            max_output_tokens=args.max_tokens,
            budget_usd=args.budget,
            pytest_timeout_s=args.timeout,
            llm_review=False,
            context_tokens=args.context_tokens,
            sandbox_mode=args.sandbox,
            docker_image=args.docker_image,
        )

        def _on_ev(ev: dict[str, Any]) -> None:
            if args.quiet:
                return
            line = format_log_line(ev)
            if line is None:
                return
            console.print(f"[{ev['t_ms']/1000:6.2f}s] {line['text']}")

        engine = RunEngine(settings, cfg, registry=reg, on_event=_on_ev)
        state = asyncio.run(engine.run())
        tot = state.get("totals") or {}
        run_id = engine.run_id
        status = str(tot.get("status") or state.get("status") or "unknown")
        task_count = int(tot.get("task_count") or state.get("task_count") or 18)
        check_count = task_count * 4
        checks_passed = int(tot.get("checks_passed") or 0)
        tasks_verified = int(tot.get("tasks_verified") or 0)
        cost_usd = float(tot.get("cost_usd") or 0.0)
        wall_ms = int(tot.get("wall_time_ms") or state.get("wall_time_ms") or 0)
        first_pass_tasks = int(tot.get("first_pass_tasks") or 0)
        retries_used = int(tot.get("retries_used") or 0)
        tokens_total = int((tot.get("tokens") or {}).get("total") or 0)
        failed_tasks = [tid for tid, t in (state.get("tasks") or {}).items() if not t.get("verified")]

    verdict = evaluate_ci_gates(
        status=status,
        checks_passed=checks_passed,
        check_count=check_count,
        tasks_verified=tasks_verified,
        task_count=task_count,
        cost_usd=cost_usd,
        wall_time_ms=wall_ms,
        min_pass_pct=args.min_pass,
        max_cost_usd=args.max_cost,
        max_wall_s=args.max_wall_s,
    )
    time_per_solved_task_s = round((wall_ms / 1000.0) / tasks_verified, 3) if tasks_verified > 0 else None
    report = {
        "run_id": run_id,
        "pack_id": pack_id,
        "model": model_id,
        "effort": effort,
        "first_pass_tasks": first_pass_tasks,
        "retries_used": retries_used,
        "tokens_total": tokens_total,
        "time_per_solved_task_s": time_per_solved_task_s,
        "failed_tasks": failed_tasks,
        **verdict,
    }

    md = _format_ci_markdown(report)
    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.markdown_out:
        out_m = Path(args.markdown_out)
        out_m.parent.mkdir(parents=True, exist_ok=True)
        out_m.write_text(md, encoding="utf-8")
    gh_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_summary:
        with Path(gh_summary).open("a", encoding="utf-8") as fh:
            fh.write("\n" + md)

    table = Table(title=f"ExitZero CI Gate — {'PASS' if report['passed'] else 'FAIL'} ({run_id})")
    table.add_column("Gate")
    table.add_column("Status")
    table.add_column("Actual")
    table.add_column("Threshold")
    for g in report["gates"]:
        st_str = "[green]PASS[/green]" if g["ok"] else "[red]FAIL[/red]"
        table.add_row(g["name"], st_str, str(g["actual"]), str(g["threshold"]))
    console.print(table)
    return 0 if report["passed"] else 1


def parse_sessions_arg(raw: str) -> list[int]:
    """Parse comma-separated concurrent session counts (e.g. '1,2,4') into positive ints."""
    out: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        val = int(part)
        if val < 1:
            raise ValueError(f"Session count must be >= 1, got {val}")
        if val not in out:
            out.append(val)
    if not out:
        raise ValueError("At least one session count is required")
    return out


def format_sweep_markdown(
    rows: list[dict[str, Any]],
    *,
    pack_id: str,
    model_id: str,
    effort: str,
) -> str:
    """Format a concurrency sweep comparison table as Markdown."""
    lines = [
        f"## ExitZero Concurrency Sweep — `{model_id}` (`{pack_id}`, effort=`{effort}`)",
        "",
        "| Sessions | Score | Tasks | 1st-Pass | Retries | Wall (s) | s/Solved | Speedup | Tokens | Cost ($) |",
        "|---------:|------:|------:|---------:|--------:|---------:|---------:|--------:|-------:|---------:|",
    ]
    for r in rows:
        tps = f"{r['time_per_solved_task_ms'] / 1000:.2f}" if r.get("time_per_solved_task_ms") is not None else "n/a"
        sp = f"{r['speedup_vs_sum']:.2f}x" if r.get("speedup_vs_sum") is not None else "-"
        lines.append(
            f"| {r['sessions']} | {r['checks_passed']}/{r['check_count']} | "
            f"{r['tasks_verified']}/{r['task_count']} | {r['first_pass_tasks']} ({r['first_pass_pct']:.1f}%) | "
            f"{r['retries_used']} | {r['wall_time_ms'] / 1000:.2f} | {tps} | {sp} | "
            f"{r['tokens_total']:,} | ${r['cost_usd']:.4f} |"
        )
    lines.append("")
    return "\n".join(lines)


def _cmd_sweep(args: argparse.Namespace) -> int:
    settings = Settings()
    reg = load_models_config(settings)
    model_id = args.model or settings.executor_model or reg.default_executor_model
    sessions = parse_sessions_arg(args.sessions)
    # Validate the entire sweep before starting even the first model call.
    for n in sessions:
        reg.validate_concurrency_cap(n)

    rows: list[dict[str, Any]] = []
    for n in sessions:
        console.print(f"[cyan]Running concurrency sweep: {n} concurrent session(s)...[/cyan]")
        cfg = RunConfig(
            pack_id=args.pack,
            executor_model=model_id,
            lane_count=n,
            concurrency_cap=n,
            effort=args.effort,
            max_output_tokens=args.max_tokens,
            budget_usd=args.budget,
            pytest_timeout_s=args.timeout,
            llm_review=False,
            context_tokens=args.context_tokens,
            sandbox_mode=args.sandbox,
            docker_image=args.docker_image,
        )
        engine = RunEngine(settings, cfg, registry=reg)
        state = asyncio.run(engine.run())
        tot = state.get("totals") or {}
        task_count = int(tot.get("task_count") or state.get("task_count") or 18)
        tasks_ver = int(tot.get("tasks_verified") or 0)
        first_pass = int(tot.get("first_pass_tasks") or 0)
        wall_ms = int(tot.get("wall_time_ms") or state.get("wall_time_ms") or 0)
        rows.append(
            {
                "sessions": n,
                "run_id": engine.run_id,
                "status": str(tot.get("status") or state.get("status") or "unknown"),
                "checks_passed": int(tot.get("checks_passed") or 0),
                "check_count": task_count * 4,
                "tasks_verified": tasks_ver,
                "task_count": task_count,
                "first_pass_tasks": first_pass,
                "first_pass_pct": round((first_pass / max(1, task_count)) * 100.0, 1),
                "retries_used": int(tot.get("retries_used") or 0),
                "wall_time_ms": wall_ms,
                "time_per_solved_task_ms": int(round(wall_ms / tasks_ver)) if tasks_ver > 0 else None,
                "speedup_vs_sum": tot.get("speedup_vs_sum"),
                "tokens_total": int((tot.get("tokens") or {}).get("total") or 0),
                "cost_usd": round(float(tot.get("cost_usd") or 0.0), 6),
            }
        )

    table = Table(title=f"ExitZero Concurrency Sweep — {model_id} ({args.pack})")
    table.add_column("Sessions", justify="right", style="cyan")
    table.add_column("Score", justify="right")
    table.add_column("Tasks", justify="right")
    table.add_column("1st-Pass", justify="right")
    table.add_column("Retries", justify="right")
    table.add_column("Wall (s)", justify="right")
    table.add_column("s/Solved", justify="right")
    table.add_column("Speedup", justify="right")
    table.add_column("Tokens", justify="right")
    table.add_column("Cost ($)", justify="right")
    for r in rows:
        tps = f"{r['time_per_solved_task_ms'] / 1000:.2f}" if r["time_per_solved_task_ms"] is not None else "n/a"
        sp = f"{r['speedup_vs_sum']:.2f}x" if r["speedup_vs_sum"] is not None else "-"
        table.add_row(
            str(r["sessions"]),
            f"{r['checks_passed']}/{r['check_count']}",
            f"{r['tasks_verified']}/{r['task_count']}",
            f"{r['first_pass_tasks']} ({r['first_pass_pct']:.1f}%)",
            str(r["retries_used"]),
            f"{r['wall_time_ms'] / 1000:.2f}",
            tps,
            sp,
            f"{r['tokens_total']:,}",
            f"{r['cost_usd']:.4f}",
        )
    console.print(table)

    payload = {
        "pack_id": args.pack,
        "model": model_id,
        "effort": args.effort,
        "sessions": sessions,
        "results": rows,
    }
    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if args.markdown_out:
        out_m = Path(args.markdown_out)
        out_m.parent.mkdir(parents=True, exist_ok=True)
        out_m.write_text(
            format_sweep_markdown(rows, pack_id=args.pack, model_id=model_id, effort=args.effort),
            encoding="utf-8",
        )
    return 0 if all(r["status"] == "completed" for r in rows) else 1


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
    p_run.add_argument("--context-tokens", type=int, default=0, help="Pad prompts to a fixed context size (e.g. 100000 or 256000)")
    p_run.add_argument("--sandbox", choices=["local", "docker"], default="local", help="Execution sandbox mode (local process or ephemeral Docker container)")
    p_run.add_argument("--docker-image", default="python:3.11-slim", help="Docker image used when --sandbox docker is set")
    p_run.add_argument("--llm-review", action="store_true")
    p_run.add_argument("--orchestrator-model", default=None)
    p_run.set_defaults(func=_cmd_run)

    p_ci = sub.add_parser("ci", help="Run headless regression eval with pass/cost/time gates (CI mode)")
    p_ci.add_argument("--pack", default="core-72", help="Task pack ID (core-72, hard-72, extreme-72, go-24, typescript-24, custom)")
    p_ci.add_argument("--pack-file", default=None, help="Path to a shared .exitzero-pack.json bundle")
    p_ci.add_argument("--from-run", default=None, help="Evaluate gates against an existing recorded run ID (zero LLM cost)")
    p_ci.add_argument("--model", default=None, help="Executor model ID")
    p_ci.add_argument("--effort", choices=["low", "medium", "high", "max"], default="low")
    p_ci.add_argument("--max-tokens", type=int, default=4096)
    p_ci.add_argument("--lanes", type=int, default=10)
    p_ci.add_argument("--concurrency", type=int, default=10)
    p_ci.add_argument("--budget", type=float, default=1.0)
    p_ci.add_argument("--timeout", type=float, default=15.0)
    p_ci.add_argument("--context-tokens", type=int, default=0, help="Pad prompts to a fixed context size (e.g. 100000 or 256000)")
    p_ci.add_argument("--sandbox", choices=["local", "docker"], default="local", help="Execution sandbox mode (local process or ephemeral Docker container)")
    p_ci.add_argument("--docker-image", default="python:3.11-slim", help="Docker image used when --sandbox docker is set")
    p_ci.add_argument("--min-pass", type=float, default=90.0, help="Minimum check pass percentage (0-100)")
    p_ci.add_argument("--max-cost", type=float, default=None, help="Maximum allowed run cost in USD")
    p_ci.add_argument("--max-wall-s", type=float, default=None, help="Maximum allowed wall time in seconds")
    p_ci.add_argument("--json-out", default=None, help="Write structured CI JSON report to path")
    p_ci.add_argument("--markdown-out", default=None, help="Write Markdown summary report to path")
    p_ci.add_argument("--quiet", action="store_true", help="Suppress per-event log lines")
    p_ci.set_defaults(func=_cmd_ci)

    p_sweep = sub.add_parser("sweep", help="Compare model performance across concurrent session counts (e.g. 1,2,4)")
    p_sweep.add_argument("--pack", default="core-72")
    p_sweep.add_argument("--model", default=None)
    p_sweep.add_argument("--sessions", default="1,2,4", help="Comma-separated concurrent session counts (default: 1,2,4)")
    p_sweep.add_argument("--effort", choices=["low", "high", "max"], default="low")
    p_sweep.add_argument("--max-tokens", type=int, default=4096)
    p_sweep.add_argument("--budget", type=float, default=2.0, help="Per-run budget cap in USD")
    p_sweep.add_argument("--timeout", type=float, default=15.0)
    p_sweep.add_argument("--context-tokens", type=int, default=0, help="Pad prompts to a fixed context size (e.g. 100000 or 256000)")
    p_sweep.add_argument("--sandbox", choices=["local", "docker"], default="local", help="Execution sandbox mode (local process or ephemeral Docker container)")
    p_sweep.add_argument("--docker-image", default="python:3.11-slim", help="Docker image used when --sandbox docker is set")
    p_sweep.add_argument("--json-out", default=None, help="Write sweep JSON report to path")
    p_sweep.add_argument("--markdown-out", default=None, help="Write sweep Markdown comparison table to path")
    p_sweep.set_defaults(func=_cmd_sweep)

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
    try:
        return int(args.func(args))
    except ConcurrencyCapError as exc:
        console.print(f"[red]{exc}[/red]")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
