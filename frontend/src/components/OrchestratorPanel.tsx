import React, { useEffect, useRef } from "react";
import { selectHudKpis } from "../state/selectors";
import { useHudStore } from "../state/store";

const PHASE_COLORS: Record<string, string> = {
  generating: "#2E7CF6",
  testing: "#60A5FA",
  repairing: "#F5A623",
  reviewing: "#26D07C",
  done: "#26D07C",
  failed: "#FF4D5E",
  idle: "#1A202C",
};

export const OrchestratorPanel: React.FC = () => {
  const runState = useHudStore((s) => s.runState);
  const openOverviewInspector = useHudStore((s) => s.openOverviewInspector);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const kpis = selectHudKpis(runState);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = 294;
    const h = 104;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const cols = 48;
    const rows = 10;
    const cellW = w / cols;
    const cellH = h / rows;
    const horizon = Math.max(runState.wall_time_ms ?? runState.t_ms, 1000);

    for (let r = 0; r < rows; r++) {
      const lid = `exec-${String(r + 1).padStart(2, "0")}`;
      const segs = runState.lane_segments[lid] || [];
      for (let c = 0; c < cols; c++) {
        const bucketT = ((c + 0.5) / cols) * horizon;
        let color = "#171C26";
        if (bucketT <= Math.max(runState.t_ms, runState.wall_time_ms ?? 0)) {
          for (const seg of segs) {
            const endT = seg.to_t_ms ?? horizon;
            if (bucketT >= seg.from_t_ms && bucketT <= endT) {
              if (seg.status === "done") color = PHASE_COLORS.done;
              else if (seg.status === "failed") color = PHASE_COLORS.failed;
              else color = PHASE_COLORS[seg.phase] || PHASE_COLORS.idle;
              break;
            }
          }
        }
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(c * cellW + cellW * 0.5, r * cellH + cellH * 0.5, 2.0, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }, [runState.lane_segments, runState.t_ms, runState.wall_time_ms]);

  const orchLabel = runState.config?.llm_review
    ? runState.config.models.orchestrator?.split("/").pop() || "llm triage"
    : "local LPT scheduler";

  return (
    <section
      className="panel"
      onClick={openOverviewInspector}
      style={{ cursor: "pointer" }}
      title="Click to open Run Overview & Plan Inspector"
    >
      <div className="panel-header">
        <span className="panel-title">timeline</span>
        <span className="panel-meta" style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
          <span><span style={{ color: "#2E7CF6" }}>●</span> work</span>
          <span><span style={{ color: "#F5A623" }}>●</span> retry</span>
          <span><span style={{ color: "#26D07C" }}>●</span> done</span>
        </span>
      </div>

      <div
        style={{
          flex: 1,
          background: "var(--bg-inset)",
          border: "1px solid var(--border-hairline)",
          borderRadius: 4,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          overflow: "hidden",
        }}
      >
        <canvas ref={canvasRef} style={{ width: 294, height: 104, display: "block" }} />
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "var(--text-dim)", marginTop: 6 }}>
        <span>{orchLabel}</span>
        <span>
          {kpis.doneLanes}/{kpis.laneTotal} lanes done
        </span>
      </div>
    </section>
  );
};
