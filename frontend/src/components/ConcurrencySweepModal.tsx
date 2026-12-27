import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useHudStore } from "../state/store";
import type { LiveApiSource } from "../transport/LiveApiSource";
import type { RunListItem } from "../transport/types";
import { formatDurationMs, formatUsd } from "../utils/format";
import { ModelLogo } from "./ModelLogo";

const SESSION_OPTIONS = [1, 2, 4, 8, 10] as const;

interface SweepRow {
  sessions: number;
  run_id: string;
  status: string;
  checks_passed: number;
  check_count: number;
  tasks_verified: number;
  task_count: number;
  first_pass_tasks: number;
  retries_used: number;
  wall_time_ms: number;
  tokens_total: number;
  cost_usd: number;
}

function itemToRow(r: RunListItem): SweepRow {
  return {
    sessions: r.lane_count || 10,
    run_id: r.run_id,
    status: r.status,
    checks_passed: r.checks_passed,
    check_count: r.check_count || 72,
    tasks_verified: r.tasks_verified,
    task_count: r.task_count || 18,
    first_pass_tasks: r.first_pass_tasks ?? Math.max(0, r.tasks_verified - (r.retry_success_tasks ?? 0)),
    retries_used: r.retries_used ?? 0,
    wall_time_ms: r.wall_time_ms ?? 0,
    tokens_total: r.tokens_total ?? 0,
    cost_usd: r.cost_usd ?? 0,
  };
}

function shortModelName(modelId: string): string {
  return (modelId || "").split("/").pop()?.split("::").pop() || modelId || "model";
}

function packDisplayName(packId: string): string {
  if (packId === "extreme-72") return "Extra Hard";
  if (packId === "hard-72") return "Hard";
  if (packId === "custom") return "Custom";
  return "Default";
}

