import React from "react";
import { selectBaselineComparison, selectHudKpis } from "../state/selectors";
import { useHudStore } from "../state/store";
import { formatDurationMs } from "../utils/format";
import { HexGrid } from "./HexGrid";

export const AssemblePanel: React.FC<{ onLoadReplay?: (runId: string) => void }> = ({ onLoadReplay }) => {
  const runState = useHudStore((s) => s.runState);
  const runsList = useHudStore((s) => s.runsList);
  const replayClockMs = useHudStore((s) => s.replayClockMs);

  const kpis = selectHudKpis(runState);
  const cmp = selectBaselineComparison(runState, runsList, replayClockMs);
  const maxMs = Math.max(cmp.baselineMs, cmp.parallelMs, 1);

  return (
    <section className="panel">
      <div className="panel-header">
        <span className="panel-title">assemble</span>
        <span className="panel-meta">
          {kpis.checksPassed}/{kpis.checkTotal} PYTEST CHECKS
        </span>
      </div>

      <HexGrid />

      <div className="kpi-triple">
        <div className="kpi-box">
          <div className="kpi-val" style={{ color: kpis.checksPassed > 0 ? "var(--emerald)" : "var(--text-primary)" }}>
            {kpis.checksPassed}
          </div>
          <div className="kpi-lbl">/{kpis.checkTotal} VERIFIED</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-val">{kpis.tasksVerified}</div>
          <div className="kpi-lbl">/{kpis.taskTotal} SPECS OK</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-val" style={{ color: kpis.activeLanes > 0 ? "var(--blue)" : "var(--text-secondary)" }}>
            {kpis.activeLanes}
          </div>
          <div className="kpi-lbl">/{kpis.laneTotal} RUNNING</div>
        </div>
      </div>

      <div style={{ marginTop: 8 }}>
        <div
          className="bar-row"
          style={{ gridTemplateColumns: "1fr 78px 46px", cursor: cmp.baselineRunId ? "pointer" : "default" }}
          onClick={() => cmp.baselineRunId && onLoadReplay?.(cmp.baselineRunId)}
          title={cmp.baselineRunId ? `Click to replay 1-lane baseline ${cmp.baselineRunId}` : cmp.labelA}
        >
          <span style={{ color: "var(--text-dim)", fontSize: 9, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {cmp.labelA}
          </span>
          <div className="bar-track">
            <div className="bar-fill" style={{ width: `${Math.min(100, (cmp.baselineMs / maxMs) * 100)}%`, background: "#505B6D" }} />
          </div>
          <span style={{ textAlign: "right", fontSize: 9, color: "var(--text-secondary)" }}>
            {formatDurationMs(cmp.baselineMs)}
          </span>
        </div>

        <div className="bar-row" style={{ gridTemplateColumns: "1fr 78px 46px", marginBottom: 4 }}>
          <span style={{ color: "var(--blue)", fontSize: 9 }}>
            10-lane parallel {cmp.speedup ? `(${cmp.speedup.toFixed(2)}×)` : ""}
          </span>
          <div className="bar-track">
            <div className="bar-fill" style={{ width: `${Math.min(100, (cmp.parallelMs / maxMs) * 100)}%`, background: "var(--blue)" }} />
          </div>
          <span style={{ textAlign: "right", fontSize: 9, color: "var(--text-primary)" }}>
            {formatDurationMs(cmp.parallelMs)}
          </span>
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "var(--text-dim)" }}>
          <span>FIRST-PASS {kpis.firstPassPct}%</span>
          <span>CACHE HIT {kpis.cacheHitPct}%</span>
        </div>
      </div>
    </section>
  );
};
