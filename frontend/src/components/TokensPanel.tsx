import React from "react";
import { useHudStore } from "../state/store";
import { formatTokens } from "../utils/format";

export const TokensPanel: React.FC = () => {
  const recentCalls = useHudStore((s) => s.runState.recent_calls);
  const cost = useHudStore((s) => s.runState.cost);
  const openTaskInspector = useHudStore((s) => s.openTaskInspector);

  const cells = Array.from({ length: 64 }, (_, i) => recentCalls[i] || null);
  const avgLatMs =
    recentCalls.length > 0
      ? Math.round(recentCalls.reduce((acc, c) => acc + c.latency_ms, 0) / recentCalls.length)
      : 0;

  return (
    <section className="panel">
      <div className="panel-header">
        <span className="panel-title">api calls</span>
        <span className="panel-meta">{cost.llm_calls} CALLS</span>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(16, 1fr)",
          gap: 3,
          padding: 6,
          background: "var(--bg-inset)",
          border: "1px solid var(--border-hairline)",
          borderRadius: 4,
          marginBottom: 8,
        }}
      >
        {cells.map((call, idx) => {
          let bg = "var(--dot-empty)";
          if (call) {
            if (!call.ok) bg = "var(--red)";
            else if (call.purpose === "repair") bg = "var(--amber)";
            else bg = "var(--blue)";
          }
          const alpha = call ? Math.max(0.35, Math.min(1, call.output_tokens / 1800)) : 1;
          return (
            <div
              key={idx}
              onClick={() => call?.task_id && openTaskInspector(call.task_id, call.attempt || undefined)}
              title={
                call
                  ? `${call.call_id} · ${call.task_id || "review"} · ${call.output_tokens} out · $${call.cost_usd.toFixed(
                      5
                    )} · ${call.latency_ms}ms · observed stream t/s ${call.stream_timing?.observed_stream_tps?.toFixed(1) ?? "N/A"} (${call.stream_timing?.status ?? "unrecorded"})`
                  : "empty slot"
              }
              style={{
                height: 9,
                borderRadius: 2,
                background: bg,
                opacity: alpha,
                cursor: call?.task_id ? "pointer" : "default",
              }}
            />
          );
        })}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "4px 10px", fontSize: 11 }}>
        <div>
          <strong>{formatTokens(cost.tokens.total)}</strong>{" "}
          <span style={{ color: "var(--text-secondary)" }}>tokens</span>
        </div>
        <div>
          <strong>{cost.llm_calls}</strong>{" "}
          <span style={{ color: "var(--text-secondary)" }}>API calls</span>
        </div>
        <div>
          <strong style={{ color: "var(--emerald)" }}>{formatTokens(cost.tokens.cached_input)}</strong>{" "}
          <span style={{ color: "var(--text-secondary)" }}>cached</span>
        </div>
        <div>
          <strong>{(avgLatMs / 1000).toFixed(2)}s</strong>{" "}
          <span style={{ color: "var(--text-secondary)" }}>mean call</span>
        </div>
      </div>
    </section>
  );
};
