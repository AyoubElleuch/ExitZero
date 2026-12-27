import React, { useEffect, useRef } from "react";
import { selectHudKpis } from "../state/selectors";
import { useHudStore } from "../state/store";

export const OrchestratorPanel: React.FC = () => {
  const runState = useHudStore((s) => s.runState);
  const theme = useHudStore((s) => s.theme);
  const openOverviewInspector = useHudStore((s) => s.openOverviewInspector);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const kpis = selectHudKpis(runState);

  useEffect(() => {
    const canvas = canvasRef.current;
    const wrap = wrapRef.current;
    if (!canvas || !wrap) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const renderDots = () => {
      const w = Math.max(80, Math.floor(wrap.clientWidth));
      const h = Math.max(40, Math.floor(wrap.clientHeight));
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const cs = getComputedStyle(document.documentElement);
      const emptyColor = cs.getPropertyValue("--dot-empty").trim() || "#171C26";
      const blueColor = cs.getPropertyValue("--blue").trim() || "#2E7CF6";
      const greenColor = cs.getPropertyValue("--emerald").trim() || "#26D07C";
      const amberColor = cs.getPropertyValue("--amber").trim() || "#F5A623";
      const redColor = cs.getPropertyValue("--red").trim() || "#FF4D5E";

      const cols = 48;
      const rows = 10;
      const cellW = w / cols;
      const cellH = h / rows;
      const radius = Math.max(1.2, Math.min(2.4, Math.min(cellW, cellH) * 0.34));
      const horizon = Math.max(runState.wall_time_ms ?? runState.t_ms, 1000);

      for (let r = 0; r < rows; r++) {
        const lid = `exec-${String(r + 1).padStart(2, "0")}`;
        const segs = runState.lane_segments[lid] || [];
        for (let c = 0; c < cols; c++) {
          const bucketT = ((c + 0.5) / cols) * horizon;
          let color = emptyColor;
          if (bucketT <= Math.max(runState.t_ms, runState.wall_time_ms ?? 0)) {
            for (const seg of segs) {
              const endT = seg.to_t_ms ?? horizon;
              if (bucketT >= seg.from_t_ms && bucketT <= endT) {
                if (seg.status === "done") color = greenColor;
                else if (seg.status === "failed") color = redColor;
                else if (seg.phase === "repairing") color = amberColor;
                else if (seg.phase === "reviewing") color = greenColor;
                else if (seg.phase === "generating" || seg.phase === "testing") color = blueColor;
                else color = emptyColor;
                break;
              }
            }
          }
          ctx.fillStyle = color;
          ctx.beginPath();
          ctx.arc(c * cellW + cellW * 0.5, r * cellH + cellH * 0.5, radius, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    };

    renderDots();
    const ro = new ResizeObserver(renderDots);
    ro.observe(wrap);
    return () => ro.disconnect();
  }, [runState.lane_segments, runState.t_ms, runState.wall_time_ms, theme]);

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
        ref={wrapRef}
        style={{
          flex: 1,
          minHeight: 0,
          background: "var(--bg-inset)",
          border: "1px solid var(--border-hairline)",
          borderRadius: 4,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          overflow: "hidden",
        }}
      >
        <canvas ref={canvasRef} style={{ width: "100%", height: "100%", display: "block" }} />
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--text-secondary)", marginTop: 6 }}>
        <span>{orchLabel}</span>
        <span>
          {kpis.doneLanes}/{kpis.laneTotal} lanes done
        </span>
      </div>
    </section>
  );
};
