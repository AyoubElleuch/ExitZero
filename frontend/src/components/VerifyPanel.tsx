import React from "react";
import { selectHudKpis } from "../state/selectors";
import { useHudStore } from "../state/store";
import { formatDurationMs } from "../utils/format";

export const VerifyPanel: React.FC = () => {
  const runState = useHudStore((s) => s.runState);
  const openOverviewInspector = useHudStore((s) => s.openOverviewInspector);
  const kpis = selectHudKpis(runState);

  const slots = 20;
  const passedSlots = Math.round((kpis.checksPassed / Math.max(1, kpis.checkTotal)) * slots);
  const testingSlots = Math.min(slots - passedSlots, Math.ceil((kpis.checksTesting / Math.max(1, kpis.checkTotal)) * slots));
  const pendingSlots = Math.max(0, slots - passedSlots - testingSlots);
  const ascii = "#".repeat(passedSlots) + "+".repeat(testingSlots) + ".".repeat(pendingSlots);

  const wallMs = runState.wall_time_ms ?? runState.t_ms;
  const termPct = Math.round((kpis.tasksTerminal / Math.max(1, kpis.taskTotal)) * 100);

  return (
    <section className="panel" onClick={openOverviewInspector} style={{ cursor: "pointer" }} title="Click to inspect verification summary">
      <div className="panel-header">
        <span className="panel-title">verify</span>
        <span className="panel-meta">SUITE VERIFICATION</span>
      </div>

      <div style={{ fontSize: 12, letterSpacing: "0.1em", marginBottom: 8, color: "var(--emerald)" }}>
        <span>{ascii.slice(0, passedSlots)}</span>
        <span style={{ color: "var(--blue)" }}>{ascii.slice(passedSlots, passedSlots + testingSlots)}</span>
        <span style={{ color: "var(--dim-hex)" }}>{ascii.slice(passedSlots + testingSlots)}</span>
        <span style={{ color: "var(--text-dim)", marginLeft: 6 }}>→</span>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 6, fontSize: 10, marginBottom: 8 }}>
        <div>
          <strong style={{ color: "var(--emerald)" }}>{kpis.checksPassed}</strong>{" "}
          <span style={{ color: "var(--text-dim)" }}>passed</span>
        </div>
        <div>
          <strong style={{ color: "var(--amber)" }}>{kpis.retriesUsed}</strong>{" "}
          <span style={{ color: "var(--text-dim)" }}>retries</span>
        </div>
        <div>
          <strong style={{ color: "var(--text-primary)" }}>{runState.review.clean_room_ok}</strong>{" "}
          <span style={{ color: "var(--text-dim)" }}>clean-room</span>
        </div>
      </div>

      <div className="bar-track" style={{ height: 6, marginBottom: 6 }}>
        <div className="bar-fill" style={{ width: `${termPct}%`, background: "var(--blue)" }} />
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "var(--text-dim)" }}>
        <span>
          {formatDurationMs(wallMs)} elapsed · {kpis.tasksTerminal}/{kpis.taskTotal} terminal
        </span>
        <span>Σ task {formatDurationMs(runState.sum_task_durations_ms)}</span>
      </div>
    </section>
  );
};
