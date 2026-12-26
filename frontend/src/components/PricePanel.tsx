import React from "react";
import { useHudStore } from "../state/store";
import { formatTokens } from "../utils/format";

function logWidth(val: number | null | undefined): number {
  if (!val || val <= 0) return 0;
  const norm = Math.log10(val * 1000 + 1) / Math.log10(20000 + 1);
  return Math.max(8, Math.min(100, norm * 100));
}

export const PricePanel: React.FC = () => {
  const appConfig = useHudStore((s) => s.appConfig);
  const catalogModels = useHudStore((s) => s.catalogModels);
  const runState = useHudStore((s) => s.runState);
  const selectedModel = useHudStore((s) => s.selectedModel);

  const activeModel = runState.config?.models.executor || selectedModel;
  const pricing =
    catalogModels.find((m) => m.id === activeModel)?.pricing ??
    appConfig?.models[activeModel]?.pricing;

  const inP = pricing?.input_per_m ?? null;
  const outP = pricing?.output_per_m ?? null;
  const cacheP = pricing?.cache_read_per_m ?? null;
  const discountPct =
    inP && cacheP !== null && inP > 0 ? Math.round((1 - cacheP / inP) * 100) : null;

  const tok = runState.cost.tokens;
  const totalTok = Math.max(1, tok.total);
  const uncachedIn = Math.max(0, tok.input - tok.cached_input);
  const cacheHitPct = tok.input > 0 ? Math.round((tok.cached_input / tok.input) * 100) : 0;

  return (
    <section className="panel">
      <div className="panel-header">
        <span className="panel-title">price</span>
        <span className="panel-meta">PER 1M TOKENS</span>
      </div>

      <div className="bar-row">
        <span style={{ color: "var(--text-secondary)" }}>input</span>
        <div className="bar-track">
          <div className="bar-fill" style={{ width: `${logWidth(inP)}%`, background: "var(--blue)" }} />
        </div>
        <span style={{ textAlign: "right" }}>{inP !== null ? `$${inP}` : "n/a"}</span>
      </div>

      <div className="bar-row">
        <span style={{ color: "var(--text-secondary)" }}>output</span>
        <div className="bar-track">
          <div className="bar-fill" style={{ width: `${logWidth(outP)}%`, background: "#94A3B8" }} />
        </div>
        <span style={{ textAlign: "right" }}>{outP !== null ? `$${outP}` : "n/a"}</span>
      </div>

      <div className="bar-row">
        <span style={{ color: "var(--text-secondary)" }}>cached in</span>
        <div className="bar-track">
          <div className="bar-fill" style={{ width: `${logWidth(cacheP)}%`, background: "var(--emerald)" }} />
        </div>
        <span style={{ textAlign: "right", color: cacheP !== null ? "var(--emerald)" : "var(--text-dim)" }}>
          {cacheP !== null ? `$${cacheP}` : "n/a"}
        </span>
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "var(--text-dim)", marginBottom: 6 }}>
        <span>cache ttl: auto (provider-managed)</span>
        <span>{discountPct !== null ? `-${discountPct}% cached` : pricing?.source || "snapshot"}</span>
      </div>

      <div className="bar-track" style={{ height: 8, marginBottom: 4 }}>
        <div style={{ width: `${(uncachedIn / totalTok) * 100}%`, background: "var(--blue)" }} />
        <div style={{ width: `${(tok.cached_input / totalTok) * 100}%`, background: "var(--emerald)" }} />
        <div style={{ width: `${(tok.output / totalTok) * 100}%`, background: "#CBD5E1" }} />
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "var(--text-dim)" }}>
        <span>{formatTokens(tok.total)} tokens used</span>
        <span>{cacheHitPct}% cache hit</span>
      </div>
    </section>
  );
};
