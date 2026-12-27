import React, { useRef } from "react";
import { useHudStore } from "../state/store";
import { downloadBenchCsv, downloadBenchMarkdown } from "../utils/exportReport";
import { formatDurationMs, formatUsd } from "../utils/format";
import { ModelLogo } from "./ModelLogo";

export const BenchPanel: React.FC<{
  onLoadReplay?: (runId: string) => void;
  onRequestDeleteModel?: (modelLabel: string, runIds: string[], packLabel: string) => void;
  onOpenDiff?: () => void;
}> = ({ onLoadReplay, onRequestDeleteModel, onOpenDiff }) => {
  const bench = useHudStore((s) => s.benchData);
  const runsList = useHudStore((s) => s.runsList);
  const selectedPack = useHudStore((s) => s.selectedPack);
  const appConfig = useHudStore((s) => s.appConfig);
  const cycleIdxRef = useRef<Record<string, number>>({});

  const models = bench?.models || [];
  const totalRuns = models.reduce((acc, m) => acc + m.n_runs, 0);
  const hasComparablePack = Object.values(
    runsList.reduce<Record<string, number>>((acc, r) => {
      acc[r.pack_id] = (acc[r.pack_id] || 0) + 1;
      return acc;
    }, {})
  ).some((c) => c >= 2);
  const activePackId = bench?.pack_id || selectedPack;
  const packMeta = appConfig?.packs?.find((p) => p.pack_id === activePackId);
  const totalChecks = packMeta?.check_count || (["go-24", "typescript-24"].includes(activePackId) ? 24 : 72);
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
            {models.length}M · {totalRuns}H
          </span>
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

      {models.length === 0 ? (
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, color: "var(--text-secondary)" }}>
          No recorded heats yet — run /run or load a replay
        </div>
      ) : (
        <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 6 }}>
          {models.slice(0, 6).map((row) => {
            const pct = Math.min(100, (row.median_checks_passed / Math.max(1, totalChecks)) * 100);
            const rowKey = `${row.model}:${row.effort || "low"}`;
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
                      {row.median_checks_passed}/{totalChecks} <span style={{ color: "var(--text-dim)" }}>(n={row.n_runs})</span>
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
                <div className="bar-track" style={{ height: 4 }}>
                  <div className="bar-fill" style={{ width: `${pct}%`, background: "var(--emerald)" }} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};
