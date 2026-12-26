import { selectHudKpis } from "../state/selectors";
import type { RunState } from "../state/types";
import { formatDurationMs, formatTokens, formatUsd } from "./format";

export function buildMarkdownReport(state: RunState): string {
  const kpis = selectHudKpis(state);
  const runId = state.run_id || "unknown";
  const model = state.config?.models.executor || "unknown";
  const effort = state.config?.effort || "low";
  const wallMs = state.wall_time_ms ?? state.t_ms;
  const sumMs = state.sum_task_durations_ms || 0;
  const speedup = wallMs > 0 && sumMs > 0 ? `${(sumMs / wallMs).toFixed(2)}x` : "—";
  const approx = state.cost.exact_cost_ratio < 1 && state.cost.llm_calls > 0;

  const lines: string[] = [
    `# ExitZero Verification Report — \`${runId}\``,
    "",
    "## Summary",
    "",
    "| Metric | Value |",
    "| --- | --- |",
    `| **Model** | \`${model}\` (effort: \`${effort}\`) |`,
    `| **Status** | \`${state.status}\` (stage: \`${state.stage}\`) |`,
    `| **Verified Checks** | **${kpis.checksPassed}/${kpis.checkTotal}** |`,
    `| **Verified Specs** | **${kpis.tasksVerified}/${kpis.taskTotal}** (first-pass: ${kpis.firstPassPct}%, retries: ${kpis.retriesUsed}) |`,
    `| **Clean-Room Review** | ${state.review.clean_room_ok}/${state.review.total_to_review} passed |`,
    `| **Wall Time / Speedup** | ${formatDurationMs(wallMs)} wall vs ${formatDurationMs(sumMs)} Σ-tasks (${speedup}) |`,
    `| **Total Cost** | ${formatUsd(state.cost.cost_usd_total, approx)} (${state.cost.llm_calls} LLM calls) |`,
    `| **Tokens** | ${formatTokens(state.cost.tokens.total)} total (${formatTokens(state.cost.tokens.input)} in, ${formatTokens(state.cost.tokens.cached_input)} cached, ${formatTokens(state.cost.tokens.output)} out) |`,
  ];

  if (state.totals?.events_sha256) {
    lines.push(`| **Events SHA-256** | \`${state.totals.events_sha256}\` |`);
  }

  lines.push(
    "",
    "## Per-Task Breakdown",
    "",
    "| Task | Tag | Verdict | Checks | Attempts | Duration | Cost |",
    "| --- | --- | --- | ---: | ---: | ---: | ---: |"
  );

  for (const t of Object.values(state.tasks)) {
    const verdict = t.verified ? "PASS" : t.status.toUpperCase();
    lines.push(
      `| \`${t.task_id}\` | ${t.tag} | ${verdict} | ${t.last_passed_count}/4 | ${t.attempts_used} | ${formatDurationMs(
        t.duration_ms
      )} | ${formatUsd(t.total_cost_usd)} |`
    );
  }

  lines.push("");
  return lines.join("\n");
}

export function downloadMarkdownReport(state: RunState): void {
  const md = buildMarkdownReport(state);
  const runId = state.run_id || "run";
  // Also persist cleanly to gitignored data/reports/ when local backend is available
  fetch("/api/user-data/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_id: runId, markdown: md }),
  }).catch(() => {});

  const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `exitzero-report-${runId}.md`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
