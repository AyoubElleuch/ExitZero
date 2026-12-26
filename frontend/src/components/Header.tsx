import React from "react";
import { useHudStore } from "../state/store";
import { downloadMarkdownReport } from "../utils/exportReport";
import { formatContext } from "../utils/format";

const STAGES = ["live", "spawn", "run", "review", "done"] as const;

export const Header: React.FC = () => {
  const hudMode = useHudStore((s) => s.hudMode);
  const streamConnected = useHudStore((s) => s.streamConnected);
  const backendHealthy = useHudStore((s) => s.backendHealthy);
  const pythonVersion = useHudStore((s) => s.pythonVersion);
  const runState = useHudStore((s) => s.runState);
  const appConfig = useHudStore((s) => s.appConfig);
  const catalogModels = useHudStore((s) => s.catalogModels);
  const selectedModel = useHudStore((s) => s.selectedModel);
  const recordedAtUtc = useHudStore((s) => s.recordedAtUtc);
  const replayEffectiveRate = useHudStore((s) => s.replayEffectiveRate);
  const replaySpeed = useHudStore((s) => s.replaySpeed);
  const lowFx = useHudStore((s) => s.lowFx);
  const closeInspector = useHudStore((s) => s.closeInspector);
  const toggleLowFx = useHudStore((s) => s.toggleLowFx);
  const setRunLocallyOpen = useHudStore((s) => s.setRunLocallyOpen);

  const activeModelId = runState.config?.models.executor || selectedModel;
  const ctxVal =
    catalogModels.find((m) => m.id === activeModelId)?.context_length ??
    appConfig?.models[activeModelId]?.context_length;
  const ctxLabel = formatContext(ctxVal);

  // Honest ModeBadge computation
  let badgeClass = "ready";
  let badgeLabel = "READY";
  let badgeSub = "localhost:8741 · backend online";
  let pulsing = false;

  if (hudMode === "static-replay") {
    badgeClass = "replay";
    badgeLabel = "STATIC REPLAY";
    badgeSub = `browser playback · ${recordedAtUtc ? recordedAtUtc.slice(0, 10) : "recorded"} · no backend`;
  } else if (hudMode === "replay") {
    badgeClass = "replay";
    badgeLabel = "REPLAY";
    const spd = replaySpeed === "fit45" ? `FIT 45s → ${replayEffectiveRate.toFixed(2)}×` : `${replaySpeed}×`;
    badgeSub = `recorded ${recordedAtUtc ? recordedAtUtc.slice(0, 16).replace("T", " ") + "Z" : ""} · ${spd}`;
  } else if (runState.run_id && runState.status === "running") {
    if (streamConnected) {
      badgeClass = "live";
      badgeLabel = "LIVE";
      badgeSub = `localhost:8741 · run ${runState.run_id}`;
      pulsing = true;
    } else {
      badgeClass = "disconnected";
      badgeLabel = "DISCONNECTED";
      badgeSub = `reconnecting… last seq ${runState.last_seq}`;
      pulsing = true;
    }
  } else if (!backendHealthy) {
    badgeClass = "disconnected";
    badgeLabel = "OFFLINE";
    badgeSub = "backend unreachable";
  }

  const currentStage = runState.stage;
  const stageIdx = STAGES.indexOf(currentStage as (typeof STAGES)[number]);
  const isCancelled = runState.status === "cancelled" || runState.status === "failed";

  return (
    <header className="hud-header">
      <div className="brand-group">
        <div className="brand-logo" onClick={closeInspector} title="ExitZero — click to close inspector">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
            <polygon
              points="12,2 21,7 21,17 12,22 3,17 3,7"
              stroke="#2E7CF6"
              strokeWidth="2"
              fill="rgba(46,124,246,0.16)"
            />
            <polygon points="12,7 16,9.5 16,14.5 12,17 8,14.5 8,9.5" fill="#26D07C" />
          </svg>
          <span className="brand-logo-text">EZ | ExitZero</span>
        </div>

        <div className="brand-title-block">
          <div className="brand-title">ExitZero dispatch</div>
          <div className="brand-subtitle">ONE ORCHESTRATOR · TEN LANES · PROVEN BY PYTEST</div>
        </div>

        <div className={`mode-badge ${badgeClass}`} title={badgeSub}>
          <span className={`mode-dot ${pulsing ? "pulse" : ""}`} />
          <span>{badgeLabel}</span>
          <span style={{ fontWeight: 400, opacity: 0.78, fontSize: 9, letterSpacing: "0.04em" }}>
            {badgeSub}
          </span>
        </div>
      </div>

      <div className="header-right">
        <div className="header-chip" title={`Active executor: ${activeModelId}`}>
          CTX <strong>{ctxLabel}</strong>
        </div>
        <div className="header-chip" title="Green = JUnit passed · clean-room re-verified">
          VERIFY <strong>pytest</strong> · py {pythonVersion}
        </div>

        <div className="stage-pill" aria-label="Run stage">
          {STAGES.map((st, idx) => {
            let cls = "stage-step";
            if (isCancelled && idx === STAGES.length - 1) {
              cls += " cancelled";
            } else if (currentStage === st || (st === "done" && runState.status === "completed")) {
              cls += " active";
            } else if (stageIdx > idx) {
              cls += " done";
            }
            const label = isCancelled && idx === STAGES.length - 1 ? runState.status : st;
            return (
              <React.Fragment key={st}>
                <span className={cls}>{label}</span>
                {idx < STAGES.length - 1 && <span className="stage-arrow">→</span>}
              </React.Fragment>
            );
          })}
        </div>

        {runState.run_id && (
          <button
            className="pill-btn"
            onClick={() => downloadMarkdownReport(runState)}
            title="Download clean Markdown summary report (.md)"
          >
            ↓ REPORT
          </button>
        )}

        <button className={`pill-btn ${lowFx ? "active" : ""}`} onClick={toggleLowFx} title="Reduce wire particles for recording">
          {lowFx ? "LOW FX" : "FX"}
        </button>

        {hudMode === "static-replay" && (
          <button className="pill-btn active" onClick={() => setRunLocallyOpen(true)}>
            RUN LOCALLY ↗
          </button>
        )}
      </div>
    </header>
  );
};
