import React from "react";
import { useHudStore } from "../state/store";
import { formatContext } from "../utils/format";
import { ModelPicker } from "./ModelPicker";

export const ModelPanel: React.FC = () => {
  const appConfig = useHudStore((s) => s.appConfig);
  const catalogModels = useHudStore((s) => s.catalogModels);
  const runState = useHudStore((s) => s.runState);
  const hudMode = useHudStore((s) => s.hudMode);
  const selectedModel = useHudStore((s) => s.selectedModel);
  const selectedEffort = useHudStore((s) => s.selectedEffort);
  const maxOutputTokens = useHudStore((s) => s.maxOutputTokens);
  const promptSig = useHudStore((s) => s.promptSig);
  const promptTrace = useHudStore((s) => s.promptTrace);

  const setSelectedModel = useHudStore((s) => s.setSelectedModel);
  const setSelectedEffort = useHudStore((s) => s.setSelectedEffort);
  const setMaxOutputTokens = useHudStore((s) => s.setMaxOutputTokens);
  const setPromptSig = useHudStore((s) => s.setPromptSig);
  const setPromptTrace = useHudStore((s) => s.setPromptTrace);

  const locked = hudMode !== "live" || (runState.run_id !== null && runState.status === "running");
  const activeCtx =
    catalogModels.find((m) => m.id === selectedModel)?.context_length ??
    appConfig?.models[selectedModel]?.context_length;

  return (
    <section className="panel">
      <div className="panel-header">
        <span className="panel-title">model</span>
        <span className="panel-meta">CTX {formatContext(activeCtx)}</span>
      </div>

      <ModelPicker value={selectedModel} disabled={locked} onChange={setSelectedModel} />

      <div style={{ marginTop: 7 }}>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "var(--text-dim)", marginBottom: 3 }}>
          <span>MAX OUTPUT TOKENS</span>
          <span style={{ color: "var(--text-primary)" }}>{maxOutputTokens}</span>
        </div>
        <input
          type="range"
          min={1024}
          max={16384}
          step={512}
          value={maxOutputTokens}
          disabled={locked}
          onChange={(e) => setMaxOutputTokens(Number(e.target.value))}
          style={{ width: "100%", accentColor: "#2E7CF6", margin: 0 }}
        />
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 7, gap: 6 }}>
        <div className="pill-row">
          <button className="pill-btn active" disabled title="Spec contract is always required">
            spec
          </button>
          <button
            className={`pill-btn ${promptSig ? "active" : ""}`}
            disabled={locked}
            onClick={() => setPromptSig(!promptSig)}
            title="Include typed signature block in prompt"
          >
            sig
          </button>
          <button
            className={`pill-btn ${promptTrace ? "active" : ""}`}
            disabled={locked}
            onClick={() => setPromptTrace(!promptTrace)}
            title="Include pytest traceback excerpt on repair"
          >
            trace
          </button>
        </div>

        <div className="pill-row">
          {(["low", "high", "max"] as const).map((eff) => (
            <button
              key={eff}
              className={`pill-btn ${selectedEffort === eff ? "active" : ""}`}
              disabled={locked}
              onClick={() => setSelectedEffort(eff)}
              style={{ padding: "2px 6px" }}
              title={eff === "max" ? "High reasoning budget (slower)" : `reasoning_effort=${eff}`}
            >
              {eff}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
};
