import type { RunListItem } from "../transport/types";
import type { RunState } from "./types";

export interface HudKpis {
  checksPassed: number;
  checksFailed: number;
  checksTesting: number;
  checkTotal: number;
  tasksVerified: number;
  tasksTerminal: number;
  taskTotal: number;
  activeLanes: number;
  doneLanes: number;
  laneTotal: number;
  firstPassTasks: number;
  firstPassPct: number;
  retriesUsed: number;
  cacheHitPct: number;
}

export function selectHudKpis(state: RunState): HudKpis {
  let checksPassed = 0;
  let checksFailed = 0;
  let checksTesting = 0;
  for (const c of state.checks) {
    if (c.status === "passed") checksPassed += 1;
    else if (c.status === "failed") checksFailed += 1;
    else if (c.status === "testing") checksTesting += 1;
  }
  const tasksArr = Object.values(state.tasks);
  let tasksVerified = 0;
  let tasksTerminal = 0;
  let firstPassTasks = 0;
  let retriesUsed = 0;
  for (const t of tasksArr) {
    if (t.verified) tasksVerified += 1;
    if (t.status === "verified" || t.status === "failed" || t.status === "cancelled") {
      tasksTerminal += 1;
    }
    if (t.verified && t.attempts_used === 1) firstPassTasks += 1;
    retriesUsed += Math.max(0, t.attempts_used - 1);
  }
  const activeLanes = state.lanes.filter((l) => l.status === "running").length;
  const doneLanes = state.lanes.filter((l) => l.status === "done" || l.status === "failed").length;
  const taskTotal = state.task_count || 18;
  const checkTotal = state.check_count || 72;
  const inTok = state.cost.tokens.input || 0;
  const cachedTok = state.cost.tokens.cached_input || 0;

  return {
    checksPassed,
    checksFailed,
    checksTesting,
    checkTotal,
    tasksVerified,
    tasksTerminal,
    taskTotal,
    activeLanes,
    doneLanes,
    laneTotal: state.lanes.length || 10,
    firstPassTasks,
    firstPassPct: taskTotal > 0 ? Math.round((firstPassTasks / taskTotal) * 100) : 0,
    retriesUsed,
    cacheHitPct: inTok > 0 ? Math.round((cachedTok / inTok) * 100) : 0,
  };
}

export interface BaselineComparison {
  labelA: string;
  baselineMs: number;
  parallelMs: number;
  speedup: number | null;
  baselineRunId: string | null;
}

export function selectBaselineComparison(
  state: RunState,
  allRuns: RunListItem[],
  currentClockMs: number
): BaselineComparison {
  const parallelMs = state.wall_time_ms ?? Math.max(state.t_ms, currentClockMs);
  const cfg = state.config;

  let baseline: RunListItem | undefined;
  if (cfg?.baseline_run_id) {
    baseline = allRuns.find((r) => r.run_id === cfg.baseline_run_id && r.wall_time_ms);
  }
  if (!baseline && cfg) {
    baseline = allRuns.find(
      (r) =>
        r.lane_count === 1 &&
        r.status === "completed" &&
        r.pack_hash === cfg.pack_hash &&
        r.executor_model === cfg.models.executor &&
        r.effort === cfg.effort &&
        r.wall_time_ms !== null
    );
  }

  if (baseline && baseline.wall_time_ms) {
    const speedup =
      state.status !== "running" && parallelMs > 0
        ? Math.round((baseline.wall_time_ms / parallelMs) * 100) / 100
        : null;
    return {
      labelA: `Sequential measured (1 lane)`,
      baselineMs: baseline.wall_time_ms,
      parallelMs,
      speedup,
      baselineRunId: baseline.run_id,
    };
  }

  const seqMs = state.sum_task_durations_ms || 0;
  const speedup =
    parallelMs > 0 && seqMs > 0 ? Math.round((seqMs / parallelMs) * 100) / 100 : null;
  return {
    labelA: "Σ task durations (equiv. 1-lane)",
    baselineMs: seqMs,
    parallelMs,
    speedup,
    baselineRunId: null,
  };
}
