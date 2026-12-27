import React from "react";
import { useHudStore, type PackId } from "../state/store";
import { isLightTheme } from "../utils/customThemes";
import { downloadMarkdownReport } from "../utils/exportReport";
import { ThemePicker } from "./ThemePicker";

const STAGES = ["live", "spawn", "run", "review", "done"] as const;
const PACK_TIERS: Array<{ id: PackId; label: string; tone: string; tip: string }> = [
  { id: "core-72", label: "Default", tone: "tier-default", tip: "Default (core-72): 18 stdlib systems & parsing tasks (72 checks)" },
  { id: "hard-72", label: "Hard", tone: "tier-hard", tip: "Hard (hard-72): 18 algorithms, compilers & systems tasks (72 checks)" },
  { id: "extreme-72", label: "Extra Hard", tone: "tier-extreme", tip: "Extra Hard (extreme-72): 18 frontier-breaking CS & systems tasks (72 checks)" },
  { id: "go-24", label: "Go", tone: "tier-default", tip: "Go: six native systems tasks (24 checks)" },
  { id: "typescript-24", label: "TypeScript", tone: "tier-default", tip: "TypeScript: six native agent/UI tasks (24 checks)" },
];

export const Header: React.FC<{
  onSelectPack?: (pack: PackId) => void;
  onRun?: () => void;
  onCancel?: () => void;
}> = ({ onSelectPack, onRun, onCancel }) => {
  const hudMode = useHudStore((s) => s.hudMode);
  const streamConnected = useHudStore((s) => s.streamConnected);
  const backendHealthy = useHudStore((s) => s.backendHealthy);
  const runState = useHudStore((s) => s.runState);
  const selectedPack = useHudStore((s) => s.selectedPack);
  const setSelectedPack = useHudStore((s) => s.setSelectedPack);
  const appConfig = useHudStore((s) => s.appConfig);
  const theme = useHudStore((s) => s.theme);
  const customThemes = useHudStore((s) => s.customThemes);
  const setCustomTestsOpen = useHudStore((s) => s.setCustomTestsOpen);
  const recordedAtUtc = useHudStore((s) => s.recordedAtUtc);
  const replayEffectiveRate = useHudStore((s) => s.replayEffectiveRate);
  const replaySpeed = useHudStore((s) => s.replaySpeed);
  const closeInspector = useHudStore((s) => s.closeInspector);
  const setRunLocallyOpen = useHudStore((s) => s.setRunLocallyOpen);
  const lowFx = useHudStore((s) => s.lowFx);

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
  const isRunning = hudMode === "live" && runState.run_id !== null && runState.status === "running";
  const isCancelled = runState.status === "cancelled" || runState.status === "failed";
  const packLocked = hudMode !== "live" || (runState.run_id !== null && runState.status === "running");
  const activePackId = (runState.config?.pack_id as PackId | undefined) || selectedPack;
  const selectedMeta = appConfig?.packs?.find((p) => p.pack_id === selectedPack);
  const runnerReady = selectedMeta?.runner_available !== false;
  const customPack = appConfig?.packs?.find((p) => p.pack_id === "custom");
  const customTaskCount = customPack?.task_count ?? 0;
  const customLabel =
    customTaskCount > 0 && customPack?.title?.trim() ? customPack.title.trim() : "Custom";
  const isCustomActive = activePackId === "custom";

  const isLight = isLightTheme(theme, customThemes);
  const logoSrc = isLight ? "/logos/exitzero-dark.svg" : "/logos/exitzero-light.svg";

  return (
    <header className="hud-header">
      <div className="brand-group">
        <div className="brand-logo" onClick={closeInspector} title="ExitZero — click to close inspector">
          <img
            src={logoSrc}
            alt="ExitZero"
            className="brand-logo-img"
            draggable={false}
          />
        </div>

        <div className={`mode-badge ${badgeClass}`} title={badgeSub}>
          <span className={`mode-bar ${pulsing ? "pulse" : ""}`} />
          <span className="mode-label">{badgeLabel}</span>
          <span className="mode-sep" />
          <span className="mode-sub">{badgeSub}</span>
        </div>

        <div className="tier-group" role="group" aria-label="Benchmark difficulty">
          {PACK_TIERS.filter((tier) => !["go-24", "typescript-24"].includes(tier.id) || appConfig?.packs?.some((p) => p.pack_id === tier.id)).map((tier) => {
            const active = activePackId === tier.id;
            return (
              <button
                key={tier.id}
                type="button"
                className={`tier-btn ${tier.tone} ${active ? "active" : ""}`}
                disabled={packLocked}
                title={appConfig?.packs?.find((p) => p.pack_id === tier.id)?.runner_unavailable_reason || tier.tip}
                onClick={() => {
                  setSelectedPack(tier.id);
                  onSelectPack?.(tier.id);
                }}
              >
                {tier.label}
              </button>
            );
          })}
          {hudMode === "live" && (
            <div className={`tier-custom-wrap ${isCustomActive ? "active" : ""}`}>
              <button
                type="button"
                className={`tier-btn tier-custom ${isCustomActive ? "active" : ""}`}
                disabled={packLocked}
                title={
                  customTaskCount > 0
                    ? `${customLabel} (${customTaskCount} ${customTaskCount === 1 ? "test" : "tests"}, ${customTaskCount * 4} checks) — click to select, or click again to manage`
                    : "Create & verify your own custom Python tests"
                }
                onClick={() => {
                  if (customTaskCount === 0 || isCustomActive) {
                    setCustomTestsOpen(true);
                  } else {
                    setSelectedPack("custom");
                    onSelectPack?.("custom");
                  }
                }}
              >
                <span className="tier-custom-name">{customLabel}</span>
                {customTaskCount > 0 && (
                  <span className="tier-custom-count">{customTaskCount}</span>
                )}
              </button>
              <button
                type="button"
                className="tier-custom-edit"
                disabled={packLocked}
                title={customTaskCount > 0 ? "Edit, add, delete, or rename custom tests" : "Add custom tests"}
                aria-label="Manage custom tests"
                onClick={() => setCustomTestsOpen(true)}
              >
                {customTaskCount > 0 ? "✎" : "+"}
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="header-right">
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

        {hudMode === "static-replay" ? (
          <button type="button" className="run-cta-btn" onClick={() => setRunLocallyOpen(true)}>
            <svg width="11" height="11" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
              <path d="M4 2.5v11l9.5-5.5L4 2.5z" />
            </svg>
            <span>RUN LOCALLY ↗</span>
          </button>
        ) : isRunning ? (
          <button
            type="button"
            className="run-cta-btn stop"
            onClick={onCancel}
            title="Cancel the active benchmark run"
          >
            <svg width="10" height="10" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
              <rect x="3" y="3" width="10" height="10" rx="1.5" />
            </svg>
            <span>STOP RUN</span>
          </button>
        ) : (
          <button
            type="button"
            className={`run-cta-btn ${!runState.run_id && backendHealthy && !lowFx ? "pulse-idle" : ""}`}
            onClick={onRun}
            disabled={!backendHealthy || !runnerReady}
            title={
              !runnerReady ? selectedMeta?.runner_unavailable_reason || "Native runner unavailable" : backendHealthy
                ? "Start a live 10-lane benchmark run with the selected model & pack"
                : "Backend offline — start the local server to run"
            }
          >
            <svg width="11" height="11" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
              <path d="M4 2.5v11l9.5-5.5L4 2.5z" />
            </svg>
            <span>{hudMode === "replay" ? "NEW RUN" : "RUN"}</span>
          </button>
        )}

        <ThemePicker />
      </div>
    </header>
  );
};
