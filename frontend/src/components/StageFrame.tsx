import React, { useEffect, useState } from "react";
import { useHudStore } from "../state/store";

// Minimum internal layout dimensions so panels never crush or clip on small windows
const MIN_STAGE_W = 1280;
const MIN_STAGE_H = 740;

export const StageFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const squareMode = useHudStore((s) => s.squareMode);
  const layout = useHudStore((s) => s.layout);

  const [dims, setDims] = useState<{ w: number; h: number; scale: number }>({
    w: typeof window !== "undefined" ? Math.max(MIN_STAGE_W, window.innerWidth) : 1600,
    h: typeof window !== "undefined" ? Math.max(MIN_STAGE_H, window.innerHeight) : 900,
    scale: 1,
  });

  useEffect(() => {
    const update = () => {
      const vw = Math.max(320, window.innerWidth);
      const vh = Math.max(240, window.innerHeight);

      if (squareMode) {
        const s = Math.min(vw / 1280, vh / 1280, 1.35);
        setDims({ w: 1280, h: 1280, scale: s });
        return;
      }

      // Scale down only if viewport is smaller than minimum readable grid;
      // always expand internal width/height so scaled frame fills 100% of viewport with zero letterboxing.
      const s = Math.min(1, vw / MIN_STAGE_W, vh / MIN_STAGE_H);
      setDims({
        w: Math.ceil(vw / s),
        h: Math.ceil(vh / s),
        scale: s,
      });
    };
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [squareMode]);

  const layoutVars = {
    "--bottom-h": `${layout.bottomH}px`,
    "--left-w": `${layout.leftW}px`,
    "--right-w": `${layout.rightW}px`,
    "--left-r1": `${layout.leftR1}px`,
    "--left-r2": `${layout.leftR2}px`,
    "--left-r3": `${layout.leftR3}px`,
    "--right-r1": `${layout.rightR1}px`,
    "--right-r2": `${layout.rightR2}px`,
    "--bench-w": `${layout.benchW}px`,
    "--meter-w": `${layout.meterW}px`,
  } as React.CSSProperties;

  return (
    <div className={`stage-viewport ${squareMode ? "square-mode" : ""}`}>
      <div
        className={`stage-frame ${squareMode ? "square-mode" : ""}`}
        style={{
          width: dims.w,
          height: dims.h,
          transform: dims.scale === 1 ? undefined : `scale(${dims.scale})`,
          ...layoutVars,
        }}
      >
        {children}
      </div>
    </div>
  );
};
