import React from "react";
import { selectHudKpis } from "../state/selectors";
import { useHudStore } from "../state/store";
import { formatDurationMs } from "../utils/format";

export const VerifyPanel: React.FC = () => {
  const runState = useHudStore((s) => s.runState);
  const openOverviewInspector = useHudStore((s) => s.openOverviewInspector);
  const kpis = selectHudKpis(runState);

  const wallMs = runState.wall_time_ms ?? runState.t_ms;
  const termPct = Math.round((kpis.tasksTerminal / Math.max(1, kpis.taskTotal)) * 100);

  return (
    <section className="panel" onClick={openOverviewInspector} style={{ cursor: "pointer" }} title="Click to inspect verification summary">
      <div className="panel-header">
        <span className="panel-title">verify</span>
        <span className="panel-meta">{termPct}% COMPLETE</span>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 6, fontSize: 12, marginBottom: 10, marginTop: 2 }}>
        <div>
          <strong style={{ color: "var(--emerald)" }}>{kpis.checksPassed}</strong>{" "}
          <span style={{ color: "var(--text-secondary)", fontSize: 10 }}>passed</span>
        </div>
        <div>
          <strong style={{ color: "var(--amber)" }}>{kpis.retriesUsed}</strong>{" "}
          <span style={{ color: "var(--text-secondary)", fontSize: 10 }}>retries</span>
        </div>
        <div>
          <strong style={{ color: "var(--text-primary)" }}>{runState.review.clean_room_ok}</strong>{" "}
          <span style={{ color: "var(--text-secondary)", fontSize: 10 }}>clean-room</span>
        </div>
      </div>

      <div className="bar-track" style={{ height: 6, marginBottom: 8 }}>
        <div className="bar-fill" style={{ width: `${termPct}%`, background: termPct === 100 ? "var(--emerald)" : "var(--blue)" }} />
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--text-secondary)" }}>
        <span>{formatDurationMs(wallMs)} elapsed</span>
        <span>{kpis.tasksTerminal}/{kpis.taskTotal} tasks finished</span>
      </div>
    </section>
  );
};
