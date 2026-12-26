import React from "react";
import type { ReplaySpeed } from "../replay/ReplayEngine";
import { useHudStore } from "../state/store";
import { formatDurationMs } from "../utils/format";

interface ReplayBarProps {
  onTogglePlay: () => void;
  onSeek: (ms: number) => void;
  onSpeed: (sp: ReplaySpeed) => void;
  onNextRetry: () => void;
  onSelectRun: (runIdOrSlug: string) => void;
  onReturnLive?: () => void;
}

export const ReplayBar: React.FC<ReplayBarProps> = ({
  onTogglePlay,
  onSeek,
  onSpeed,
  onNextRetry,
  onSelectRun,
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

  if (hudMode === "live") return null;

  return (
    <div className="replay-bar">
      <button className="pill-btn active" onClick={onTogglePlay}>
        {playing ? "PAUSE" : "PLAY"}
      </button>

      <input
        type="range"
        min={0}
        max={Math.max(1, durationMs)}
        value={clockMs}
        onChange={(e) => onSeek(Number(e.target.value))}
        style={{ width: 210, accentColor: "#F5A623" }}
      />

      <span style={{ color: "var(--text-secondary)", minWidth: 84, textAlign: "center" }}>
        {formatDurationMs(clockMs)} / {formatDurationMs(durationMs)}
      </span>

      {(["0.5", "1", "2", "4", "fit45"] as ReplaySpeed[]).map((sp) => (
        <button
          key={sp}
          className={`pill-btn ${speed === sp ? "active" : ""}`}
          style={{ padding: "2px 6px" }}
          onClick={() => onSpeed(sp)}
        >
          {sp === "fit45" ? "FIT 45s" : `${sp}×`}
        </button>
      ))}

      <button className="pill-btn" onClick={onNextRetry} title="Jump to next retry_scheduled event">
        ⏭ retry
      </button>

      {runsList.length > 0 && (
        <select
          className="select-dark"
          style={{ width: 170 }}
          value={replaySlug || activeRunId || ""}
          onChange={(e) => onSelectRun(e.target.value)}
          aria-label="Select recorded replay"
        >
          {runsList.map((r) => {
            const val = r.slug || r.run_id;
            return (
              <option key={val} value={val}>
                {r.label || `${r.run_id} (${r.checks_passed}/72)`}
              </option>
            );
          })}
        </select>
      )}

      {hudMode === "replay" && onReturnLive && (
        <button className="pill-btn" onClick={onReturnLive}>
          ← LIVE
        </button>
      )}
    </div>
  );
};
