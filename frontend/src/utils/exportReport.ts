import { selectHudKpis } from "../state/selectors";
import type { RunState } from "../state/types";
import type { BenchData } from "../transport/types";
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

function triggerDownload(content: string, filename: string, mime: string): void {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function buildBenchMarkdown(bench: BenchData): string {
  const packId = bench.pack_id || "core-72";
  const lines: string[] = [
    `# ExitZero Benchmark Comparison — \`${packId}\``,
    "",
    `> Pack hash: \`${bench.pack_hash || "—"}\` · Models: **${bench.models.length}**`,
    "",
    "## Benchmark cohorts (compare only equal settings)",
    "",
    "| Model | Requested effort | Slots/Lanes | Heats | Median Checks | Tasks Verified | First-Pass | Tasks/min | Observed stream t/s | Aggregate stream t/s | Coverage | Recorded run out/s | Median Wall | Mean Cost |",
    "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
  ];

  const f = (n: number | null | undefined) => n == null ? "—" : n.toFixed(2);
  bench.models.forEach((m) => {
    const cfg = m.comparison_config;
    lines.push(
      `| \`${m.model}\` | \`${m.effort ?? "unknown"}\` | ${cfg?.concurrency_cap ?? "?"}/${cfg?.lane_count ?? "?"} | ${m.n_runs} | **${m.median_checks_passed}/${bench.check_count ?? "?"}** | ${m.median_tasks_verified}/${bench.task_count ?? "?"} | ${f(m.mean_first_pass_pct)}% | ${f(m.median_tasks_per_min)} | ${f(m.median_stream_tps)} | ${f(m.median_aggregate_stream_tps)} | ${m.measured_calls ?? 0}/${m.total_calls ?? "?"} | ${f(m.median_recorded_run_output_tps)} | ${formatDurationMs(m.median_wall_time_ms)} | ${formatUsd(m.mean_cost_usd)} |`
    );
  });
  lines.push("", "Observed stream t/s is a client-observed estimate, not exact engine decode. Recorded run output/s includes tests and waiting. Requested effort is not proof of effective reasoning.");
  if (bench.configured_models?.length) {
    lines.push("", "## Configured roster (not ranked)", "", "| Model | Availability | Configured runtime effort | Latest run status |", "| --- | --- | --- | --- |");
    bench.configured_models.forEach((m) => lines.push(`| ${m.label.replaceAll("|", "\\|")} | ${m.availability} | ${m.configured_runtime_effort ?? "unknown"} | ${m.latest_run?.status ?? "not measured"} |`));
  }

  if (bench.models.length > 0 && bench.models[0].task_pass_matrix.length > 0) {
    const taskIds = bench.models[0].task_pass_matrix.map((c) => c.task_id);
    lines.push(
      "",
      "## Per-Task Pass Rate Matrix",
      "",
      `| Task | ${bench.models.map((m) => `\`${m.short_label}\``).join(" | ")} |`,
      `| --- | ${bench.models.map(() => "---:").join(" | ")} |`
    );
    for (const tid of taskIds) {
      const cells = bench.models.map((m) => {
        const found = m.task_pass_matrix.find((c) => c.task_id === tid);
        if (!found) return "—";
        const pct = Math.round(found.pass_rate * 100);
        return pct === 100 ? "100% ✓" : pct === 0 ? "0% ✗" : `${pct}%`;
      });
      lines.push(`| \`${tid}\` | ${cells.join(" | ")} |`);
    }
  }

  lines.push("");
  return lines.join("\n");
}

export function downloadBenchMarkdown(bench: BenchData): void {
  const md = buildBenchMarkdown(bench);
  const packId = bench.pack_id || "core-72";
  fetch("/api/user-data/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_id: `bench-${packId}`, markdown: md }),
  }).catch(() => {});
  triggerDownload(md, `exitzero-bench-${packId}.md`, "text/markdown;charset=utf-8");
}

function csvEscape(v: string | number): string {
  const s = String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function downloadBenchCsv(bench: BenchData): void {
  const packId = bench.pack_id || "core-72";
  const taskIds =
    bench.models.length > 0 ? bench.models[0].task_pass_matrix.map((c) => c.task_id) : [];
  const header = [
    "cohort",
    "pack_id",
    "model",
    "requested_effort",
    "availability",
    "latest_run_status",
    "concurrency_cap",
    "lane_count",
    "heats_n",
    "median_checks_passed",
    "mean_checks_passed",
    "median_tasks_verified",
    "mean_first_pass_pct",
    "median_tasks_per_min",
    "median_observed_stream_tps",
    "median_aggregate_stream_tps",
    "measured_calls",
    "total_calls",
    "median_recorded_run_output_tps",
    "median_wall_time_ms",
    "mean_cost_usd",
    ...taskIds,
  ];
  const rows: string[] = [header.map(csvEscape).join(",")];
  bench.models.forEach((m) => {
    const rateByTask = new Map(m.task_pass_matrix.map((c) => [c.task_id, Math.round(c.pass_rate * 100)]));
    const cols: Array<string | number> = [
      m.cohort_key ?? "unknown",
      packId,
      m.model,
      m.effort ?? "unknown",
      bench.configured_models?.find((r) => r.id === m.model)?.availability ?? "",
      bench.configured_models?.find((r) => r.id === m.model)?.latest_run?.status ?? "",
      m.comparison_config?.concurrency_cap ?? "",
      m.comparison_config?.lane_count ?? "",
      m.n_runs,
      m.median_checks_passed,
      m.mean_checks_passed,
      m.median_tasks_verified,
      m.mean_first_pass_pct ?? "",
      m.median_tasks_per_min ?? "",
      m.median_stream_tps ?? "",
      m.median_aggregate_stream_tps ?? "",
      m.measured_calls ?? "",
      m.total_calls ?? "",
      m.median_recorded_run_output_tps ?? "",
      m.median_wall_time_ms,
      m.mean_cost_usd,
      ...taskIds.map((tid) => rateByTask.get(tid) ?? ""),
    ];
    rows.push(cols.map(csvEscape).join(","));
  });
  const measuredIds = new Set(bench.models.map((m) => m.model));
  for (const m of bench.configured_models ?? []) {
    if (measuredIds.has(m.id)) continue;
    rows.push(["not ranked", packId, m.id, "", m.availability, m.latest_run?.status ?? "not measured", ...Array(header.length - 6).fill("")].map(csvEscape).join(","));
  }
  triggerDownload(rows.join("\n") + "\n", `exitzero-bench-${packId}.csv`, "text/csv;charset=utf-8");
}
