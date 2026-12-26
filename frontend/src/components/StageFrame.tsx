import React, { useEffect, useState } from "react";
import { useHudStore } from "../state/store";

export const StageFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const squareMode = useHudStore((s) => s.squareMode);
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

  return (
    <div className="stage-viewport">
      <div
        className="stage-frame"
        style={{
          width: baseW,
          height: baseH,
          transform: `scale(${scale})`,
        }}
      >
        {children}
      </div>
    </div>
  );
};
