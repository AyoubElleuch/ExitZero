import React from "react";
import { useHudStore } from "../state/store";

export const Ticker: React.FC = () => {
  const ticker = useHudStore((s) => s.runState.ticker);
  const openTaskInspector = useHudStore((s) => s.openTaskInspector);

  if (ticker.length === 0) {
    return (
      <div className="ticker-wrap">
        <span style={{ color: "var(--text-dim)" }}>awaiting first verified check…</span>
      </div>
    );
  }

  const doubled = [...ticker, ...ticker];
  return (
    <div className="ticker-wrap">
      <div className="ticker-track">
        {doubled.map((item, idx) => (
          <span
            key={`${item.seq}-${idx}`}
            onClick={() => openTaskInspector(item.task_id)}
            style={{
              cursor: "pointer",
              color: item.ok ? "var(--emerald)" : "var(--red)",
            }}
          >
            {item.text}
          </span>
        ))}
      </div>
    </div>
  );
};
