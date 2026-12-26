import React from "react";
import type { ReplaySpeed } from "../replay/ReplayEngine";
import { useHudStore } from "../state/store";
import type { RunListItem } from "../transport/types";
import { formatDurationMs } from "../utils/format";
import { RunPicker } from "./RunPicker";

interface ReplayBarProps {
  loading?: boolean;
  onTogglePlay: () => void;
  onSeek: (ms: number) => void;
  onSpeed: (sp: ReplaySpeed) => void;
  onNextRetry: () => void;
  onSelectRun: (runIdOrSlug: string) => void;
  onRequestDeleteRun?: (run: RunListItem) => void;
  onReturnLive?: () => void;
}

export const ReplayBar: React.FC<ReplayBarProps> = ({
  loading = false,
  onTogglePlay,
  onSeek,
  onSpeed,
  onNextRetry,
  onSelectRun,
  onRequestDeleteRun,
  onReturnLive,
}) => {
  const hudMode = useHudStore((s) => s.hudMode);
  const playing = useHudStore((s) => s.replayPlaying);
  const clockMs = useHudStore((s) => s.replayClockMs);
  const durationMs = useHudStore((s) => s.replayDurationMs);
  const speed = useHudStore((s) => s.replaySpeed);
  const runsList = useHudStore((s) => s.runsList);
  const activeRunId = useHudStore((s) => s.activeRunId);
  const replaySlug = useHudStore((s) => s.replaySlug);

  if (hudMode === "live" && !loading) return null;

  if (loading) {
    return (
      <div className="replay-bar">
        <span className="ez-skel" style={{ width: 54, height: 18 }} />
        <span style={{ color: "var(--text-secondary)", fontSize: 10 }}>Loading replay…</span>
        <span className="ez-skel" style={{ width: 140, height: 6 }} />
      </div>
    );
  }

  return (
    <div className="replay-bar">
      <button type="button" className="pill-btn active" onClick={onTogglePlay} style={{ minWidth: 54 }}>
        {playing ? "PAUSE" : "PLAY"}
      </button>

      <input
        type="range"
        className="ez-slider amber"
        min={0}
        max={Math.max(1, durationMs)}
        value={clockMs}
        onChange={(e) => onSeek(Number(e.target.value))}
        style={{ width: 170 }}
      />

      <span style={{ color: "var(--text-secondary)", minWidth: 78, textAlign: "center", fontVariantNumeric: "tabular-nums" }}>
        {formatDurationMs(clockMs)} / {formatDurationMs(durationMs)}
      </span>

      <span className="replay-divider" />

      <div className="pill-row">
        {(["0.5", "1", "2", "4", "fit45"] as ReplaySpeed[]).map((sp) => (
          <button
            key={sp}
            type="button"
            className={`pill-btn ${speed === sp ? "active" : ""}`}
            onClick={() => onSpeed(sp)}
          >
            {sp === "fit45" ? "FIT 45s" : `${sp}×`}
          </button>
        ))}
      </div>

      <button type="button" className="pill-btn" onClick={onNextRetry} title="Jump to next retry_scheduled event">
        ⏭ retry
      </button>

      {runsList.length > 0 && (
        <>
          <span className="replay-divider" />
          <RunPicker
            runs={runsList}
            value={replaySlug || activeRunId || ""}
            onSelect={onSelectRun}
            onRequestDelete={onRequestDeleteRun}
          />
        </>
      )}

      {hudMode === "replay" && onReturnLive && (
        <button type="button" className="pill-btn" onClick={onReturnLive}>
          ← LIVE
        </button>
      )}
    </div>
  );
};
