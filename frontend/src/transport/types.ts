import type { RunEnvelope } from "../state/types";

export interface PricingEntry {
  input_per_m: number | null;
  output_per_m: number | null;
  cache_read_per_m: number | null;
  cache_write_per_m: number | null;
  context_length: number | null;
  source: string;
}

export interface ModelCatalogEntry {
  label: string;
  short_label: string;
  provider: string;
  context_length: number | null;
  allowed_efforts: Array<"low" | "high" | "max">;
  key_configured: boolean;
  availability?: ModelAvailability;
  configured_runtime_effort?: string | null;
  pricing: PricingEntry | null;
}

export interface PackTaskMeta {
  task_id: string;
  title: string;
  tag: string;
  difficulty: number;
  test_names: string[];
  language?: string;
}

export interface PackInfo {
  pack_id: string;
  version: string;
  title: string;
  pack_hash?: string;
  task_count: number;
  check_count: number;
  tasks: PackTaskMeta[];
  languages?: string[];
  runner_available?: boolean;
  runner_unavailable_reason?: string | null;
}

export interface ProviderInfo {
  id: string;
  label: string;
  configured: boolean;
}

export type ModelAvailability = "available" | "offline" | "unknown";
export interface AppConfig {
  custom_only?: boolean;
  default_executor_model: string;
  default_orchestrator_model: string;
  providers?: ProviderInfo[];
  models: Record<string, ModelCatalogEntry>;
  pricing_source: string;
  pricing_fetched_at: string | null;
  packs: PackInfo[];
  defaults: {
    effort: "low" | "high" | "max";
    max_output_tokens: number;
    budget_usd: number;
    concurrency_cap: number;
    lane_count: number;
  };
}

export interface SurfaceHealth {
  id: string;
  label: string;
  status: "ok" | "degraded" | "no_key" | "gated" | "unavailable";
  detail: string;
  latency_ms: number | null;
}

export interface ProvidersStatus {
  checked_at: string;
  surfaces: SurfaceHealth[];
}

export interface RunListItem {
  run_id: string;
  slug?: string;
  label?: string;
  status: string;
  pack_id: string;
  pack_hash: string;
  executor_model: string;
  effort: "low" | "high" | "max";
  max_output_tokens?: number;
  started_at: string | null;
  ended_at: string | null;
  wall_time_ms: number | null;
  checks_passed: number;
  check_count: number;
  tasks_verified: number;
  task_count: number;
  cost_usd: number;
  retries_used: number;
  retry_success_tasks: number;
  first_pass_tasks?: number;
  tokens_total?: number;
  lane_count: number;
  is_active: boolean;
}

export interface BenchModelRow {
  model: string;
  effort?: "low" | "high" | "max";
  short_label: string;
  n_runs: number;
  median_checks_passed: number;
  mean_checks_passed: number;
  median_tasks_verified: number;
  mean_cost_usd: number;
  median_wall_time_ms: number;
  mean_first_pass_pct: number | null;
  effort_kind?: "requested";
  cohort_key?: string;
  comparison_config?: { lane_count?: number | null; concurrency_cap?: number | null; max_output_tokens?: number | null; effort?: string | null; configured_runtime_effort_at_start?: string | null };
  comparable?: boolean;
  median_checks_pct?: number | null;
  median_tasks_per_min?: number | null;
  median_recorded_run_output_tps?: number | null;
  median_stream_tps?: number | null;
  median_aggregate_stream_tps?: number | null;
  measured_calls?: number;
  total_calls?: number;
  task_pass_matrix: Array<{ task_id: string; pass_rate: number }>;
  run_ids: string[];
  latest_run_id: string;
}

export interface ConfiguredBenchModel {
  id: string;
  label: string;
  availability: ModelAvailability;
  configured_runtime_effort?: string | null;
  latest_run?: { run_id: string; status: string; checks_passed?: number | null; check_count: number } | null;
}

export interface BenchData {
  pack_id: string;
  pack_hash: string;
  generated_from: string;
  models: BenchModelRow[];
  check_count?: number;
  task_count?: number;
  configured_models?: ConfiguredBenchModel[];
}

