import React from "react";
import { useHudStore } from "../state/store";

export const Ticker: React.FC = () => {
  const ticker = useHudStore((s) => s.runState.ticker);
  const openTaskInspector = useHudStore((s) => s.openTaskInspector);

  if (ticker.length === 0) {
    return (
      <div className="ticker-wrap" style={{ justifyContent: "space-between" }}>
        <span style={{ color: "var(--text-secondary)" }}>Ready — click RUN or type /run to start</span>
        <span style={{ color: "var(--text-dim)", fontSize: 10 }}>Click any lane or hex to inspect code</span>
      </div>
    );
  }

  const latest = ticker[ticker.length - 1];
  return (
    <div className="ticker-wrap" style={{ justifyContent: "space-between", gap: 12 }}>
      <span
        onClick={() => openTaskInspector(latest.task_id)}
        style={{
          cursor: "pointer",
          color: latest.ok ? "var(--emerald)" : "var(--red)",
          overflow: "hidden",
          textOverflow: "ellipsis",
          whiteSpace: "nowrap",
        }}
        title="Click to inspect latest verified task"
      >
        Latest: {latest.text}
      </span>
      <span style={{ color: "var(--text-dim)", fontSize: 10, flexShrink: 0 }}>
        Click any lane or hex to inspect code
      </span>
    </div>
  );
};
