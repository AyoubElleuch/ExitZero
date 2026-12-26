import React, { useEffect, useRef } from "react";
import { useHudStore } from "../state/store";

export const RunLogPanel: React.FC = () => {
  const log = useHudStore((s) => s.runState.log);
  const openTaskInspector = useHudStore((s) => s.openTaskInspector);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [log.length]);

  return (
    <section className="bottom-panel">
      <div className="panel-header">
        <span className="panel-title">run log</span>
        <span className="panel-meta">{log.length} events</span>
      </div>
      <div ref={scrollRef} className="run-log-scroll">
        {log.length === 0 ? (
          <div style={{ color: "var(--text-dim)" }}>awaiting run dispatch… type /run or load a recorded replay</div>
        ) : (
          log.map((entry) => (
            <div
              key={entry.seq}
              className={`log-line ${entry.level} ${entry.task_id ? "clickable" : ""}`}
              onClick={() => entry.task_id && openTaskInspector(entry.task_id)}
              title={entry.task_id ? `Click to inspect ${entry.task_id}` : undefined}
            >
              <span className="log-time">[{(entry.t_ms / 1000).toFixed(2)}s]</span>
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{entry.text}</span>
            </div>
          ))
        )}
      </div>
    </section>
  );
};
