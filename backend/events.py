"""Typed Pydantic v2 event contract for ExitZero (all 25 event types)."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Stage = Literal["live", "spawn", "run", "review", "done", "cancelled", "failed"]

WorkerStatus = Literal["queued", "running", "done", "failed"]
WorkerPhase = Literal["idle", "generating", "testing", "repairing", "reviewing"]
LlmPurpose = Literal["code", "repair", "review_triage"]
CostSource = Literal["provider_reported", "token_estimate", "unavailable"]
ThrottleScope = Literal["http_429", "http_5xx", "network"]
ExtractMethod = Literal["fence", "fence_unclosed", "json", "raw", "none"]
CheckSuite = Literal["attempt", "review"]
CheckFailReason = Literal[
    "assertion",
    "error",
    "timeout",
    "syntax_error",
    "guard_rejected",
    "collection_error",
    "llm_error",
    "skipped",
    "budget_exceeded",
    "cancelled",
]
AttemptOutcome = Literal[
    "passed",
    "failed",
    "timeout",
    "syntax_error",
    "guard_rejected",
    "collection_error",
    "llm_error",
    "budget_exceeded",
    "cancelled",
]
TaskStatus = Literal["verified", "failed", "cancelled"]
RunTerminalStatus = Literal["completed", "cancelled", "failed"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Shared nested models ---


class PromptOptions(StrictModel):
    spec: bool = True
    sig: bool = True
    trace: bool = True


class RunModels(StrictModel):
    executor: str
    orchestrator: Optional[str] = None


class RunConfigData(StrictModel):
    lane_count: int = Field(ge=1)
    concurrency_cap: int = Field(ge=1)
    effort: Literal["low", "high", "max"]
    max_output_tokens: int = Field(ge=1)
    budget_usd: float = Field(gt=0.0)
    max_attempts: int = Field(ge=1)
    pytest_timeout_s: float = Field(gt=0.0)
    llm_review: bool = False
    cache_ttl: Literal["5m", "1h"] = "5m"
    prompt_options: PromptOptions


class PricingEntry(StrictModel):
    input_per_m: Optional[float] = None
    output_per_m: Optional[float] = None
    cache_read_per_m: Optional[float] = None
    cache_write_per_m: Optional[float] = None
    context_length: Optional[int] = None
    source: str = "fallback_snapshot"


class RunnerInfo(StrictModel):
    platform: str
    python_version: str
    pytest_version: str


class TaskMeta(StrictModel):
    task_id: str
    title: str
    tag: str
    test_names: list[str] = Field(min_length=4, max_length=4)


class LaneAssignment(StrictModel):
    lane_id: str
    task_id: str


class CallTokens(StrictModel):
    input: int = Field(ge=0)
    output: int = Field(ge=0)
    cached_input: int = Field(ge=0)
    reasoning: int = Field(ge=0)


class CumulativeTokens(StrictModel):
    input: int = Field(ge=0)
    output: int = Field(ge=0)
    cached_input: int = Field(ge=0)
    reasoning: int = Field(ge=0)
    total: int = Field(ge=0)


class CheckTestRef(StrictModel):
    check_index: int = Field(ge=0)
    test_name: str


class RootCauseItem(StrictModel):
    task_id: str
    summary: str


# --- 25 Event Data Models ---


class RunStartedData(StrictModel):
    pack_id: str
    pack_version: str
    pack_hash: str
    models: RunModels
    config: RunConfigData
    pricing_snapshot: dict[str, PricingEntry]
    runner: RunnerInfo
    tasks: list[TaskMeta]
    baseline_run_id: Optional[str] = None


class StageChangedData(StrictModel):
    stage: Stage
    reason: str


class PlanCreatedData(StrictModel):
    policy: str
    orchestrator_kind: str
    queue_order: list[str]
    assignments: list[LaneAssignment]
    estimated_durations_ms: dict[str, int]
    history_source_runs: int = Field(ge=0)
    duration_ms: int = Field(ge=0)


class WorkerSpawnedData(StrictModel):
    worker_id: str
    lane_index: int = Field(ge=0)
    model: str
    effort: Literal["low", "high", "max"]


class TaskAssignedData(StrictModel):
    worker_id: str
    task_id: str
    tag: str
    queue_depth: int = Field(ge=0)
    lane_task_index: int = Field(ge=0)


class WorkerStatusData(StrictModel):
    worker_id: str
    task_id: Optional[str] = None
    status: WorkerStatus
    phase: WorkerPhase
    attempt: int = Field(ge=0)
    detail: str = Field(max_length=120)


class LlmCallStartedData(StrictModel):
    call_id: str
    worker_id: Optional[str] = None
    task_id: Optional[str] = None
    purpose: LlmPurpose
    attempt: int = Field(ge=0)
    model: str
    base_url_host: str
    effort: Literal["low", "high", "max"]
    max_output_tokens: int = Field(ge=1)


class WorkerProgressData(StrictModel):
    call_id: str
    worker_id: Optional[str] = None
    task_id: Optional[str] = None
    streamed_chars: int = Field(ge=0)
    streamed_reasoning_chars: int = Field(ge=0)
    chars_per_sec: float = Field(ge=0.0)


class DeltaWindowData(StrictModel):
    first_ms: Optional[float] = None
    last_ms: Optional[float] = None
    deltas: int = Field(ge=0)


class StreamTimingData(StrictModel):
    status: Literal["observed", "missing_usage", "incomplete_stream", "non_streaming", "unobserved_output", "ambiguous_output_usage", "insufficient_samples", "buffered_or_too_short"]
    streamed: bool
    provider_output_tokens: Optional[int] = Field(default=None, ge=0)
    request_started_ms: float = Field(ge=0)
    response_ended_ms: float = Field(ge=0)
    generated: DeltaWindowData
    content: DeltaWindowData
    reasoning: DeltaWindowData
    observed_stream_tps: Optional[float] = Field(default=None, ge=0)
    effective_output_tps: Optional[float] = Field(default=None, ge=0)


class LlmCallFinishedData(StrictModel):
    call_id: str
    worker_id: Optional[str] = None
    task_id: Optional[str] = None
    purpose: LlmPurpose
    attempt: int = Field(ge=0)
    model: str
    ok: bool
    provider_request_id: Optional[str] = None
    latency_ms: int = Field(ge=0)
    ttft_ms: Optional[int] = Field(default=None, ge=0)
    stream_timing: Optional[StreamTimingData] = None
    tokens: CallTokens
    cost_usd: float = Field(ge=0.0)
    cost_source: CostSource
    finish_reason: Optional[str] = None
    http_retries: int = Field(ge=0)
    param_fallbacks: list[str]
    error_summary: Optional[str] = None


class LlmThrottledData(StrictModel):
    worker_id: Optional[str] = None
    model: str
    scope: ThrottleScope
    retry_after_ms: int = Field(ge=0)
    http_attempt: int = Field(ge=1)
    concurrency_limit: int = Field(ge=1)
    message: str


class CodeGeneratedData(StrictModel):
    worker_id: str
    task_id: str
    attempt: int = Field(ge=1)
    code_ref: Optional[str] = None
    code_bytes: int = Field(ge=0)
    sha256: Optional[str] = None
    extract_method: ExtractMethod
    ast_guard_passed: bool
    ast_guard_errors: list[str]


class CheckStartedData(StrictModel):
    worker_id: Optional[str] = None
    task_id: str
    attempt: int = Field(ge=1)
    suite: CheckSuite
    tests: list[CheckTestRef] = Field(min_length=1)
    timeout_s: float = Field(gt=0.0)
    pid: Optional[int] = None


class CheckPassedData(StrictModel):
    worker_id: Optional[str] = None
    task_id: str
    attempt: int = Field(ge=1)
    suite: CheckSuite
    check_index: int = Field(ge=0)
    test_name: str
    outcome: Literal["passed"] = "passed"
    duration_ms: int = Field(ge=0)
    pytest_exit_code: int


class CheckFailedData(StrictModel):
    worker_id: Optional[str] = None
    task_id: str
    attempt: int = Field(ge=1)
    suite: CheckSuite
    check_index: int = Field(ge=0)
    test_name: str
    reason: CheckFailReason
    outcome: str
    duration_ms: int = Field(ge=0)
    pytest_exit_code: Optional[int] = None
    message: str = Field(max_length=500)


class PytestFinishedData(StrictModel):
    worker_id: Optional[str] = None
    task_id: str
    attempt: int = Field(ge=1)
    suite: CheckSuite
    exit_code: int
    timed_out: bool
    duration_ms: int = Field(ge=0)
    passed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    output_ref: str
    stdout_tail: str


class AttemptFinishedData(StrictModel):
    worker_id: str
    task_id: str
    attempt: int = Field(ge=1)
    passed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    total_checks: int = Field(ge=1)
    outcome: AttemptOutcome
    duration_ms: int = Field(ge=0)


class RetryScheduledData(StrictModel):
    worker_id: str
    task_id: str
    failed_attempt: int = Field(ge=1)
    next_attempt: int = Field(ge=2)
    reason: str
    failing_tests: list[str]
    delay_ms: int = Field(ge=0)


class TaskFinishedData(StrictModel):
    task_id: str
    worker_id: Optional[str] = None
    status: TaskStatus
    passed: int = Field(ge=0)
    total_checks: int = Field(ge=1)
    verified: bool
    attempts_used: int = Field(ge=0)
    total_cost_usd: float = Field(ge=0.0)
    total_tokens: int = Field(ge=0)
    duration_ms: int = Field(ge=0)


class CostUpdatedData(StrictModel):
    cost_usd_total: float = Field(ge=0.0)
    cost_by_model: dict[str, float]
    tokens: CumulativeTokens
    llm_calls: int = Field(ge=0)
    exact_cost_ratio: float = Field(ge=0.0, le=1.0)
    budget_usd: float = Field(gt=0.0)
    active_llm_limit: int = Field(ge=1)


class BudgetExceededData(StrictModel):
    budget_usd: float = Field(gt=0.0)
    spent_usd: float = Field(ge=0.0)
    pending_task_ids: list[str]


class ReviewStartedData(StrictModel):
    candidate_task_ids: list[str]
    clean_room: bool = True
    llm_review_enabled: bool = False
    orchestrator_model: Optional[str] = None


class ReviewTaskResultData(StrictModel):
    task_id: str
    clean_room_ok: bool
    clean_room_passed: int = Field(ge=0)
    exit_code: int
    timed_out: bool
    duration_ms: int = Field(ge=0)
    output_tail: str


class ReviewCompletedData(StrictModel):
    clean_room_ok_tasks: int = Field(ge=0)
    total_candidates: int = Field(ge=0)
    tasks_verified_total: int = Field(ge=0)
    orchestrator_summary: Optional[str] = None
    root_causes: list[RootCauseItem]
    duration_ms: int = Field(ge=0)
    orchestrator_cost_usd: float = Field(ge=0.0)


class RunCompletedData(StrictModel):
    status: RunTerminalStatus
    wall_time_ms: int = Field(ge=0)
    sum_task_durations_ms: int = Field(ge=0)
    speedup_vs_sum: float = Field(ge=0.0)
    checks_passed: int = Field(ge=0)
    tasks_verified: int = Field(ge=0)
    task_count: int = Field(ge=1)
    first_pass_tasks: int = Field(ge=0)
    retries_used: int = Field(ge=0)
    retry_success_tasks: int = Field(ge=0)
    cost_usd: float = Field(ge=0.0)
    tokens: CumulativeTokens
    llm_calls: int = Field(ge=0)
    events_sha256: str


class RunErrorData(StrictModel):
    message: str
    fatal: bool = True


# --- Discriminated Envelope Models ---


class _EnvelopeBase(StrictModel):
    v: Literal[1] = 1
    seq: int = Field(ge=1)
    run_id: str
    ts: str
    t_ms: int = Field(ge=0)
    stage: Stage


class RunStartedEvent(_EnvelopeBase):
    type: Literal["run_started"] = "run_started"
    data: RunStartedData


class StageChangedEvent(_EnvelopeBase):
    type: Literal["stage_changed"] = "stage_changed"
    data: StageChangedData


class PlanCreatedEvent(_EnvelopeBase):
    type: Literal["plan_created"] = "plan_created"
    data: PlanCreatedData


class WorkerSpawnedEvent(_EnvelopeBase):
    type: Literal["worker_spawned"] = "worker_spawned"
    data: WorkerSpawnedData


class TaskAssignedEvent(_EnvelopeBase):
    type: Literal["task_assigned"] = "task_assigned"
    data: TaskAssignedData


class WorkerStatusEvent(_EnvelopeBase):
    type: Literal["worker_status"] = "worker_status"
    data: WorkerStatusData


class LlmCallStartedEvent(_EnvelopeBase):
    type: Literal["llm_call_started"] = "llm_call_started"
    data: LlmCallStartedData


class WorkerProgressEvent(_EnvelopeBase):
    type: Literal["worker_progress"] = "worker_progress"
    data: WorkerProgressData


class LlmCallFinishedEvent(_EnvelopeBase):
    type: Literal["llm_call_finished"] = "llm_call_finished"
    data: LlmCallFinishedData


class LlmThrottledEvent(_EnvelopeBase):
    type: Literal["llm_throttled"] = "llm_throttled"
    data: LlmThrottledData


class CodeGeneratedEvent(_EnvelopeBase):
    type: Literal["code_generated"] = "code_generated"
    data: CodeGeneratedData


class CheckStartedEvent(_EnvelopeBase):
    type: Literal["check_started"] = "check_started"
    data: CheckStartedData


class CheckPassedEvent(_EnvelopeBase):
    type: Literal["check_passed"] = "check_passed"
    data: CheckPassedData


class CheckFailedEvent(_EnvelopeBase):
    type: Literal["check_failed"] = "check_failed"
    data: CheckFailedData


class PytestFinishedEvent(_EnvelopeBase):
    type: Literal["pytest_finished"] = "pytest_finished"
    data: PytestFinishedData


class AttemptFinishedEvent(_EnvelopeBase):
    type: Literal["attempt_finished"] = "attempt_finished"
    data: AttemptFinishedData


class RetryScheduledEvent(_EnvelopeBase):
    type: Literal["retry_scheduled"] = "retry_scheduled"
    data: RetryScheduledData


class TaskFinishedEvent(_EnvelopeBase):
    type: Literal["task_finished"] = "task_finished"
    data: TaskFinishedData


class CostUpdatedEvent(_EnvelopeBase):
    type: Literal["cost_updated"] = "cost_updated"
    data: CostUpdatedData


class BudgetExceededEvent(_EnvelopeBase):
    type: Literal["budget_exceeded"] = "budget_exceeded"
    data: BudgetExceededData


class ReviewStartedEvent(_EnvelopeBase):
    type: Literal["review_started"] = "review_started"
    data: ReviewStartedData


class ReviewTaskResultEvent(_EnvelopeBase):
    type: Literal["review_task_result"] = "review_task_result"
    data: ReviewTaskResultData


class ReviewCompletedEvent(_EnvelopeBase):
    type: Literal["review_completed"] = "review_completed"
    data: ReviewCompletedData


class RunCompletedEvent(_EnvelopeBase):
    type: Literal["run_completed"] = "run_completed"
    data: RunCompletedData


class RunErrorEvent(_EnvelopeBase):
    type: Literal["run_error"] = "run_error"
    data: RunErrorData


EventEnvelope = Annotated[
    Union[
        RunStartedEvent,
        StageChangedEvent,
        PlanCreatedEvent,
        WorkerSpawnedEvent,
        TaskAssignedEvent,
        WorkerStatusEvent,
        LlmCallStartedEvent,
        WorkerProgressEvent,
        LlmCallFinishedEvent,
        LlmThrottledEvent,
        CodeGeneratedEvent,
        CheckStartedEvent,
        CheckPassedEvent,
        CheckFailedEvent,
        PytestFinishedEvent,
        AttemptFinishedEvent,
        RetryScheduledEvent,
        TaskFinishedEvent,
        CostUpdatedEvent,
        BudgetExceededEvent,
        ReviewStartedEvent,
        ReviewTaskResultEvent,
        ReviewCompletedEvent,
        RunCompletedEvent,
        RunErrorEvent,
    ],
    Field(discriminator="type"),
]

EventAdapter: TypeAdapter[Any] = TypeAdapter(EventEnvelope)

EVENT_TYPES: tuple[str, ...] = (
    "run_started",
    "stage_changed",
    "plan_created",
    "worker_spawned",
    "task_assigned",
    "worker_status",
    "llm_call_started",
    "worker_progress",
    "llm_call_finished",
    "llm_throttled",
    "code_generated",
    "check_started",
    "check_passed",
    "check_failed",
    "pytest_finished",
    "attempt_finished",
    "retry_scheduled",
    "task_finished",
    "cost_updated",
    "budget_exceeded",
    "review_started",
    "review_task_result",
    "review_completed",
    "run_completed",
    "run_error",
)


def validate_event(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate an event envelope dict and return its canonical JSON-ready dict."""
    model = EventAdapter.validate_python(raw)
    return model.model_dump(mode="json")
