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
          <button className="pill-btn" style={{ padding: "1px 6px", fontSize: 9 }} onClick={handleRefresh} disabled={checking}>
            {checking ? "checking…" : "re-probe"}
          </button>
        ) : (
          <span className="panel-meta">runtime</span>
        )}
      </div>

      <div style={{ flex: 1, overflowY: "auto" }}>
        {surfaces.map((sf) => (
          <div key={sf.id} className="surface-row" title={sf.detail}>
            <span style={{ display: "inline-flex", alignItems: "center", color: "var(--text-primary)" }}>
              <span className={`status-dot ${sf.status}`} />
              {sf.label}
            </span>
            <span style={{ color: "var(--text-dim)", fontSize: 9, maxWidth: 150, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {sf.latency_ms !== null && sf.latency_ms > 0 ? `${sf.latency_ms}ms · ` : ""}
              {sf.detail}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
};
