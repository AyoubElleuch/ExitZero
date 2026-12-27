import React, { useEffect, useMemo, useRef } from "react";
import { useHudStore } from "../state/store";
import type { EffortLevel } from "../transport/types";
import { formatContext } from "../utils/format";
import { ModelPicker } from "./ModelPicker";

const EFFORT_SHORT: Record<EffortLevel, string> = {
  low: "low",
  medium: "med",
  high: "high",
  max: "max",
};

const EFFORT_TITLE: Record<EffortLevel, string> = {
  low: "Low reasoning effort (fastest)",
  medium: "Medium reasoning effort (balanced)",
  high: "High reasoning effort (deeper thinking)",
  max: "Max reasoning effort (full overdrive)",
};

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
  const lowFx = useHudStore((s) => s.lowFx);

  const setSelectedModel = useHudStore((s) => s.setSelectedModel);
  const setSelectedEffort = useHudStore((s) => s.setSelectedEffort);
  const setMaxOutputTokens = useHudStore((s) => s.setMaxOutputTokens);
  const setPromptSig = useHudStore((s) => s.setPromptSig);
  const setPromptTrace = useHudStore((s) => s.setPromptTrace);

  const railRef = useRef<HTMLDivElement | null>(null);

  const locked = hudMode !== "live" || (runState.run_id !== null && runState.status === "running");
  const catalogItem = useMemo(
    () =>
      catalogModels.find((m) => m.id === selectedModel) ||
      catalogModels.find((m) => m.id === selectedModel.split(":")[0]),
    [catalogModels, selectedModel]
  );

  const activeCtx =
    catalogItem?.context_length ?? appConfig?.models[selectedModel]?.context_length;

  // Dynamic reasoning levels straight from API metadata
  const availableEfforts: EffortLevel[] = useMemo(() => {
    if (catalogItem && Array.isArray(catalogItem.efforts)) {
      return catalogItem.efforts;
    }
    return ["low", "high", "max"];
  }, [catalogItem]);

  // Auto-snap if the newly selected model doesn't support the current effort level
  useEffect(() => {
    if (availableEfforts.length === 0) return;
    if (!availableEfforts.includes(selectedEffort)) {
      if (selectedEffort === "medium" && availableEfforts.includes("high")) {
        setSelectedEffort("high");
      } else {
        setSelectedEffort(availableEfforts[0]);
      }
    }
  }, [availableEfforts, selectedEffort, setSelectedEffort]);

  const activeIndex = Math.max(0, availableEfforts.indexOf(selectedEffort));

  const pickFromClientX = (clientX: number) => {
    const el = railRef.current;
    if (!el || availableEfforts.length === 0 || locked) return;
    const rect = el.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(0.9999, (clientX - rect.left) / rect.width));
    const idx = Math.floor(ratio * availableEfforts.length);
    const next = availableEfforts[idx];
    if (next && next !== selectedEffort) {
      setSelectedEffort(next);
    }
  };

  const onRailPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (locked || availableEfforts.length === 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    pickFromClientX(e.clientX);
  };

  const onRailPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    pickFromClientX(e.clientX);
  };

  return (
    <section className="panel">
      <div className="panel-header">
        <span className="panel-title">model</span>
        <span className="panel-meta">CTX {formatContext(activeCtx)}</span>
      </div>

      <ModelPicker value={selectedModel} disabled={locked} onChange={setSelectedModel} />

      <div style={{ marginTop: 7 }}>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 5 }}>
          <span>MAX OUTPUT TOKENS</span>
          <span style={{ color: "var(--text-primary)" }}>{maxOutputTokens}</span>
        </div>
        <input
          type="range"
          className="ez-slider"
          min={1024}
          max={16384}
          step={512}
          value={maxOutputTokens}
          disabled={locked}
          onChange={(e) => setMaxOutputTokens(Number(e.target.value))}
          style={{ width: "100%" }}
        />
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 9, gap: 6 }}>
        <div className="pill-row">
          <button
            type="button"
            className={`pill-btn sm ${promptSig ? "active" : ""}`}
            disabled={locked}
            onClick={() => setPromptSig(!promptSig)}
            title="Include typed signature block in prompt"
          >
            sig
          </button>
          <button
            type="button"
            className={`pill-btn sm ${promptTrace ? "active" : ""}`}
            disabled={locked}
            onClick={() => setPromptTrace(!promptTrace)}
            title="Include pytest traceback excerpt on repair"
          >
            trace
          </button>
        </div>

        {appConfig?.custom_only ? (
          <div className="effort-none-pill" title="Custom API effort is not enforced by ExitZero; this is operator-declared runtime metadata.">
            runtime · {catalogItem?.configured_runtime_effort || "unknown"}
          </div>
        ) : availableEfforts.length === 0 ? (
          <div
            className="effort-none-pill"
            title="This model does not advertise a reasoning parameter in the API"
          >
            standard · no reasoning
          </div>
        ) : (
          <div
            ref={railRef}
            className={`effort-rail tier-${selectedEffort} ${locked ? "locked" : ""} ${lowFx ? "low-fx" : ""}`}
            style={{ "--effort-count": availableEfforts.length } as React.CSSProperties}
            onPointerDown={onRailPointerDown}
            onPointerMove={onRailPointerMove}
            role="radiogroup"
            aria-label="Reasoning effort"
            title="Click or drag to slide reasoning effort"
          >
            <div
              className={`effort-thumb tier-${selectedEffort}`}
              style={{
                width: `calc((100% - 4px) / ${availableEfforts.length})`,
                transform: `translateX(${activeIndex * 100}%)`,
              }}
              aria-hidden="true"
            />
            {availableEfforts.map((eff) => {
              const isSelected = selectedEffort === eff;
              return (
                <button
                  key={eff}
                  type="button"
                  role="radio"
                  aria-checked={isSelected}
                  className={`effort-step ${isSelected ? "active" : ""} ${eff === "max" ? "is-max" : ""}`}
                  disabled={locked}
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedEffort(eff);
                  }}
                  title={EFFORT_TITLE[eff]}
                >
                  <span>{EFFORT_SHORT[eff]}</span>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
};
