import React from "react";

interface SplitHandleProps {
  direction: "horizontal" | "vertical";
  /** Called with delta in unscaled stage-frame CSS pixels relative to drag start */
  onDrag: (deltaPx: number) => void;
  /** Optional callback on drag start to snapshot initial value */
  onDragStart?: () => void;
  title?: string;
  className?: string;
}

export const SplitHandle: React.FC<SplitHandleProps> = ({
  direction,
  onDrag,
  onDragStart,
  title,
  className = "",
}) => {
  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();

    const target = e.currentTarget;
    target.setPointerCapture(e.pointerId);
    target.classList.add("dragging");
    onDragStart?.();

    const startX = e.clientX;
    const startY = e.clientY;

    // Detect StageFrame CSS transform scale so dragging is 1:1 with cursor
    const stageEl = target.closest(".stage-frame") as HTMLElement | null;
    const scale =
      stageEl && stageEl.offsetWidth > 0
        ? stageEl.getBoundingClientRect().width / stageEl.offsetWidth
        : 1;

    const onMove = (ev: PointerEvent) => {
      const raw = direction === "horizontal" ? ev.clientX - startX : ev.clientY - startY;
      onDrag(raw / (scale || 1));
    };

    const onUp = () => {
      target.classList.remove("dragging");
      try {
        target.releasePointerCapture(e.pointerId);
      } catch {
        // ignore
      }
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  };

  return (
    <div
      role="separator"
      aria-orientation={direction === "horizontal" ? "vertical" : "horizontal"}
      className={`split-handle split-${direction} ${className}`}
      onPointerDown={handlePointerDown}
      title={title || (direction === "horizontal" ? "Drag left/right to resize" : "Drag up/down to resize")}
    />
  );
};
