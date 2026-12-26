import React, { useEffect, useState } from "react";
import { useHudStore } from "../state/store";

export const StageFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const squareMode = useHudStore((s) => s.squareMode);
  const layout = useHudStore((s) => s.layout);
  const baseW = squareMode ? 1280 : 1600;
  const baseH = squareMode ? 1280 : 900;

  const [scale, setScale] = useState(1);

  useEffect(() => {
    const update = () => {
      const sx = window.innerWidth / baseW;
      const sy = window.innerHeight / baseH;
      setScale(Math.min(sx, sy, 1.35));
    };
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [baseW, baseH]);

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
    <div className="stage-viewport">
      <div
        className="stage-frame"
        style={{
          width: baseW,
          height: baseH,
          transform: `scale(${scale})`,
          ...layoutVars,
        }}
      >
        {children}
      </div>
    </div>
  );
};
