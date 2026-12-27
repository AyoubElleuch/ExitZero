import React from "react";
import { useHudStore } from "../state/store";
import type { CheckState } from "../state/types";

interface HexCellProps {
  check: CheckState;
  highlighted: boolean;
  onClick: () => void;
  onHover: (taskId: string | null) => void;
}

const HexCell = React.memo<HexCellProps>(({ check, highlighted, onClick, onHover }) => {
  let fill = "transparent";
  let stroke = "#232A36";
  let sw = 1.5;

  if (check.status === "passed") {
    fill = "#26D07C";
    stroke = "#26D07C";
  } else if (check.status === "failed") {
    fill = "#FF4D5E";
    stroke = "#FF4D5E";
  } else if (check.status === "testing") {
    fill = "rgba(46,124,246,0.22)";
    stroke = "#2E7CF6";
    sw = 2;
  }

  const tip = `${check.task_id} · ${check.test_name} · ${check.status}${
    check.outcome ? ` (${check.outcome})` : ""
  }${check.duration_ms ? ` · ${check.duration_ms}ms` : ""}`;

  return (
    <button
      className={`hex-cell ${highlighted ? "highlighted" : ""}`}
      title={tip}
      onClick={onClick}
      onMouseEnter={() => onHover(check.task_id)}
      onMouseLeave={() => onHover(null)}
    >
      <svg width="21" height="22" viewBox="0 0 24 26">
        <polygon points="12,1.5 22,7 22,19 12,24.5 2,19 2,7" fill={fill} stroke={stroke} strokeWidth={sw} />
      </svg>
    </button>
  );
});

export const HexGrid: React.FC = () => {
  const checks = useHudStore((s) => s.runState.checks);
  const selectedPack = useHudStore((s) => s.selectedPack);
  const appConfig = useHudStore((s) => s.appConfig);
  const hoveredTaskId = useHudStore((s) => s.hoveredTaskId);
  const setHoveredTaskId = useHudStore((s) => s.setHoveredTaskId);
  const openTaskInspector = useHudStore((s) => s.openTaskInspector);

  const activePackMeta = appConfig?.packs?.find((p) => p.pack_id === selectedPack);
  const placeholderCount = activePackMeta?.check_count && activePackMeta.check_count > 0 ? activePackMeta.check_count : 72;

  const items: CheckState[] =
    checks.length > 0
      ? checks
      : Array.from({ length: placeholderCount }, (_, idx) => ({
          index: idx,
          task_id: `slot-${Math.floor(idx / 4)}`,
          test_name: `check_${idx % 4}`,
          tag: "PENDING",
          status: "pending" as const,
          outcome: null,
          attempt: 0,
          suite: null,
          worker_id: null,
          duration_ms: 0,
          message: null,
          pytest_exit_code: null,
        }));

  return (
    <div className="hex-grid" aria-label="72 pytest verification checks">
      {items.map((chk) => (
        <HexCell
          key={chk.index}
          check={chk}
          highlighted={hoveredTaskId !== null && hoveredTaskId === chk.task_id}
          onClick={() => {
            if (checks.length > 0) {
              openTaskInspector(chk.task_id, chk.attempt || undefined, chk.index);
            }
          }}
          onHover={setHoveredTaskId}
        />
      ))}
    </div>
  );
};
