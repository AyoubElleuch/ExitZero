import React, { useRef } from "react";
import { useHudStore } from "../state/store";
import { downloadBenchCsv, downloadBenchMarkdown } from "../utils/exportReport";
import { formatDurationMs, formatUsd } from "../utils/format";
import { ModelLogo } from "./ModelLogo";

export const BenchPanel: React.FC<{
  onLoadReplay?: (runId: string) => void;
  onRequestDeleteModel?: (modelLabel: string, runIds: string[], packLabel: string) => void;
  onOpenDiff?: () => void;
  onOpenSweep?: () => void;
}> = ({ onLoadReplay, onRequestDeleteModel, onOpenDiff, onOpenSweep }) => {
  const bench = useHudStore((s) => s.benchData);
  const runsList = useHudStore((s) => s.runsList);
  const selectedPack = useHudStore((s) => s.selectedPack);
  const appConfig = useHudStore((s) => s.appConfig);
  const cycleIdxRef = useRef<Record<string, number>>({});

  const models = bench?.models || [];
  const roster = bench?.configured_models || [];
  const measuredIds = new Set(models.map((m) => m.model));
  const unmeasured = roster.filter((m) => !measuredIds.has(m.id));
  const cohorts = Array.from(new Set(models.map((m) => m.cohort_key || "legacy")));
  const fmt = (n: number | null | undefined, digits = 1) => n == null ? "—" : n.toFixed(digits);
  const totalRuns = models.reduce((acc, m) => acc + m.n_runs, 0);
  const hasComparablePack = Object.values(
    runsList.reduce<Record<string, number>>((acc, r) => {
      acc[r.pack_id] = (acc[r.pack_id] || 0) + 1;
      return acc;
    }, {})
  ).some((c) => c >= 2);
  const activePackId = bench?.pack_id || selectedPack;
  const packMeta = appConfig?.packs?.find((p) => p.pack_id === activePackId);
  const totalChecks =
    bench?.check_count ??
    packMeta?.check_count ??
    (["go-24", "typescript-24"].includes(activePackId) ? 24 : 72);
  const packLabel =
    activePackId === "extreme-72"
      ? "EXTRA HARD"
      : activePackId === "hard-72"
        ? "HARD"
        : activePackId === "custom"
          ? (packMeta?.title || "CUSTOM").toUpperCase()
          : activePackId === "go-24" ? "GO" : activePackId === "typescript-24" ? "TYPESCRIPT" : "DEFAULT";

  const handleModelClick = (model: string, runIds: string[]) => {
    if (!runIds.length || !onLoadReplay) return;
    const idx = cycleIdxRef.current[model] ?? 0;
    onLoadReplay(runIds[idx % runIds.length]);
    cycleIdxRef.current[model] = (idx + 1) % runIds.length;
  };

  return (
    <section className="bottom-panel">
      <div className="panel-header">
        <span className="panel-title">bench · {packLabel}</span>
        <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span className="panel-meta">
            {new Set([...models.map((m) => m.model), ...roster.map((m) => m.id)]).size}M · {totalRuns}H
          </span>
          {onOpenSweep && (
            <button
              type="button"
              className="pill-btn sm"
              onClick={onOpenSweep}
              title="Run or compare 1, 2, and 4 concurrent sessions side-by-side"
            >
              Sweep
            </button>
          )}
          {onOpenDiff && hasComparablePack && (
            <button
              type="button"
              className="pill-btn sm"
              onClick={onOpenDiff}
              title="Compare two runs side-by-side (checks, cost, speed & code diff)"
            >
              ⇄ Diff
            </button>
          )}
          {bench && models.length > 0 && (
            <div className="pill-row">
              <button
                type="button"
                className="pill-btn sm"
                onClick={() => downloadBenchMarkdown(bench)}
                title={`Export ${packLabel} bench comparison as Markdown (.md)`}
              >
                ↓ MD
              </button>
              <button
                type="button"
                className="pill-btn sm"
                onClick={() => downloadBenchCsv(bench)}
                title={`Export ${packLabel} bench comparison as CSV (.csv)`}
              >
                ↓ CSV
              </button>
            </div>
          )}
        </div>
      </div>

      {models.length === 0 && unmeasured.length === 0 ? (
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, color: "var(--text-secondary)" }}>
          No recorded heats yet — run /run or load a replay
        </div>
      ) : (
        <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 6 }}>
          {cohorts.map((cohort) => {
            const group = models.filter((row) => (row.cohort_key || "legacy") === cohort);
            const cfg = group[0].comparison_config;
            return <React.Fragment key={cohort}>
              <div style={{ color: "var(--text-secondary)", fontSize: 9, padding: "2px 3px" }}>
                {group[0].comparable && cfg ? `Requested ${cfg.effort} · ${cfg.concurrency_cap} slots / ${cfg.lane_count} lanes · ${cfg.max_output_tokens} max out · runtime ${cfg.configured_runtime_effort_at_start ? "declared " + cfg.configured_runtime_effort_at_start : "unknown"}` : "Configuration unknown — not ranked across cohorts"}
              </div>
              {group.map((row) => {
            const pct = Math.min(100, (row.median_checks_passed / Math.max(1, totalChecks)) * 100);
            const rowKey = `${row.model}:${cohort}`;
            const current = roster.find((m) => m.id === row.model);
            return (
              <div
                key={rowKey}
                onClick={() => handleModelClick(rowKey, row.run_ids)}
                style={{ cursor: "pointer", padding: "3px 4px", borderRadius: 3, background: "var(--bg-inset)", border: "1px solid var(--border-hairline)" }}
                title={`${row.model} (${row.effort || "low"}) · n=${row.n_runs} · mean ${formatUsd(row.mean_cost_usd)} · median ${formatDurationMs(
                  row.median_wall_time_ms
                )} · click to replay heat`}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 10.5, marginBottom: 3, gap: 6 }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 5, minWidth: 0, color: "var(--text-primary)", fontWeight: 600 }}>
                    <ModelLogo modelId={row.model} label={row.short_label} size={13} />
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {row.short_label}
                    </span>
                  </span>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
                    <span style={{ color: "var(--emerald)" }}>
                      {row.median_checks_passed}/{totalChecks} · {fmt(row.median_checks_pct ?? pct)}% <span style={{ color: "var(--text-dim)" }}>(n={row.n_runs})</span>
                    </span>
                    {onRequestDeleteModel && (
                      <button
                        type="button"
                        className="row-del-btn compact"
                        title={`Delete all ${row.n_runs} recorded heat(s) for ${row.short_label}`}
                        aria-label={`Delete ${row.short_label} heats`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onRequestDeleteModel(row.short_label, row.run_ids, packLabel);
                        }}
                      >
                        ×
                      </button>
                    )}
                  </span>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: `repeat(${Math.max(1, row.task_pass_matrix.length)}, 1fr)`, gap: 2, marginBottom: 3 }}>
                  {row.task_pass_matrix.map((cell) => (
                    <div
                      key={cell.task_id}
                      title={`${cell.task_id}: ${Math.round(cell.pass_rate * 100)}%`}
                      style={{
                        height: 6,
                        borderRadius: 1,
                        background: cell.pass_rate > 0 ? "#26D07C" : "#FF4D5E",
                        opacity: cell.pass_rate > 0 ? 0.35 + cell.pass_rate * 0.65 : 0.45,
                      }}
                    />
                  ))}
                </div>
                <div style={{ fontSize: 9, color: "var(--text-secondary)", marginBottom: 3 }}>
                  {row.mean_first_pass_pct == null ? "—" : fmt(row.mean_first_pass_pct) + "%"} first pass · {fmt(row.median_tasks_per_min)} verified tasks/min
                </div>
                <div style={{ fontSize: 9, color: "var(--text-secondary)", marginBottom: 3 }} title="Observed SSE output-token rate is an estimate based on provider counts and the first-to-last generated delta window, not exact engine decode. Aggregate uses the union of measured active stream intervals. Recorded run output/s includes test and wait time.">
                  Observed stream ≈{fmt(row.median_stream_tps)} t/s · aggregate {fmt(row.median_aggregate_stream_tps)} t/s · {row.measured_calls ?? 0}/{row.total_calls ?? "?"} measured
                </div>
                <div style={{ fontSize: 9, color: "var(--text-secondary)", marginBottom: 3 }}>
                  Run {fmt(row.median_recorded_run_output_tps)} recorded out/s
                  {current && ` · ${current.availability}${current.configured_runtime_effort ? ` · configured ${current.configured_runtime_effort}` : ""}`}
                </div>
                <div className="bar-track" style={{ height: 4 }}>
                  <div className="bar-fill" style={{ width: `${pct}%`, background: "var(--emerald)" }} />
                </div>
              </div>
            );
              })}
            </React.Fragment>;
          })}
          {unmeasured.length > 0 && <div style={{ color: "var(--text-secondary)", fontSize: 9, padding: "2px 3px" }}>Configured · not ranked</div>}
          {unmeasured.map((model) => (
            <div key={model.id} style={{ padding: "5px 4px", borderRadius: 3, background: "var(--bg-inset)", border: "1px solid var(--border-hairline)", cursor: model.latest_run?.run_id ? "pointer" : "default" }} onClick={() => model.latest_run?.run_id && onLoadReplay?.(model.latest_run.run_id)}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 5, fontSize: 10.5, color: "var(--text-primary)" }}>
                <span><ModelLogo modelId={model.id} label={model.label} size={13} /> {model.label}</span>
                <span style={{ color: "var(--text-secondary)" }}>{model.availability}</span>
              </div>
              <div style={{ fontSize: 9, color: "var(--text-secondary)" }}>
                {model.latest_run ? `Latest: ${model.latest_run.status}${model.latest_run.checks_passed != null ? ` · ${model.latest_run.checks_passed}/${model.latest_run.check_count} (not ranked)` : ""}` : "Not measured"}
                {model.configured_runtime_effort ? ` · configured ${model.configured_runtime_effort}` : ""}
              </div>
              <div style={{ fontSize: 9, color: "var(--text-dim)" }}>Stream t/s — · quality not ranked</div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
};
