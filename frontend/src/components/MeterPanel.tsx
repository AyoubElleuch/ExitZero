import React from "react";
import { selectHudKpis } from "../state/selectors";
import { useHudStore, type MeterTab } from "../state/store";
import { formatDurationMs, formatTokens, formatUsd } from "../utils/format";

const TABS: MeterTab[] = ["COST", "CHECKS", "WALL", "TOKENS"];

export const MeterPanel: React.FC = () => {
  const runState = useHudStore((s) => s.runState);
  const meterTab = useHudStore((s) => s.meterTab);
  const setMeterTab = useHudStore((s) => s.setMeterTab);
  const replayClockMs = useHudStore((s) => s.replayClockMs);

  const kpis = selectHudKpis(runState);
  const approx = runState.cost.exact_cost_ratio < 1 && runState.cost.llm_calls > 0;
  const budget = runState.cost.budget_usd || 1.0;
  const budgetPct = Math.min(100, (runState.cost.cost_usd_total / Math.max(0.0001, budget)) * 100);
  const budgetColor = budgetPct >= 100 ? "var(--red)" : budgetPct >= 80 ? "var(--amber)" : "var(--emerald)";

  let heroVal = formatUsd(runState.cost.cost_usd_total, approx);
  let heroColor = "var(--text-primary)";
  if (meterTab === "CHECKS") {
    heroVal = `${kpis.checksPassed}/${kpis.checkTotal}`;
    heroColor = kpis.checksPassed === kpis.checkTotal ? "var(--emerald)" : "var(--text-primary)";
  } else if (meterTab === "WALL") {
    heroVal = formatDurationMs(runState.wall_time_ms ?? Math.max(runState.t_ms, replayClockMs));
  } else if (meterTab === "TOKENS") {
    heroVal = formatTokens(runState.cost.tokens.total);
  }

  return (
    <section className="bottom-panel">
      <div className="panel-header">
        <span className="panel-title">meter</span>
        <div className="pill-row">
          {TABS.map((tab) => (
            <button
              key={tab}
              className={`pill-btn ${meterTab === tab ? "active" : ""}`}
              style={{ padding: "1px 5px", fontSize: 8 }}
              onClick={() => setMeterTab(tab)}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      <div className="meter-hero" style={{ color: heroColor }}>
        {heroVal}
      </div>

      <div style={{ fontSize: 10, color: "var(--text-secondary)", marginBottom: 6 }}>
        budget ${budget.toFixed(2)} · {runState.cost.llm_calls} calls · {kpis.tasksVerified}/{kpis.taskTotal} verified
      </div>

      <div className="bar-track" style={{ height: 6, marginBottom: 4 }}>
        <div className="bar-fill" style={{ width: `${budgetPct}%`, background: budgetColor }} />
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "var(--text-dim)" }}>
        <span>{approx ? "≈ estimated share" : "provider-reported cost"}</span>
        <span>lim {runState.cost.active_llm_limit || 10}</span>
      </div>
    </section>
  );
};
