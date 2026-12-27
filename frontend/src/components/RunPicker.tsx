import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { RunListItem } from "../transport/types";
import { ModelLogo } from "./ModelLogo";

interface RunPickerProps {
  runs: RunListItem[];
  value: string;
  onSelect: (runIdOrSlug: string) => void;
  onRequestDelete?: (run: RunListItem) => void;
}

export const RunPicker: React.FC<RunPickerProps> = ({ runs, value, onSelect, onRequestDelete }) => {
  const [open, setOpen] = useState(false);
  const [popoverPos, setPopoverPos] = useState<{ bottom: number; left: number; width: number }>({
    bottom: 60,
    left: 12,
    width: 280,
  });

  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  const activeRun = runs.find((r) => (r.slug || r.run_id) === value);
  const formatRunName = (r: RunListItem) => {
    const base = r.label || (r.executor_model ? r.executor_model.split("/").pop()?.split("::").pop() || r.executor_model : r.run_id);
    const eff = r.effort ? ` (${r.effort})` : "";
    return `${base}${eff}`;
  };
  const triggerLabel = activeRun ? formatRunName(activeRun) : value || "Select replay";

  const openMenu = () => {
    if (triggerRef.current) {
      const rect = triggerRef.current.getBoundingClientRect();
      const width = Math.max(290, rect.width + 80);
      const left = Math.max(12, Math.min(rect.right - width, window.innerWidth - width - 12));
      const bottom = window.innerHeight - rect.top + 8;
      setPopoverPos({ bottom, left, width });
    }
    setOpen(true);
  };

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        popoverRef.current &&
        !popoverRef.current.contains(target) &&
        triggerRef.current &&
        !triggerRef.current.contains(target)
      ) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className={`mp-trigger rp-trigger ${open ? "open" : ""}`}
        onClick={() => (open ? setOpen(false) : openMenu())}
        title={triggerLabel}
        aria-label="Select recorded replay"
      >
        <span className="mp-trigger-left">
          {activeRun && <ModelLogo modelId={activeRun.executor_model} label={activeRun.label} size={14} />}
          <span className="mp-trigger-text">{triggerLabel}</span>
        </span>
        <span className="mp-trigger-caret">{open ? "▴" : "▾"}</span>
      </button>

      {open &&
        createPortal(
          <div
            ref={popoverRef}
            className="mp-popover rp-popover"
            style={{
              bottom: popoverPos.bottom,
              left: popoverPos.left,
              width: popoverPos.width,
            }}
          >
            <div className="rp-header">
              <span>RECORDED RUNS</span>
              <span className="mp-count">{runs.length}</span>
            </div>

            <div className="mp-list">
              {runs.map((r) => {
                const key = r.slug || r.run_id;
                const isSelected = key === value;
                const total = r.check_count || (["go-24", "typescript-24"].includes(r.pack_id) ? 24 : 72);
                const perfect = r.checks_passed >= total;
                const isIncomplete = r.status !== "completed";
                const tierTag =
                  r.pack_id === "extreme-72"
                    ? "EXTRA HARD"
                    : r.pack_id === "hard-72"
                      ? "HARD"
                      : r.pack_id === "go-24" ? "GO" : r.pack_id === "typescript-24" ? "TYPESCRIPT" : null;

                return (
                  <div
                    key={key}
                    className={`mp-row ${isSelected ? "selected" : ""}`}
                    onClick={() => {
                      onSelect(key);
                      setOpen(false);
                    }}
                  >
                    <div className="mp-row-main">
                      <div className="mp-row-top">
                        <ModelLogo modelId={r.executor_model} label={r.label} size={14} />
                        <span className="mp-row-label">{formatRunName(r)}</span>
                        {tierTag && (
                          <span className={`mp-prov-badge ${r.pack_id === "extreme-72" ? "prov-ant" : "prov-or"}`}>
                            {tierTag}
                          </span>
                        )}
                        {isIncomplete && (
                          <span className="rp-status-tag">{r.status}</span>
                        )}
                      </div>
                      <div className="mp-row-sub">
                        <span className="mp-row-id">{r.run_id}</span>
                        <span className="mp-row-meta">
                          {r.wall_time_ms ? `${(r.wall_time_ms / 1000).toFixed(1)}s` : ""}
                          {r.cost_usd !== undefined ? ` · $${r.cost_usd.toFixed(4)}` : ""}
                        </span>
                      </div>
                    </div>
                    <span className={`rp-score ${perfect ? "perfect" : ""}`}>
                      {r.checks_passed}/{total}
                    </span>
                    {onRequestDelete && !r.is_active && (
                      <button
                        type="button"
                        className="row-del-btn"
                        title={`Delete run ${r.run_id}`}
                        aria-label={`Delete run ${r.run_id}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          setOpen(false);
                          onRequestDelete(r);
                        }}
                      >
                        ×
                      </button>
                    )}
                  </div>
                );
              })}

              {runs.length === 0 && (
                <div className="mp-empty">No recorded runs yet</div>
              )}
            </div>
          </div>,
          document.body
        )}
    </>
  );
};
