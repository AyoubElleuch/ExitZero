import type { StreamTiming } from "../transport/types";
export type Stage = "live" | "spawn" | "run" | "review" | "done" | "cancelled" | "failed";

export interface RunEnvelope {
  v: 1;
  seq: number;
  run_id: string;
  ts: string;
  t_ms: number;
  stage: Stage;
  type: string;
  data: Record<string, any>;
}

export interface CheckState {
  index: number;
  task_id: string;
  test_name: string;
  tag: string;
  status: "pending" | "testing" | "passed" | "failed";
  outcome: string | null;
  attempt: number;
  suite: "attempt" | "review" | null;
  worker_id: string | null;
  duration_ms: number;
  message: string | null;
  pytest_exit_code: number | null;
}

export interface LaneState {
  lane_id: string;
  index: number;
  model: string;
  effort: string;
  status: "queued" | "running" | "done" | "failed";
  phase: "idle" | "generating" | "testing" | "repairing" | "reviewing";
  current_task_id: string | null;
  attempt: number;
  completed_tasks: string[];
  failed_tasks: string[];
  last_task_verified: boolean | null;
  subcaption: string;
  retry_flash_until_t_ms: number | null;
}

export interface TaskState {
  task_id: string;
  title: string;
  tag: string;
  status: "queued" | "running" | "verified" | "failed" | "cancelled";
  verified: boolean;
  attempts_used: number;
  current_attempt: number;
  last_passed_count: number;
  total_cost_usd: number;
  total_tokens: number;
  started_t_ms: number | null;
  ended_t_ms: number | null;
  duration_ms: number | null;
  worker_id: string | null;
}

export interface AttemptState {
  task_id: string;
  attempt: number;
  worker_id: string | null;
  started_t_ms: number;
  ended_t_ms: number | null;
  status: "generating" | "testing" | "passed" | "failed";
  passed_count: number;
  failed_count: number;
  cost_usd: number;
  input_tokens: number;
  output_tokens: number;
  duration_ms: number | null;
  pytest_exit_code: number | null;
  last_pytest_duration_ms: number | null;
  call_ids: string[];
}

export interface LaneSegment {
  from_t_ms: number;
  to_t_ms: number | null;
  phase: string;
  status: string;
}

export interface ActiveCall {
  call_id: string;
  worker_id: string | null;
  task_id: string | null;
  attempt: number;
  purpose: string;
  model: string;
  started_t_ms: number;
  streamed_chars: number;
}

export interface RecentCall {
  call_id: string;
  worker_id: string | null;
  task_id: string | null;
  attempt: number;
  purpose: string;
  model: string;
  ok: boolean;
  output_tokens: number;
  cost_usd: number;
  latency_ms: number;
  stream_timing?: StreamTiming | null;
  started_t_ms: number;
  ended_t_ms: number;
}

export interface LogEntry {
  seq: number;
  t_ms: number;
  level: "info" | "ok" | "warn" | "error";
  text: string;
  task_id: string | null;
}

export interface TickerItem {
  seq: number;
  t_ms: number;
  task_id: string;
  ok: boolean;
  text: string;
}

export interface RunState {
  run_id: string | null;
  status: "running" | "completed" | "cancelled" | "failed";
  stage: Stage;
  last_seq: number;
  t_ms: number;
  config: {
    lane_count: number;
    concurrency_cap: number;
    effort: "low" | "high" | "max";
    max_output_tokens: number;
    budget_usd: number;
    max_attempts: number;
    pytest_timeout_s: number;
    llm_review: boolean;
    cache_ttl: "5m" | "1h";
    prompt_options: { spec: boolean; sig: boolean; trace: boolean };
    models: { executor: string; orchestrator: string | null };
    pack_id: string;
    pack_version: string;
    pack_hash: string;
    baseline_run_id: string | null;
  } | null;
  check_count: number;
  task_count: number;
  tasks: Record<string, TaskState>;
  checks: CheckState[];
  lanes: LaneState[];
  attempts: Record<string, AttemptState>;
  cost: {
    cost_usd_total: number;
    cost_by_model: Record<string, number>;
    tokens: {
      input: number;
      output: number;
      cached_input: number;
      reasoning: number;
      total: number;
    };
    llm_calls: number;
    exact_cost_ratio: number;
    budget_usd: number;
    active_llm_limit: number;
  };
  wall_time_ms: number | null;
  sum_task_durations_ms: number;
  speedup_vs_sum: number | null;
  review: {
    active: boolean;
    clean_room_ok: number;
    total_reviewed: number;
    total_to_review: number;
    orchestrator_summary: string | null;
    root_causes: Array<{ task_id: string; summary: string }>;
    duration_ms: number | null;
  };
  review_by_task: Record<string, { ok: boolean; passed: number; duration_ms: number }>;
  lane_segments: Record<string, LaneSegment[]>;
  active_calls: Record<string, ActiveCall>;
  recent_calls: RecentCall[];
  plan: Record<string, any> | null;
  totals: {
    status: string;
    wall_time_ms: number;
    sum_task_durations_ms: number;
    speedup_vs_sum: number;
    checks_passed: number;
    tasks_verified: number;
    task_count: number;
    first_pass_tasks: number;
    retries_used: number;
    retry_success_tasks: number;
    cost_usd: number;
    tokens: {
      input: number;
      output: number;
      cached_input: number;
      reasoning: number;
      total: number;
    };
    llm_calls: number;
    events_sha256: string;
  } | null;
  log: LogEntry[];
  ticker: TickerItem[];
}