export const ConcurrencySweepModal: React.FC<{
  liveApi: LiveApiSource | null;
  onClose: () => void;
  onRefresh?: () => Promise<void>;
}> = ({ liveApi, onClose, onRefresh }) => {
  const runsList = useHudStore((s) => s.runsList);
  const selectedModel = useHudStore((s) => s.selectedModel);
  const selectedPack = useHudStore((s) => s.selectedPack);
  const selectedEffort = useHudStore((s) => s.selectedEffort);
  const maxOutputTokens = useHudStore((s) => s.maxOutputTokens);
  const budgetUsd = useHudStore((s) => s.budgetUsd);
  const promptSig = useHudStore((s) => s.promptSig);
  const promptTrace = useHudStore((s) => s.promptTrace);

  const [selectedSessions, setSelectedSessions] = useState<number[]>([1, 2, 4]);
  const [running, setRunning] = useState(false);
  const [activeSession, setActiveSession] = useState<number | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [sweepRows, setSweepRows] = useState<SweepRow[]>([]);
  const cancelledRef = useRef(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !running) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, running]);

  const toggleSession = (n: number) => {
    setSelectedSessions((prev) =>
      prev.includes(n)
        ? prev.length > 1
          ? prev.filter((x) => x !== n)
          : prev
        : [...prev, n].sort((a, b) => a - b)
    );
  };

  // Group latest recorded run per concurrency level for the active model + pack
  const existingRows = useMemo(() => {
    const byLane = new Map<number, RunListItem>();
    for (const r of runsList) {
      if (r.pack_id !== selectedPack) continue;
      if (selectedModel && r.executor_model !== selectedModel) continue;
      const lane = r.lane_count || 10;
      if (!byLane.has(lane)) byLane.set(lane, r);
    }
    return Array.from(byLane.values())
      .map(itemToRow)
      .sort((a, b) => a.sessions - b.sessions);
  }, [runsList, selectedModel, selectedPack]);

  const rows = sweepRows.length > 0 ? sweepRows : existingRows;

  // Compute summary KPIs across displayed session levels
  const kpis = useMemo(() => {
    if (rows.length === 0) return null;
    const validWalls = rows.filter((r) => r.wall_time_ms > 0);
    const bestWall = validWalls.length > 0 ? Math.min(...validWalls.map((r) => r.wall_time_ms)) : 0;
    const solvedRates = rows
      .filter((r) => r.tasks_verified > 0 && r.wall_time_ms > 0)
      .map((r) => r.wall_time_ms / 1000 / r.tasks_verified);
    const bestPerSolved = solvedRates.length > 0 ? Math.min(...solvedRates) : null;
    const avgFirstPass =
      rows.reduce((acc, r) => acc + (r.first_pass_tasks / Math.max(1, r.task_count)) * 100, 0) /
      rows.length;
    const baseRow = rows[0];
    const fastestRow = validWalls.length > 0 ? validWalls.reduce((a, b) => (a.wall_time_ms < b.wall_time_ms ? a : b)) : null;
    const speedup =
      baseRow && fastestRow && baseRow.wall_time_ms > 0 && fastestRow.wall_time_ms > 0 && rows.length >= 2
        ? baseRow.wall_time_ms / fastestRow.wall_time_ms
        : null;
    return { bestWall, bestPerSolved, avgFirstPass, speedup };
  }, [rows]);

  const waitForRunCompletion = async (api: LiveApiSource, runId: string): Promise<RunListItem | null> => {
    while (!cancelledRef.current) {
      await new Promise((res) => setTimeout(res, 1500));
      try {
        const list = await api.listRuns();
        const found = list.find((r) => r.run_id === runId);
        if (found && found.status !== "running") return found;
      } catch {
        // transient poll error, retry
      }
    }
    return null;
  };

  const handleRunSweep = async () => {
    if (!liveApi || running || selectedSessions.length === 0) return;
    setRunning(true);
    setError(null);
    setSweepRows([]);
    cancelledRef.current = false;

    const collected: SweepRow[] = [];
    try {
      for (const n of selectedSessions) {
        if (cancelledRef.current) break;
        setActiveSession(n);
        const started = await liveApi.startRun({
          pack_id: selectedPack,
          model: selectedModel || "",
          concurrency_cap: n,
          effort: selectedEffort,
          max_output_tokens: maxOutputTokens,
          budget_usd: budgetUsd,
          llm_review: false,
          cache_ttl: "5m",
          prompt_options: { spec: true, sig: promptSig, trace: promptTrace },
        });
        setActiveRunId(started.run_id);
        const done = await waitForRunCompletion(liveApi, started.run_id);
        if (done) {
          collected.push(itemToRow(done));
          setSweepRows([...collected]);
        }
        if (onRefresh) await onRefresh();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(false);
      setActiveSession(null);
      setActiveRunId(null);
    }
  };

  const handleStopSweep = async () => {
    cancelledRef.current = true;
    if (liveApi && activeRunId) {
      try {
        await liveApi.cancelRun(activeRunId);
      } catch {
        // ignore cancel error
      }
    }
  };

  const handleCopyMarkdown = () => {
    const header = [
      `## Concurrency Sweep — ${selectedModel || "model"} (${selectedPack})`,
      "",
      "| Sessions | Score | Tasks | 1st-Pass | Retries | Wall | s/Solved | Tokens | Cost |",
      "|---------:|------:|------:|---------:|--------:|-----:|---------:|-------:|-----:|",
    ];
    const body = rows.map((r) => {
      const sPerSolved = r.tasks_verified > 0 ? `${(r.wall_time_ms / 1000 / r.tasks_verified).toFixed(2)}s` : "n/a";
      const fpPct = ((r.first_pass_tasks / Math.max(1, r.task_count)) * 100).toFixed(1);
      return `| ${r.sessions} | ${r.checks_passed}/${r.check_count} | ${r.tasks_verified}/${r.task_count} | ${r.first_pass_tasks} (${fpPct}%) | ${r.retries_used} | ${formatDurationMs(r.wall_time_ms)} | ${sPerSolved} | ${r.tokens_total.toLocaleString()} | ${formatUsd(r.cost_usd)} |`;
    });
    navigator.clipboard.writeText([...header, ...body].join("\n")).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    });
  };

  const modelShort = shortModelName(selectedModel || "");

  return createPortal(
    <div
      className="ak-backdrop"
      onClick={() => !running && onClose()}
      role="dialog"
      aria-modal="true"
      aria-label="Concurrency Sweep"
    >
      <div
        className="ak-modal rd-modal"
        style={{ maxWidth: 880, width: "92vw" }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="ak-header ct-header">
          <div className="ct-header-left" style={{ gap: 10 }}>
            <div className="ak-title">Concurrency Sweep</div>
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                padding: "2px 8px",
                borderRadius: 4,
                background: "var(--bg-inset)",
                border: "1px solid var(--border-hairline)",
                fontSize: 11,
                color: "var(--text-primary)",
              }}
            >
              {selectedModel && <ModelLogo modelId={selectedModel} label={modelShort} size={13} />}
              <span>{modelShort}</span>
              <span style={{ color: "var(--text-dim)" }}>·</span>
              <span style={{ color: "var(--text-secondary)" }}>{packDisplayName(selectedPack)}</span>
              <span style={{ color: "var(--text-dim)" }}>·</span>
              <span style={{ color: "var(--text-secondary)" }}>{selectedEffort}</span>
            </span>
          </div>
          <button
            type="button"
            className="ak-close-btn"
            disabled={running}
            onClick={onClose}
            aria-label="Close"
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {/* Description */}
        <div
          style={{
            padding: "8px 16px",
            fontSize: 11.5,
            color: "var(--text-secondary)",
            borderBottom: "1px solid var(--border-hairline)",
            lineHeight: 1.45,
          }}
        >
          Runs the same test pack back-to-back at different parallel session counts (e.g. 1×, 2×, 4×) to compare speed, pass rate, retries, and scaling.
        </div>

        {/* Control Bar */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
            padding: "10px 16px",
            borderBottom: "1px solid var(--border-hairline)",
            background: "var(--bg-inset)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            <span style={{ fontSize: 10.5, letterSpacing: "0.06em", textTransform: "uppercase", color: "var(--text-secondary)", marginRight: 4 }}>
              Concurrent Sessions
            </span>
            {SESSION_OPTIONS.map((n) => {
              const active = selectedSessions.includes(n);
              return (
                <button
                  key={n}
                  type="button"
                  disabled={running}
                  className={`pill-btn sm ${active ? "active" : ""}`}
                  onClick={() => toggleSession(n)}
                >
                  {n}×
                </button>
              );
            })}
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {rows.length > 0 && (
              <button type="button" className="pill-btn sm" onClick={handleCopyMarkdown}>
                {copied ? "Copied MD" : "Copy MD"}
              </button>
            )}
            {liveApi && !running && (
              <button
                type="button"
                className="pill-btn sm"
                onClick={handleRunSweep}
                style={{
                  background: "var(--emerald)",
                  color: "#06110B",
                  borderColor: "var(--emerald)",
                  fontWeight: 700,
                  padding: "4px 12px",
                }}
              >
                RUN SWEEP ({selectedSessions.join(" / ")})
              </button>
            )}
            {running && (
              <button
                type="button"
                className="pill-btn sm"
                onClick={handleStopSweep}
                style={{
                  borderColor: "#FF4D5E",
                  color: "#FF4D5E",
                  fontWeight: 600,
                  padding: "4px 12px",
                }}
              >
                STOP ({activeSession}× running…)
              </button>
            )}
          </div>
        </div>

        {/* KPI Strip */}
        {kpis && (
          <div className="rd-kpi-strip">
            <div className="rd-kpi-card">
              <span className="rd-kpi-lbl">BEST WALL TIME</span>
              <div className="rd-kpi-val">
                <span>{kpis.bestWall > 0 ? formatDurationMs(kpis.bestWall) : "—"}</span>
              </div>
            </div>
            <div className="rd-kpi-card">
              <span className="rd-kpi-lbl">BEST TIME / SOLVED</span>
              <div className="rd-kpi-val">
                <span>{kpis.bestPerSolved !== null ? `${kpis.bestPerSolved.toFixed(2)}s` : "n/a"}</span>
              </div>
            </div>
            <div className="rd-kpi-card">
              <span className="rd-kpi-lbl">SCALING SPEEDUP</span>
              <div className="rd-kpi-val">
                <span className={kpis.speedup && kpis.speedup > 1 ? "rd-delta good" : ""}>
                  {kpis.speedup !== null ? `${kpis.speedup.toFixed(2)}×` : "—"}
                </span>
              </div>
            </div>
            <div className="rd-kpi-card">
              <span className="rd-kpi-lbl">AVG 1ST-PASS</span>
              <div className="rd-kpi-val">
                <span>{kpis.avgFirstPass.toFixed(1)}%</span>
              </div>
            </div>
          </div>
        )}

        {error && (
          <div style={{ margin: "10px 16px 0", fontSize: 11.5, color: "#FF4D5E", padding: "8px 10px", background: "rgba(255,77,94,0.1)", border: "1px solid rgba(255,77,94,0.25)", borderRadius: 4 }}>
            {error}
          </div>
        )}

        {/* Results Table */}
        <div style={{ padding: "12px 16px 18px", overflowX: "auto", flex: 1 }}>
          {rows.length === 0 ? (
            <div
              style={{
                padding: "36px 20px",
                textAlign: "center",
                fontSize: 12,
                color: "var(--text-secondary)",
                background: "var(--bg-inset)",
                borderRadius: 6,
                border: "1px dashed var(--border-hairline)",
              }}
            >
              No recorded runs for <strong>{modelShort}</strong> on <strong>{packDisplayName(selectedPack)}</strong> yet.
              <div style={{ marginTop: 6, fontSize: 11, color: "var(--text-dim)" }}>
                Select the session counts above and click <strong>RUN SWEEP</strong> to benchmark them back-to-back.
              </div>
            </div>
          ) : (
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11.5, fontFamily: "var(--font-mono)" }}>
              <thead>
                <tr style={{ borderBottom: "1px solid var(--border-hairline)", color: "var(--text-secondary)", textAlign: "right", fontSize: 10.5, textTransform: "uppercase", letterSpacing: "0.05em" }}>
                  <th style={{ textAlign: "left", padding: "8px 10px" }}>Sessions</th>
                  <th style={{ padding: "8px 10px" }}>Score</th>
                  <th style={{ padding: "8px 10px" }}>Tasks</th>
                  <th style={{ padding: "8px 10px" }}>1st-Pass</th>
                  <th style={{ padding: "8px 10px" }}>Retries</th>
                  <th style={{ padding: "8px 10px" }}>Wall</th>
                  <th style={{ padding: "8px 10px" }}>s/Solved</th>
                  <th style={{ padding: "8px 10px" }}>Tokens</th>
                  <th style={{ padding: "8px 10px" }}>Cost</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const fpPct = ((r.first_pass_tasks / Math.max(1, r.task_count)) * 100).toFixed(1);
                  const sPerSolved = r.tasks_verified > 0 ? `${(r.wall_time_ms / 1000 / r.tasks_verified).toFixed(2)}s` : "n/a";
                  return (
                    <tr key={`${r.sessions}-${r.run_id}`} style={{ borderBottom: "1px solid var(--border-hairline)", textAlign: "right" }}>
                      <td style={{ textAlign: "left", padding: "9px 10px", fontWeight: 700, color: "var(--text-primary)" }}>
                        {r.sessions}×
                      </td>
                      <td style={{ padding: "9px 10px", color: "var(--emerald)", fontWeight: 600 }}>
                        {r.checks_passed}/{r.check_count}
                      </td>
                      <td style={{ padding: "9px 10px", color: "var(--text-primary)" }}>
                        {r.tasks_verified}/{r.task_count}
                      </td>
                      <td style={{ padding: "9px 10px", color: "var(--text-primary)" }}>
                        {r.first_pass_tasks} <span style={{ color: "var(--text-dim)" }}>({fpPct}%)</span>
                      </td>
                      <td style={{ padding: "9px 10px", color: "var(--text-secondary)" }}>{r.retries_used}</td>
                      <td style={{ padding: "9px 10px", color: "var(--text-primary)" }}>{formatDurationMs(r.wall_time_ms)}</td>
                      <td style={{ padding: "9px 10px", color: "var(--text-primary)" }}>{sPerSolved}</td>
                      <td style={{ padding: "9px 10px", color: "var(--text-secondary)" }}>{r.tokens_total.toLocaleString()}</td>
                      <td style={{ padding: "9px 10px", color: "var(--text-primary)" }}>{formatUsd(r.cost_usd)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
};
