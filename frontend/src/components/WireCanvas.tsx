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

interface LaneAnchor {
  leftX: number;
  rightX: number;
  centerY: number;
}

interface WireGeometry {
  w: number;
  h: number;
  leftSrcX: number;
  leftSrcY: number;
  rightDstX: number;
  rightDstY: number;
  lanes: LaneAnchor[];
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

function measureGeometry(canvas: HTMLCanvasElement): WireGeometry {
  const w = Math.max(1, canvas.clientWidth);
  const h = Math.max(1, canvas.clientHeight);
  const cRect = canvas.getBoundingClientRect();
  const scaleX = cRect.width > 0 ? cRect.width / w : 1;
  const scaleY = cRect.height > 0 ? cRect.height / h : 1;

  const toLocalX = (clientX: number) => (clientX - cRect.left) / scaleX;
  const toLocalY = (clientY: number) => (clientY - cRect.top) / scaleY;

  const parent = canvas.parentElement;
  const mainEl = parent?.parentElement;

  // Anchor left source to the vertical center of the Timeline (Orchestrator) panel
  let leftSrcY = h * 0.16;
  const leftPanel = mainEl?.querySelector(".hud-col-left > .panel:first-child");
  if (leftPanel) {
    const r = leftPanel.getBoundingClientRect();
    leftSrcY = toLocalY(r.top + r.height * 0.5);
  }

  // Anchor right destination to the vertical center of the Checks (Assemble) panel
  let rightDstY = h * 0.25;
  const rightPanel = mainEl?.querySelector(".hud-col-right > .panel:first-child");
  if (rightPanel) {
    const r = rightPanel.getBoundingClientRect();
    rightDstY = toLocalY(r.top + r.height * 0.5);
  }

  // Anchor each wire directly to the exact left/right edge midpoints of each .lane-row DOM element
  const laneEls = parent ? Array.from(parent.querySelectorAll<HTMLElement>(".lane-row")) : [];
  const lanes: LaneAnchor[] = [];
  if (laneEls.length > 0) {
    for (const el of laneEls) {
      const r = el.getBoundingClientRect();
      lanes.push({
        leftX: toLocalX(r.left),
        rightX: toLocalX(r.right),
        centerY: toLocalY(r.top + r.height * 0.5),
      });
    }
  } else {
    // Fallback if DOM hasn't painted lanes yet
    const stackH = 10 * 44 + 9 * 6;
    const topY = (h - stackH) / 2;
    const stackLeft = (w - 452) / 2;
    const stackRight = stackLeft + 452;
    for (let i = 0; i < 10; i++) {
      lanes.push({ leftX: stackLeft, rightX: stackRight, centerY: topY + i * 50 + 22 });
    }
  }

  return {
    w,
    h,
    leftSrcX: 0,
    leftSrcY,
    rightDstX: w,
    rightDstY,
    lanes,
  };
}

export const WireCanvas: React.FC = () => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const particlesRef = useRef<Particle[]>([]);
  const lastPulseSeqRef = useRef<number>(0);
  const lastRunKeyRef = useRef<string | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let geom: WireGeometry = measureGeometry(canvas);
    let dirty = true;

    const markDirty = () => {
      dirty = true;
    };

    const ro = new ResizeObserver(markDirty);
    ro.observe(canvas);
    if (canvas.parentElement) {
      ro.observe(canvas.parentElement);
      const lanesEl = canvas.parentElement.querySelector(".lanes-stack");
      if (lanesEl) ro.observe(lanesEl);
      const mainEl = canvas.parentElement.parentElement;
      if (mainEl) {
        ro.observe(mainEl);
        const lp = mainEl.querySelector(".hud-col-left > .panel:first-child");
        const rp = mainEl.querySelector(".hud-col-right > .panel:first-child");
        if (lp) ro.observe(lp);
        if (rp) ro.observe(rp);
      }
    }
    const unsubLayout = useHudStore.subscribe((state, prev) => {
      if (state.layout !== prev.layout) markDirty();
    });
    window.addEventListener("resize", markDirty);

    let rafId = 0;
    let lastTs = performance.now();

    const draw = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTs) / 1000));
      lastTs = now;

      if (dirty || geom.lanes.length === 0) {
        geom = measureGeometry(canvas);
        dirty = false;
      }

      const store = useHudStore.getState();
      const { runState, lowFx, hudMode, streamConnected, lastEventPulse } = store;

      const dpr = Math.min(window.devicePixelRatio || 1, lowFx ? 1.5 : 2);
      const { w, h, leftSrcX, leftSrcY, rightDstX, rightDstY, lanes } = geom;
      const targetW = Math.round(w * dpr);
      const targetH = Math.round(h * dpr);
      if (canvas.width !== targetW || canvas.height !== targetH) {
        canvas.width = targetW;
        canvas.height = targetH;
      }

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const laneCount = lanes.length;

      // Clear leftover particles immediately when leaving a replay or switching runs
      const runKey = runState.run_id ? `${hudMode}:${runState.run_id}` : null;
      if (runKey !== lastRunKeyRef.current) {
        lastRunKeyRef.current = runKey;
        particlesRef.current = [];
        lastPulseSeqRef.current = 0;
      }

      const isIdle = runState.run_id === null;
      const isPausedDisconnected =
        !isIdle && hudMode === "live" && runState.status === "running" && !streamConnected;
      const activeCallsByLane = new Set<number>();
      if (!isIdle) {
        for (const ac of Object.values(runState.active_calls)) {
          if (ac.worker_id) {
            const idx = parseInt(ac.worker_id.replace("exec-", ""), 10) - 1;
            if (idx >= 0 && idx < laneCount) activeCallsByLane.add(idx);
          }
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
        if (wIdx >= 0 && wIdx < laneCount && particles.length < maxParticles) {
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

      // Draw left wires (timeline -> lanes) and right wires (lanes -> checks)
      for (let i = 0; i < laneCount; i++) {
        const anchor = lanes[i];
        const ly = anchor.centerY;
        const stackLeft = anchor.leftX;
        const stackRight = anchor.rightX;

        const lane = runState.lanes[i];
        const isRunning = lane?.status === "running" && !isPausedDisconnected;
        const isRepair = lane?.phase === "repairing" && !isPausedDisconnected;
        const isTesting = lane?.phase === "testing" && !isPausedDisconnected;
        const hasCall = activeCallsByLane.has(i) && !isPausedDisconnected;
        const isDone = lane?.status === "done";

        const lCx1 = leftSrcX + (stackLeft - leftSrcX) * 0.55;
        const lCx2 = stackLeft - (stackLeft - leftSrcX) * 0.35;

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

        // Right wire (lane -> checks)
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
        const anchor = lanes[p.laneIdx];
        if (!anchor) continue;
        nextParticles.push(p);

        const ly = anchor.centerY;
        const stackLeft = anchor.leftX;
        const stackRight = anchor.rightX;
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
    return () => {
      window.cancelAnimationFrame(rafId);
      ro.disconnect();
      unsubLayout();
      window.removeEventListener("resize", markDirty);
    };
  }, []);

  return <canvas ref={canvasRef} className="wire-canvas-layer" />;
};