export interface StreamTiming {
  status: string;
  streamed: boolean;
  provider_output_tokens: number | null;
  request_started_ms: number;
  response_ended_ms: number;
  generated: DeltaWindow;
  content: DeltaWindow;
  reasoning: DeltaWindow;
  observed_stream_tps: number | null;
  effective_output_tps: number | null;
}
interface DeltaWindow { first_ms: number | null; last_ms: number | null; deltas: number; }

export interface TaskAttemptInspector {
  attempt: number;
  worker_id: string | null;
  model: string;
  effort: string;
  status: "completed" | "in_progress";
  outcome: string | null;
  passed_count: number;
  failed_count: number;
  checks: Array<{
    test_name: string;
    outcome: string;
    reason: string | null;
    duration_ms: number;
    message: string | null;
  }>;
  code: string;
  code_sha256: string | null;
  diff_from_prev: string;
  pytest_output: string;
  pytest_exit_code: number | null;
  timed_out: boolean;
  pytest_duration_ms: number | null;
  prompt: string;
  system_prompt: string;
  tokens: { input: number; output: number; cached_input: number; reasoning: number };
  cost_usd: number;
  cost_source: string;
  latency_ms: number | null;
  ttft_ms: number | null;
  stream_timing?: StreamTiming | null;
  provider_request_id: string | null;
  finish_reason: string | null;
  http_retries: number;
  param_fallbacks: string[];
  ast_guard: { passed: boolean; errors: string[] };
  extract_method: string | null;
  started_t_ms: number | null;
  ended_t_ms: number | null;
  duration_ms: number | null;
}

export interface TaskInspector {
  schema_version: number;
  run_id: string;
  task_id: string;
  tag: string;
  title: string;
  signature: string;
  spec_prompt: string;
  test_names: string[];
  check_indices: number[];
  attempts: TaskAttemptInspector[];
  best_attempt: number | null;
  review: {
    clean_room_ok: boolean;
    clean_room_passed: number;
    exit_code: number | null;
    timed_out: boolean;
    duration_ms: number;
    checks: Array<{ test_name: string; outcome: string; duration_ms: number }>;
    output: string;
  } | null;
  totals: {
    cost_usd: number;
    tokens_total: number;
    duration_ms: number;
    attempts_used: number;
  };
}

export interface OverviewInspector {
  schema_version: number;
  run_id: string;
  status: string;
  stage: string;
  started_at: string | null;
  ended_at: string | null;
  wall_time_ms: number | null;
  sum_task_durations_ms: number;
  manifest: Record<string, unknown>;
  plan: Record<string, unknown> | null;
  review_summary: Record<string, unknown> | null;
  budget_events: Array<Record<string, unknown>>;
  throttle_summary: {
    throttle_count: number;
    total_throttled_ms: number;
    by_scope: Record<string, number>;
  };
  tasks_summary: Array<{
    task_id: string;
    tag: string;
    title: string;
    verified: boolean;
    attempts_used: number;
    best_attempt: number | null;
    final_passed_count: number;
    cost_usd: number;
    duration_ms: number | null;
    worker_ids: string[];
  }>;
  checks_summary: { passed: number; failed: number; total: number };
  cost: Record<string, unknown>;
  llm_calls: Array<{
    call_id: string;
    worker_id: string | null;
    task_id: string | null;
    attempt: number;
    purpose: string;
    model: string;
    input_tokens: number;
    output_tokens: number;
    cached_input_tokens: number;
    cost_usd: number;
    cost_source: string;
    latency_ms: number;
    ttft_ms: number | null;
    stream_timing?: StreamTiming | null;
    provider_request_id: string | null;
    started_t_ms: number;
    ended_t_ms: number;
  }>;
  provenance: {
    events_sha256_raw_prefix: string | null;
    exported_events_sha256: string | null;
    event_count: number;
    scrubbed_for_public: boolean;
    scrub_stats: Record<string, unknown> | null;
  };
}

export type EffortLevel = "low" | "medium" | "high" | "max";

export interface StartRunPayload {
  pack_id: string;
  model: string;
  effort: EffortLevel;
  max_output_tokens: number;
  budget_usd: number;
  concurrency_cap: number;
  llm_review: boolean;
  orchestrator_model?: string | null;
  cache_ttl: "5m" | "1h";
  prompt_options: { spec: true; sig: boolean; trace: boolean };
  baseline_run_id?: string | null;
}

