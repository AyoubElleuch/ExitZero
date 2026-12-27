import React from "react";
import { selectBaselineComparison, selectHudKpis } from "../state/selectors";
import { useHudStore } from "../state/store";
import { formatDurationMs } from "../utils/format";
import { HexGrid } from "./HexGrid";

export const AssemblePanel: React.FC<{ onLoadReplay?: (runId: string) => void }> = ({ onLoadReplay }) => {
  const runState = useHudStore((s) => s.runState);
  const runsList = useHudStore((s) => s.runsList);
  const replayClockMs = useHudStore((s) => s.replayClockMs);
  const selectedPack = useHudStore((s) => s.selectedPack);
  const appConfig = useHudStore((s) => s.appConfig);

  const kpis = selectHudKpis(runState);
  const activePackMeta = !runState.run_id ? appConfig?.packs?.find((p) => p.pack_id === selectedPack) : undefined;
  const displayCheckTotal =
    runState.check_count > 0 ? kpis.checkTotal : (activePackMeta?.check_count || kpis.checkTotal);
  const displayTaskTotal =
    runState.task_count > 0 ? kpis.taskTotal : (activePackMeta?.task_count || kpis.taskTotal);
  const cmp = selectBaselineComparison(runState, runsList, replayClockMs);

  return (
    <section className="panel">
      <div className="panel-header">
        <span className="panel-title">checks</span>
        <span className="panel-meta">
          {kpis.checksPassed}/{displayCheckTotal} PYTEST
        </span>
      </div>

      <HexGrid />

      <div className="kpi-triple">
        <div className="kpi-box">
          <div className="kpi-val" style={{ color: kpis.checksPassed > 0 ? "var(--emerald)" : "var(--text-primary)" }}>
            {kpis.checksPassed}
          </div>
          <div className="kpi-lbl">/{displayCheckTotal} PASSED</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-val">{kpis.tasksVerified}</div>
          <div className="kpi-lbl">/{displayTaskTotal} TASKS OK</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-val" style={{ color: kpis.activeLanes > 0 ? "var(--blue)" : "var(--text-secondary)" }}>
            {kpis.activeLanes}
          </div>
          <div className="kpi-lbl">/{kpis.laneTotal} ACTIVE</div>
        </div>
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: 10.5,
          color: "var(--text-secondary)",
          marginTop: "auto",
          paddingTop: 8,
          cursor: cmp.baselineRunId ? "pointer" : "default",
        }}
        onClick={() => cmp.baselineRunId && onLoadReplay?.(cmp.baselineRunId)}
        title={cmp.baselineRunId ? `Click to replay 1-lane baseline ${cmp.baselineRunId}` : cmp.labelA}
      >
        <span>
          <strong style={{ color: "var(--blue)" }}>{formatDurationMs(cmp.parallelMs)}</strong> wall
          {cmp.speedup ? ` · ${cmp.speedup.toFixed(1)}× vs 1-lane (${formatDurationMs(cmp.baselineMs)})` : ""}
        </span>
        <span>{kpis.firstPassPct}% first-pass</span>
      </div>
    </section>
  );
};
