import React, { useState } from "react";
import { useHudStore } from "../state/store";

export const SurfacesPanel: React.FC<{ onRefresh?: () => Promise<void> }> = ({ onRefresh }) => {
  const providersStatus = useHudStore((s) => s.providersStatus);
  const hudMode = useHudStore((s) => s.hudMode);
  const [checking, setChecking] = useState(false);

  const handleRefresh = async () => {
    if (!onRefresh || checking) return;
    setChecking(true);
    try {
      await onRefresh();
    } finally {
      setChecking(false);
    }
  };

  const surfaces = providersStatus?.surfaces || [
    {
      id: "mode",
      label: hudMode === "static-replay" ? "static bundle" : "backend",
      status: hudMode === "static-replay" ? ("ok" as const) : ("degraded" as const),
      detail: hudMode === "static-replay" ? "zero-backend replay" : "checking…",
      latency_ms: null,
    },
  ];

  return (
    <section className="panel">
      <div className="panel-header">
        <span className="panel-title">surfaces</span>
        {hudMode === "live" && onRefresh ? (
          <button type="button" className="pill-btn sm" onClick={handleRefresh} disabled={checking}>
            {checking ? "checking…" : "re-probe"}
          </button>
        ) : (
          <span className="panel-meta">runtime</span>
        )}
      </div>

      <div style={{ flex: 1, overflowY: "auto" }}>
        {!providersStatus && hudMode === "live" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            {[62, 54, 58, 48].map((pct, i) => (
              <div key={i} className="ez-skel-row">
                <div className="ez-skel" style={{ width: `${pct}%`, height: 10 }} />
                <div className="ez-skel" style={{ width: 42, height: 9 }} />
              </div>
            ))}
          </div>
        ) : (
          surfaces.map((sf) => {
            const shortDetail =
              sf.latency_ms !== null && sf.latency_ms > 0
                ? `${sf.latency_ms}ms`
                : sf.status === "ok"
                  ? sf.detail.split("·")[0].split("(")[0].trim()
                  : sf.status;
            return (
              <div key={sf.id} className="surface-row" title={sf.detail}>
                <span style={{ display: "inline-flex", alignItems: "center", color: "var(--text-primary)" }}>
                  <span className={`status-dot ${sf.status}`} />
                  {sf.label}
                </span>
                <span style={{ color: "var(--text-dim)", fontSize: 9, maxWidth: 130, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {shortDetail}
                </span>
              </div>
            );
          })
        )}
      </div>
    </section>
  );
};