export interface CatalogModelItem {
  id: string;
  label: string;
  short_label: string;
  provider: string;
  context_length: number | null;
  pricing: PricingEntry | null;
  efforts?: EffortLevel[];
  curated: boolean;
  availability?: ModelAvailability;
  configured_runtime_effort?: string | null;
}

export interface CustomThemeItem {
  id: string;
  name: string;
  swatches: [string, string, string, string];
}

export interface CustomTaskItem {
  task_id: string;
  title: string;
  tag: string;
  difficulty: number;
  signature: string;
  prompt: string;
  test_names: string[];
  pytest_timeout_s: number;
  test_code: string;
  ref_code: string;
}

export interface CustomPackSnapshot {
  exists: boolean;
  pack_id: string;
  version: string;
  title: string;
  task_count: number;
  check_count: number;
  tasks: CustomTaskItem[];
}

export interface CustomVerifyCheckResult {
  test_name: string;
  status: string;
  duration_ms: number;
  message?: string | null;
}

export interface CustomVerifyResponse {
  ok: boolean;
  ast_ok: boolean;
  ast_errors: string[];
  test_names: string[];
  ref_tested: boolean;
  passed: number;
  total: number;
  results: CustomVerifyCheckResult[];
  guard_errors: string[];
  output: string;
  exit_code: number | null;
  timed_out: boolean;
}

export interface UserPreferencesData {
  favorite_models: string[];
  custom_themes?: CustomThemeItem[];
  settings: {
    selected_model?: string;
    selected_pack?: "core-72" | "hard-72" | "extreme-72" | "go-24" | "typescript-24" | "custom";
    selected_effort?: EffortLevel;
    max_output_tokens?: number;
    prompt_sig?: boolean;
    prompt_trace?: boolean;
    low_fx?: boolean;
    active_theme?: string;
  };
  data_dir?: string;
}

export interface DataSource {
  readonly mode: "live" | "static-replay";
  getConfig(): Promise<AppConfig>;
  getModelsCatalog?(refresh?: boolean): Promise<CatalogModelItem[]>;
  getUserPreferences?(): Promise<UserPreferencesData>;
  saveUserPreferences?(patch: Partial<{
    favorite_models: string[];
    custom_themes: CustomThemeItem[];
    selected_model: string;
    selected_pack: "core-72" | "hard-72" | "extreme-72" | "go-24" | "typescript-24" | "custom";
    selected_effort: "low" | "high" | "max";
    max_output_tokens: number;
    prompt_sig: boolean;
    prompt_trace: boolean;
    low_fx: boolean;
    active_theme: string;
  }>): Promise<UserPreferencesData>;
  resetUserPreferences?(): Promise<{ reset: boolean }>;
  saveReportToDisk?(runId: string, markdown: string): Promise<{ saved: boolean; path: string }>;
  getProvidersStatus(force?: boolean): Promise<ProvidersStatus>;
  listRuns(): Promise<RunListItem[]>;
  deleteRun?(runId: string): Promise<{ deleted: boolean; run_id: string }>;
  getBench(packId?: string): Promise<BenchData>;
  getRunEvents(runId: string, afterSeq?: number): Promise<{ events: RunEnvelope[]; last_seq: number; terminal: boolean }>;
  getOverviewInspector(runId: string): Promise<OverviewInspector>;
  getTaskInspector(runId: string, taskId: string): Promise<TaskInspector>;
  getEventsDownloadUrl(runId: string): string;
}

export interface LiveStreamCallbacks {
  onEvent: (ev: RunEnvelope) => void;
  onConnected: () => void;
  onDisconnected: () => void;
  onTerminal: (status: string) => void;
}

export interface LiveDataSource extends DataSource {
  readonly mode: "live";
  getHealth(): Promise<{ ok: boolean; python_version: string; platform: string; active_run_id: string | null }>;
  startRun(payload: StartRunPayload): Promise<{ run_id: string; ws_path: string }>;
  cancelRun(runId: string): Promise<{ cancelled: boolean; run_id: string }>;
  subscribeRun(runId: string, afterSeq: number, cb: LiveStreamCallbacks): () => void;
}
