import React, { useEffect, useRef } from "react";
import { useHudStore } from "../state/store";

interface Particle {
  side: "left" | "right";
  laneIdx: number;
  t: number;
  speed: number;
  color: string;
  size: number;
}

function cubicPoint(
  t: number,
  x0: number,
  y0: number,
  cx1: number,
  cy1: number,
  cx2: number,
  cy2: number,
  x3: number,
  y3: number
): [number, number] {
  const u = 1 - t;
  const tt = t * t;
  const uu = u * u;
  const uuu = uu * u;
  const ttt = tt * t;
  return [
    uuu * x0 + 3 * uu * t * cx1 + 3 * u * tt * cx2 + ttt * x3,
    uuu * y0 + 3 * uu * t * cy1 + 3 * u * tt * cy2 + ttt * y3,
  ];
}

export const WireCanvas: React.FC = () => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const particlesRef = useRef<Particle[]>([]);
  const lastPulseSeqRef = useRef<number>(0);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let rafId = 0;
    let lastTs = performance.now();

    const draw = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTs) / 1000));
      lastTs = now;

      const store = useHudStore.getState();
      const { runState, lowFx, hudMode, streamConnected, lastEventPulse } = store;

      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, lowFx ? 1.5 : 2);
      const w = Math.max(1, Math.round(rect.width));
      const h = Math.max(1, Math.round(rect.height));
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const laneCount = 10;
      const stackH = laneCount * 44 + (laneCount - 1) * 6;
      const topY = (h - stackH) / 2;
      const stackLeft = (w - 452) / 2;
      const stackRight = stackLeft + 452;

      const leftSrcX = 0;
      const leftSrcY = h * 0.24;
      const rightDstX = w;
      const rightDstY = h * 0.35;

      const isPausedDisconnected = hudMode === "live" && runState.status === "running" && !streamConnected;
      const activeCallsByLane = new Set<number>();
      for (const ac of Object.values(runState.active_calls)) {
        if (ac.worker_id) {
          const idx = parseInt(ac.worker_id.replace("exec-", ""), 10) - 1;
          if (idx >= 0 && idx < 10) activeCallsByLane.add(idx);
        }
      }

      const maxParticles = lowFx ? 180 : 520;
      const particles = particlesRef.current;

      // Spawn burst packets on real new events
      if (!isPausedDisconnected && lastEventPulse && lastEventPulse.seq !== lastPulseSeqRef.current) {
        lastPulseSeqRef.current = lastEventPulse.seq;
        const wIdx = lastEventPulse.workerId
          ? parseInt(lastEventPulse.workerId.replace("exec-", ""), 10) - 1
          : -1;
        if (wIdx >= 0 && wIdx < 10 && particles.length < maxParticles) {
          if (lastEventPulse.type === "task_assigned") {
            particles.push({ side: "left", laneIdx: wIdx, t: 0, speed: 0.95, color: "#2E7CF6", size: 3.2 });
          } else if (lastEventPulse.type === "retry_scheduled") {
            particles.push({ side: "left", laneIdx: wIdx, t: 0, speed: 1.1, color: "#F5A623", size: 3.5 });
          } else if (lastEventPulse.type === "check_passed") {
            particles.push({ side: "right", laneIdx: wIdx, t: 0, speed: 1.15, color: "#26D07C", size: 3.4 });
          } else if (lastEventPulse.type === "check_failed") {
            particles.push({ side: "right", laneIdx: wIdx, t: 0, speed: 1.0, color: "#FF4D5E", size: 3.0 });
          }
        }
      }

      // Draw 10 left wires (orchestrator -> lanes) and 10 right wires (lanes -> assemble)
      for (let i = 0; i < laneCount; i++) {
        const ly = topY + i * 50 + 22;
        const lane = runState.lanes[i];
        const isRunning = lane?.status === "running" && !isPausedDisconnected;
        const isRepair = lane?.phase === "repairing" && !isPausedDisconnected;
        const isTesting = lane?.phase === "testing" && !isPausedDisconnected;
        const hasCall = activeCallsByLane.has(i) && !isPausedDisconnected;
        const isDone = lane?.status === "done";

        const lCx1 = leftSrcX + (stackLeft - leftSrcX) * 0.55;
        const lCx2 = stackLeft - (stackLeft - leftSrcX) * 0.35;

        // Left wire base + glow layers (no shadowBlur!)
        const leftColor = isRepair
          ? "rgba(245, 166, 35,"
          : hasCall || isRunning
          ? "rgba(46, 124, 246,"
          : isDone
          ? "rgba(38, 208, 124,"
          : "rgba(35, 42, 54,";
        const leftAlpha = hasCall ? 0.85 : isRunning ? 0.55 : isDone ? 0.25 : 0.45;

        if (!lowFx && (hasCall || isRepair)) {
          ctx.beginPath();
          ctx.moveTo(leftSrcX, leftSrcY);
          ctx.bezierCurveTo(lCx1, leftSrcY, lCx2, ly, stackLeft, ly);
          ctx.strokeStyle = `${leftColor}0.16)`;
          ctx.lineWidth = 6;
          ctx.stroke();
        }
        ctx.beginPath();
        ctx.moveTo(leftSrcX, leftSrcY);
        ctx.bezierCurveTo(lCx1, leftSrcY, lCx2, ly, stackLeft, ly);
        ctx.strokeStyle = `${leftColor}${leftAlpha})`;
        ctx.lineWidth = hasCall ? 1.8 : 1.1;
        ctx.stroke();

        // Continuous flow packet while real LLM call is active
        if (hasCall && particles.length < maxParticles && Math.random() < (lowFx ? 0.04 : 0.11)) {
          particles.push({
            side: "left",
            laneIdx: i,
            t: 0,
            speed: 0.75 + Math.random() * 0.35,
            color: isRepair ? "#F5A623" : "#2E7CF6",
            size: 2.5,
          });
        }

        // Right wire (lane -> assemble)
        const rCx1 = stackRight + (rightDstX - stackRight) * 0.38;
        const rCx2 = rightDstX - (rightDstX - stackRight) * 0.52;
        const rightColor = isTesting
          ? "rgba(46, 124, 246,"
          : isDone
          ? "rgba(38, 208, 124,"
          : lane?.status === "failed"
          ? "rgba(255, 77, 94,"
          : "rgba(35, 42, 54,";
        const rightAlpha = isTesting ? 0.7 : isDone ? 0.42 : 0.42;

        if (!lowFx && isTesting) {
          ctx.beginPath();
          ctx.moveTo(stackRight, ly);
          ctx.bezierCurveTo(rCx1, ly, rCx2, rightDstY, rightDstX, rightDstY);
          ctx.strokeStyle = "rgba(46,124,246,0.16)";
          ctx.lineWidth = 5;
          ctx.stroke();
        }
        ctx.beginPath();
        ctx.moveTo(stackRight, ly);
        ctx.bezierCurveTo(rCx1, ly, rCx2, rightDstY, rightDstX, rightDstY);
        ctx.strokeStyle = `${rightColor}${rightAlpha})`;
        ctx.lineWidth = isTesting ? 1.6 : 1.1;
        ctx.stroke();

        if (isTesting && particles.length < maxParticles && Math.random() < (lowFx ? 0.03 : 0.08)) {
          particles.push({
            side: "right",
            laneIdx: i,
            t: 0,
            speed: 0.9,
            color: "#2E7CF6",
            size: 2.3,
          });
        }
      }

      // Advance & draw additive light packets
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      const nextParticles: Particle[] = [];
      for (const p of particles) {
        if (!isPausedDisconnected) {
          p.t += p.speed * dt;
        }
        if (p.t > 1) continue;
        nextParticles.push(p);

        const ly = topY + p.laneIdx * 50 + 22;
        let px: number;
        let py: number;
        if (p.side === "left") {
          const lCx1 = leftSrcX + (stackLeft - leftSrcX) * 0.55;
          const lCx2 = stackLeft - (stackLeft - leftSrcX) * 0.35;
          [px, py] = cubicPoint(p.t, leftSrcX, leftSrcY, lCx1, leftSrcY, lCx2, ly, stackLeft, ly);
        } else {
          const rCx1 = stackRight + (rightDstX - stackRight) * 0.38;
          const rCx2 = rightDstX - (rightDstX - stackRight) * 0.52;
          [px, py] = cubicPoint(p.t, stackRight, ly, rCx1, ly, rCx2, rightDstY, rightDstX, rightDstY);
        }

        ctx.beginPath();
        ctx.arc(px, py, p.size * 2.2, 0, Math.PI * 2);
        ctx.fillStyle = p.color + "33";
        ctx.fill();

        ctx.beginPath();
        ctx.arc(px, py, p.size, 0, Math.PI * 2);
        ctx.fillStyle = p.color;
        ctx.fill();
      }
      ctx.restore();
      particlesRef.current = nextParticles;

      rafId = window.requestAnimationFrame(draw);
    };

    rafId = window.requestAnimationFrame(draw);
    return () => window.cancelAnimationFrame(rafId);
  }, []);

  return <canvas ref={canvasRef} className="wire-canvas-layer" />;
};
