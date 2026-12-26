import React, { useEffect, useState } from "react";
import { LiveApiSource } from "../transport/LiveApiSource";
import { applyEvent, initialState } from "../state/reducer";
import type { RunState } from "../state/types";
import type { AppConfig, RunListItem } from "../transport/types";

const api = new LiveApiSource();

export const DebugPage: React.FC = () => {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [runState, setRunState] = useState<RunState>(() => initialState());
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getConfig().then(setConfig).catch((e) => setError(String(e)));
    api.listRuns().then(setRuns).catch((e) => setError(String(e)));
  }, []);

  const attachRun = (runId: string) => {
    setError(null);
    setRunState(initialState());
    api.subscribeRun(runId, 0, {
      onConnected: () => setConnected(true),
      onDisconnected: () => setConnected(false),
      onTerminal: () => setConnected(false),
      onEvent: (ev) => setRunState((prev) => applyEvent(prev, ev)),
    });
  };

  const startLive = async () => {
    if (!config) return;
    setError(null);
    try {
      const res = await api.startRun({
        pack_id: "core-72",
        model: config.default_executor_model,
        effort: "low",
        max_output_tokens: 4096,
        budget_usd: 1.0,
        concurrency_cap: 10,
        llm_review: false,
        cache_ttl: "5m",
        prompt_options: { spec: true, sig: true, trace: true },
      });
      attachRun(res.run_id);
    } catch (e) {
      setError(String(e));
    }
  };

  const passed = runState.checks.filter((c) => c.status === "passed").length;

  return (
    <div style={{ padding: 24, fontFamily: "monospace", background: "#0A0C10", color: "#E2E8F0", minHeight: "100vh" }}>
      <h2 style={{ margin: "0 0 12px" }}>ExitZero /debug diagnostics</h2>
      <div style={{ display: "flex", gap: 12, marginBottom: 16 }}>
        <button onClick={startLive}>Start Live Run ({config?.default_executor_model ?? "..."})</button>
        <a href="/" style={{ color: "#2E7CF6" }}>Back to HUD</a>
        <span>WS: {connected ? "CONNECTED" : "IDLE"}</span>
        <span>Stage: {runState.stage}</span>
        <span>Checks: {passed}/72</span>
        <span>Cost: ${runState.cost.cost_usd_total.toFixed(5)}</span>
      </div>
      {error && <div style={{ color: "#FF4D5E", marginBottom: 12 }}>{error}</div>}
      <div style={{ display: "grid", gridTemplateColumns: "320px 1fr", gap: 16 }}>
        <div>
          <h4>Recorded Runs ({runs.length})</h4>
          {runs.map((r) => (
            <div key={r.run_id} style={{ marginBottom: 6 }}>
              <button onClick={() => attachRun(r.run_id)} style={{ width: "100%", textAlign: "left" }}>
                {r.run_id} · {r.checks_passed}/72 · ${r.cost_usd.toFixed(4)}
              </button>
            </div>
          ))}
        </div>
        <div>
          <h4>Event Log ({runState.log.length})</h4>
          <pre style={{ maxHeight: 460, overflow: "auto", background: "#0F131A", padding: 12, fontSize: 12 }}>
            {runState.log.map((l) => `[${(l.t_ms / 1000).toFixed(2)}s] ${l.text}`).join("\n")}
          </pre>
        </div>
      </div>
    </div>
  );
};
