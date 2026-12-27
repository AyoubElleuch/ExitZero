import React from "react";
import { useHudStore } from "../state/store";
import type { AttemptState, LaneState } from "../state/types";

const MiniHex: React.FC<{ status: "dim" | "inflight" | "passed" | "failed" }> = ({ status }) => {
  let fill = "transparent";
  let stroke = "var(--border-strong)";
  if (status === "inflight") {
    fill = "var(--blue-soft)";
    stroke = "var(--blue)";
  } else if (status === "passed") {
    fill = "var(--emerald)";
    stroke = "var(--emerald)";
  } else if (status === "failed") {
    fill = "var(--red)";
    stroke = "var(--red)";
  }
  return (
    <svg width="16" height="16" viewBox="0 0 20 20">
      <polygon points="10,2 17,6 17,14 10,18 3,14 3,6" fill={fill} stroke={stroke} strokeWidth="1.6" />
    </svg>
  );
};

interface LaneRowProps {
  lane: LaneState;
  attempts: Record<string, AttemptState>;
  clockMs: number;
  shortModel: string;
  taskTag: string | null;
  onSelectTask: (taskId: string, attempt?: number) => void;
  onHoverTask: (taskId: string | null) => void;
}

const LaneRow = React.memo<LaneRowProps>(
  ({ lane, attempts, clockMs, shortModel, taskTag, onSelectTask, onHoverTask }) => {
    const tid = lane.current_task_id;
    const retryFlash = lane.retry_flash_until_t_ms !== null && clockMs <= lane.retry_flash_until_t_ms;

    let rowCls = "lane-row";
    if (retryFlash) rowCls += " retry-flash";
    else if (lane.status === "running") rowCls += " active";
    else if (lane.status === "done") rowCls += " done";
    else if (lane.status === "failed") rowCls += " failed";

    const getAttemptStatus = (k: number): "dim" | "inflight" | "passed" | "failed" => {
      if (!tid) return "dim";
      const att = attempts[`${tid}:${k}`];
      if (!att) return "dim";
      if (att.status === "passed") return "passed";
      if (att.status === "failed") return "failed";
      return "inflight";
    };

    const doneCount = lane.completed_tasks.length + lane.failed_tasks.length;
    const isRepair = lane.phase === "repairing";

    return (
      <div
        className={rowCls}
        onMouseEnter={() => tid && onHoverTask(tid)}
        onMouseLeave={() => onHoverTask(null)}
      >
        <div>
          <span className="lane-id">{lane.lane_id}</span>
          <span className="lane-model">{shortModel}</span>
        </div>

        <div className="attempt-hexes">
          {[1, 2, 3].map((k) => {
            const st = getAttemptStatus(k);
            const att = tid ? attempts[`${tid}:${k}`] : undefined;
            const tip = tid
              ? att
                ? `${tid} · Attempt ${k} · ${att.passed_count}/4 · $${att.cost_usd.toFixed(4)}`
                : `${tid} · Attempt ${k} (not reached)`
              : `Attempt ${k}`;
            return (
              <button
                key={k}
                className="attempt-hex-btn"
                title={tip}
                disabled={!tid}
                onClick={() => tid && onSelectTask(tid, k)}
              >
                <MiniHex status={st} />
              </button>
            );
          })}
        </div>

        <button
          className={`lane-task-pill ${tid ? "" : "idle"}`}
          onClick={() => tid && onSelectTask(tid)}
          title={tid ? `Inspect ${tid}` : "Idle lane"}
        >
          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {taskTag || "IDLE"}
          </span>
          <span style={{ color: "var(--text-dim)", fontSize: 10 }}>{doneCount}</span>
        </button>

        <div className={`lane-status ${lane.status}`}>
          <div>{lane.status === "running" ? "● running" : lane.status}</div>
          {lane.status !== "done" && lane.status !== "queued" && (
            <span className={`lane-subcaption ${isRepair ? "amber" : ""}`}>
              {lane.subcaption || lane.phase}
            </span>
          )}
        </div>
      </div>
    );
  }
);

export const WorkerLanes: React.FC = () => {
  const lanes = useHudStore((s) => s.runState.lanes);
  const tasks = useHudStore((s) => s.runState.tasks);
  const attempts = useHudStore((s) => s.runState.attempts);
  const tMs = useHudStore((s) => s.runState.t_ms);
  const appConfig = useHudStore((s) => s.appConfig);
  const selectedModel = useHudStore((s) => s.selectedModel);
  const openTaskInspector = useHudStore((s) => s.openTaskInspector);
  const setHoveredTaskId = useHudStore((s) => s.setHoveredTaskId);

  const displayLanes: LaneState[] =
    lanes.length > 0
      ? lanes
      : Array.from({ length: 10 }, (_, i) => ({
          lane_id: `exec-${String(i + 1).padStart(2, "0")}`,
          index: i,
          model: selectedModel,
          effort: "low",
          status: "queued" as const,
          phase: "idle" as const,
          current_task_id: null,
          attempt: 0,
          completed_tasks: [],
          failed_tasks: [],
          last_task_verified: null,
          subcaption: "ready",
          retry_flash_until_t_ms: null,
        }));

  return (
    <div className="lanes-stack">
      {displayLanes.map((lane) => {
        const shortModel =
          appConfig?.models[lane.model]?.short_label || lane.model.split("/").pop()?.slice(0, 14) || "model";
        const tag = lane.current_task_id ? tasks[lane.current_task_id]?.tag || lane.current_task_id : null;
        return (
          <LaneRow
            key={lane.lane_id}
            lane={lane}
            attempts={attempts}
            clockMs={tMs}
            shortModel={shortModel}
            taskTag={tag}
            onSelectTask={(tid, att) => openTaskInspector(tid, att)}
            onHoverTask={setHoveredTaskId}
          />
        );
      })}
    </div>
  );
};
