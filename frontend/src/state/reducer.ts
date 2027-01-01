import type { LaneState, LogEntry, RunEnvelope, RunState, TickerItem } from "./types";

export function r8(x: number): number {
  const val = Math.round(Number(x) * 1e8) / 1e8;
  return val === 0 ? 0 : val;
}

export function initialState(): RunState {
  return {
    run_id: null,
    status: "running",
    stage: "live",
    last_seq: 0,
    t_ms: 0,
    config: null,
    check_count: 0,
    task_count: 0,
    tasks: {},
    checks: [],
    lanes: [],
    attempts: {},
    cost: {
      cost_usd_total: 0,
      cost_by_model: {},
      tokens: { input: 0, output: 0, cached_input: 0, reasoning: 0, total: 0 },
      llm_calls: 0,
      exact_cost_ratio: 1,
      budget_usd: 0,
      active_llm_limit: 0,
    },
    wall_time_ms: null,
    sum_task_durations_ms: 0,
    speedup_vs_sum: null,
    review: {
      active: false,
      clean_room_ok: 0,
      total_reviewed: 0,
      total_to_review: 0,
      orchestrator_summary: null,
      root_causes: [],
      duration_ms: null,
    },
    review_by_task: {},
    lane_segments: {},
    active_calls: {},
    recent_calls: [],
    plan: null,
    totals: null,
    log: [],
    ticker: [],
  };
}

function openLaneSegment(state: RunState, laneId: string, tMs: number, phase: string, status: string): void {
  if (!state.lane_segments[laneId]) {
    state.lane_segments[laneId] = [];
  }
  const segs = state.lane_segments[laneId];
  if (segs.length > 0 && segs[segs.length - 1].to_t_ms === null) {
    const last = segs[segs.length - 1];
    if (last.phase === phase && last.status === status) return;
    last.to_t_ms = tMs;
  }
  segs.push({ from_t_ms: tMs, to_t_ms: null, phase, status });
}

function findLane(state: RunState, workerId: string | null | undefined): LaneState | null {
  if (!workerId) return null;
  for (const lane of state.lanes) {
    if (lane.lane_id === workerId) return lane;
  }
  return null;
}

function resolveCheckIdx(
  state: RunState,
  taskId: string,
  testName: string,
  hintIdx: number | null | undefined
): number | null {
  if (hintIdx !== null && hintIdx !== undefined && hintIdx >= 0 && hintIdx < state.checks.length) {
    const c = state.checks[hintIdx];
    if (c.task_id === taskId && c.test_name === testName) return hintIdx;
  }
  for (const c of state.checks) {
    if (c.task_id === taskId && c.test_name === testName) return c.index;
  }
  return null;
}

function fmtUsd4(v: number): string {
  return Number(v).toFixed(4);
}

function fmtUsd2(v: number): string {
  return Number(v).toFixed(2);
}

export function formatLogLine(ev: RunEnvelope): LogEntry | null {
  const t = ev.type;
  const d = ev.data;
  const seq = ev.seq;
  const t_ms = ev.t_ms;

  let text: string | null = null;
  let level: LogEntry["level"] = "info";
  const task_id: string | null = d.task_id ?? null;

  if (t === "plan_created") {
    text = `plan ${d.policy} · ${d.queue_order.length} tasks queued (${d.duration_ms}ms)`;
  } else if (t === "stage_changed") {
    if (d.stage === "spawn") {
      text = `spawn ${d.reason}`;
    } else if (d.stage === "review") {
      text = "review clean-room re-verification started";
    } else {
      text = `stage -> ${d.stage} (${d.reason})`;
    }
  } else if (t === "task_assigned") {
    text = `${d.worker_id} assigned ${d.task_id} [${d.tag}] (q=${d.queue_depth})`;
  } else if (t === "pytest_finished") {
    level = d.exit_code === 0 ? "ok" : "warn";
    text = `${d.worker_id || "review"} pytest ${d.task_id} a${d.attempt} ${d.passed_count}/${
      d.passed_count + d.failed_count
    } exit=${d.exit_code} (${d.duration_ms}ms)`;
  } else if (t === "retry_scheduled") {
    level = "warn";
    text = `${d.worker_id} retry ${d.task_id} R${d.failed_attempt}->R${d.next_attempt} (${d.failing_tests.length} failed)`;
  } else if (t === "llm_throttled") {
    level = "warn";
    text = `${d.worker_id || "llm"} throttle ${d.scope} wait=${d.retry_after_ms}ms lim=${d.concurrency_limit}`;
  } else if (t === "task_finished") {
    if (d.verified) {
      level = "ok";
      text = `merge ${d.task_id} -> assemble ${d.passed}/${d.total_checks} a${d.attempts_used} $${fmtUsd4(
        d.total_cost_usd
      )}`;
    } else {
      level = "error";
      text = `fail ${d.task_id} (${d.status}) ${d.passed}/${d.total_checks} a${d.attempts_used}`;
    }
  } else if (t === "budget_exceeded") {
    level = "error";
    text = `budget cap $${fmtUsd2(d.budget_usd)} hit ($${fmtUsd4(d.spent_usd)} spent)`;
  } else if (t === "review_task_result") {
    level = d.clean_room_ok ? "ok" : "error";
    const verdict = d.clean_room_ok ? "ok" : "REGRESSION";
    text = `review ${d.task_id} ${verdict} (${d.clean_room_passed}/4, ${d.duration_ms}ms)`;
  } else if (t === "review_completed") {
    level = "ok";
    text = `review done ${d.clean_room_ok_tasks}/${d.total_candidates} clean-room ok (${d.duration_ms}ms)`;
  } else if (t === "cost_updated") {
    const tok = d.tokens;
    text = `tokens in=${tok.input} cached=${tok.cached_input} out=${tok.output} calls=${d.llm_calls} $${fmtUsd4(
      d.cost_usd_total
    )}`;
  } else if (t === "run_completed") {
    level = d.status === "completed" ? "ok" : "error";
    text = `clock ${d.status} wall=${d.wall_time_ms}ms sum=${d.sum_task_durations_ms}ms ${d.checks_passed}/${
      d.task_count * 4
    } checks $${fmtUsd4(d.cost_usd)}`;
  } else if (t === "run_error") {
    level = "error";
    text = `error ${d.message}`;
  }

  if (text === null) return null;
  return { seq, t_ms, level, text, task_id };
}

export function formatTickerItem(ev: RunEnvelope): TickerItem | null {
  const t = ev.type;
  const d = ev.data;
  if (t === "task_finished") {
    const mark = d.verified ? "OK" : "FAIL";
    return {
      seq: ev.seq,
      t_ms: ev.t_ms,
      task_id: d.task_id,
      ok: Boolean(d.verified),
      text: `${mark} ${d.task_id} ${d.passed}/${d.total_checks} · ${d.worker_id || "sys"} · ${
        d.duration_ms
      }ms · $${fmtUsd4(d.total_cost_usd)}`,
    };
  }
  if (t === "review_task_result") {
    const mark = d.clean_room_ok ? "CR-OK" : "CR-FAIL";
    return {
      seq: ev.seq,
      t_ms: ev.t_ms,
      task_id: d.task_id,
      ok: Boolean(d.clean_room_ok),
      text: `${mark} ${d.task_id} ${d.clean_room_passed}/4 · ${d.duration_ms}ms`,
    };
  }
  return null;
}

function recomputeTaskPassed(state: RunState, taskId: string): void {
  const task = state.tasks[taskId];
  if (!task) return;
  let count = 0;
  for (const c of state.checks) {
    if (c.task_id === taskId && c.status === "passed") count += 1;
  }
  task.last_passed_count = count;
}

export function applyEvent(state: RunState, ev: RunEnvelope): RunState {
  if (Number(ev.seq) <= state.last_seq) return state;
  return applyEventInPlace(structuredClone(state), ev);
}

function applyEventInPlace(ns: RunState, ev: RunEnvelope): RunState {
  const seq = Number(ev.seq);
  if (seq <= ns.last_seq) return ns;
  if (seq !== ns.last_seq + 1) {
    throw new Error(`Non-contiguous event seq: expected ${ns.last_seq + 1}, got ${seq}`);
  }

  const t = ev.type;
  const d = ev.data;
  const t_ms = Number(ev.t_ms);

  ns.last_seq = seq;
  ns.t_ms = t_ms;
  if (ns.run_id === null) ns.run_id = ev.run_id;

  if (t === "run_started") {
    ns.run_id = ev.run_id;
    ns.status = "running";
    ns.stage = "live";
    const cfg = d.config;
    ns.config = {
      lane_count: cfg.lane_count,
      concurrency_cap: cfg.concurrency_cap,
      effort: cfg.effort,
      max_output_tokens: cfg.max_output_tokens,
      budget_usd: r8(cfg.budget_usd),
      max_attempts: cfg.max_attempts,
      pytest_timeout_s: r8(cfg.pytest_timeout_s),
      llm_review: Boolean(cfg.llm_review),
      cache_ttl: cfg.cache_ttl,
      prompt_options: { ...cfg.prompt_options },
      models: { ...d.models },
      pack_id: d.pack_id,
      pack_version: d.pack_version,
      pack_hash: d.pack_hash,
      baseline_run_id: d.baseline_run_id ?? null,
    };
    ns.cost.budget_usd = r8(cfg.budget_usd);
    ns.cost.active_llm_limit = cfg.concurrency_cap;

    const tasksMeta = d.tasks as Array<{
      task_id: string;
      title: string;
      tag: string;
      test_names: string[];
    }>;
    ns.task_count = tasksMeta.length;
    ns.check_count = tasksMeta.length * 4;
    ns.tasks = {};
    ns.checks = [];
    let checkIdx = 0;
    for (const tm of tasksMeta) {
      ns.tasks[tm.task_id] = {
        task_id: tm.task_id,
        title: tm.title,
        tag: tm.tag,
        status: "queued",
        verified: false,
        attempts_used: 0,
        current_attempt: 0,
        last_passed_count: 0,
        total_cost_usd: 0,
        total_tokens: 0,
        started_t_ms: null,
        ended_t_ms: null,
        duration_ms: null,
        worker_id: null,
      };
      for (const tn of tm.test_names) {
        ns.checks.push({
          index: checkIdx++,
          task_id: tm.task_id,
          test_name: tn,
          tag: tm.tag,
          status: "pending",
          outcome: null,
          attempt: 0,
          suite: null,
          worker_id: null,
          duration_ms: 0,
          message: null,
          pytest_exit_code: null,
        });
      }
    }

    ns.lanes = [];
    for (let i = 0; i < cfg.lane_count; i++) {
      const lid = `exec-${String(i + 1).padStart(2, "0")}`;
      ns.lanes.push({
        lane_id: lid,
        index: i,
        model: d.models.executor,
        effort: cfg.effort,
        status: "queued",
        phase: "idle",
        current_task_id: null,
        attempt: 0,
        completed_tasks: [],
        failed_tasks: [],
        last_task_verified: null,
        subcaption: "ready",
        retry_flash_until_t_ms: null,
      });
      ns.lane_segments[lid] = [];
    }
  } else if (t === "stage_changed") {
    ns.stage = d.stage;
  } else if (t === "plan_created") {
    ns.plan = structuredClone(d);
  } else if (t === "worker_spawned") {
    let lane = findLane(ns, d.worker_id);
    if (!lane) {
      lane = {
        lane_id: d.worker_id,
        index: d.lane_index,
        model: d.model,
        effort: d.effort,
        status: "queued",
        phase: "idle",
        current_task_id: null,
        attempt: 0,
        completed_tasks: [],
        failed_tasks: [],
        last_task_verified: null,
        subcaption: "queued",
        retry_flash_until_t_ms: null,
      };
      ns.lanes.push(lane);
    } else {
      lane.model = d.model;
      lane.effort = d.effort;
      lane.status = "queued";
      lane.phase = "idle";
      lane.current_task_id = null;
      lane.attempt = 0;
      lane.subcaption = "queued";
    }
    openLaneSegment(ns, d.worker_id, t_ms, "idle", "queued");
  } else if (t === "task_assigned") {
    const lane = findLane(ns, d.worker_id);
    if (lane) {
      lane.current_task_id = d.task_id;
      lane.status = "running";
      lane.phase = "generating";
      lane.attempt = 0;
      lane.subcaption = "R1 gen";
    }
    openLaneSegment(ns, d.worker_id, t_ms, "generating", "running");
    const task = ns.tasks[d.task_id];
    if (task) {
      task.status = "running";
      task.worker_id = d.worker_id;
      if (task.started_t_ms === null) task.started_t_ms = t_ms;
    }
  } else if (t === "worker_status") {
    const lane = findLane(ns, d.worker_id);
    if (lane) {
      lane.status = d.status;
      lane.phase = d.phase;
      lane.current_task_id = d.task_id ?? null;
      lane.attempt = d.attempt;
      lane.subcaption = d.detail;
    }
    openLaneSegment(ns, d.worker_id, t_ms, d.phase, d.status);
    if (d.task_id && d.attempt > 0 && ns.tasks[d.task_id]) {
      ns.tasks[d.task_id].current_attempt = Math.max(ns.tasks[d.task_id].current_attempt, d.attempt);
    }
  } else if (t === "llm_call_started") {
    const cid = d.call_id;
    ns.active_calls[cid] = {
      call_id: cid,
      worker_id: d.worker_id ?? null,
      task_id: d.task_id ?? null,
      attempt: d.attempt,
      purpose: d.purpose,
      model: d.model,
      started_t_ms: t_ms,
      streamed_chars: 0,
    };
    if (d.task_id && d.attempt > 0) {
      const akey = `${d.task_id}:${d.attempt}`;
      if (!ns.attempts[akey]) {
        ns.attempts[akey] = {
          task_id: d.task_id,
          attempt: d.attempt,
          worker_id: d.worker_id ?? null,
          started_t_ms: t_ms,
          ended_t_ms: null,
          status: "generating",
          passed_count: 0,
          failed_count: 0,
          cost_usd: 0,
          input_tokens: 0,
          output_tokens: 0,
          duration_ms: null,
          pytest_exit_code: null,
          last_pytest_duration_ms: null,
          call_ids: [],
        };
      }
      if (!ns.attempts[akey].call_ids.includes(cid)) {
        ns.attempts[akey].call_ids.push(cid);
      }
    }
  } else if (t === "worker_progress") {
    const ac = ns.active_calls[d.call_id];
    if (ac) ac.streamed_chars = d.streamed_chars;
  } else if (t === "llm_call_finished") {
    const cid = d.call_id;
    const ac = ns.active_calls[cid];
    delete ns.active_calls[cid];
    const startedT = ac ? ac.started_t_ms : Math.max(0, t_ms - d.latency_ms);
    const tok = d.tokens;
    ns.recent_calls.push({
      call_id: cid,
      worker_id: d.worker_id ?? null,
      task_id: d.task_id ?? null,
      attempt: d.attempt,
      purpose: d.purpose,
      model: d.model,
      ok: Boolean(d.ok),
      output_tokens: tok.output,
      cost_usd: r8(d.cost_usd),
      latency_ms: d.latency_ms,
      ...(d.stream_timing != null ? { stream_timing: structuredClone(d.stream_timing) } : {}),
      started_t_ms: startedT,
      ended_t_ms: t_ms,
    });
    if (ns.recent_calls.length > 96) {
      ns.recent_calls = ns.recent_calls.slice(-96);
    }
    if (d.task_id && d.attempt > 0) {
      const att = ns.attempts[`${d.task_id}:${d.attempt}`];
      if (att) {
        att.cost_usd = r8(att.cost_usd + d.cost_usd);
        att.input_tokens += tok.input;
        att.output_tokens += tok.output;
      }
    }
  } else if (t === "llm_throttled") {
    ns.cost.active_llm_limit = d.concurrency_limit;
  } else if (t === "code_generated") {
    const akey = `${d.task_id}:${d.attempt}`;
    if (!ns.attempts[akey]) {
      ns.attempts[akey] = {
        task_id: d.task_id,
        attempt: d.attempt,
        worker_id: d.worker_id ?? null,
        started_t_ms: t_ms,
        ended_t_ms: null,
        status: "generating",
        passed_count: 0,
        failed_count: 0,
        cost_usd: 0,
        input_tokens: 0,
        output_tokens: 0,
        duration_ms: null,
        pytest_exit_code: null,
        last_pytest_duration_ms: null,
        call_ids: [],
      };
    }
  } else if (t === "check_started") {
    for (const entry of d.tests) {
      const idx = resolveCheckIdx(ns, d.task_id, entry.test_name, entry.check_index);
      if (idx !== null) {
        const c = ns.checks[idx];
        c.status = "testing";
        c.suite = d.suite;
        c.worker_id = d.worker_id ?? null;
        c.attempt = d.attempt;
      }
    }
    if (d.suite === "attempt") {
      const att = ns.attempts[`${d.task_id}:${d.attempt}`];
      if (att) att.status = "testing";
    }
  } else if (t === "check_passed") {
    const idx = resolveCheckIdx(ns, d.task_id, d.test_name, d.check_index);
    if (idx !== null) {
      const c = ns.checks[idx];
      c.status = "passed";
      c.outcome = "passed";
      c.attempt = d.attempt;
      c.suite = d.suite;
      c.worker_id = d.worker_id ?? null;
      c.duration_ms = d.duration_ms;
      c.message = null;
      c.pytest_exit_code = d.pytest_exit_code;
    }
    recomputeTaskPassed(ns, d.task_id);
  } else if (t === "check_failed") {
    const idx = resolveCheckIdx(ns, d.task_id, d.test_name, d.check_index);
    if (idx !== null) {
      const c = ns.checks[idx];
      c.status = "failed";
      c.outcome = d.reason;
      c.attempt = d.attempt;
      c.suite = d.suite;
      c.worker_id = d.worker_id ?? null;
      c.duration_ms = d.duration_ms;
      c.message = d.message;
      c.pytest_exit_code = d.pytest_exit_code ?? null;
    }
    recomputeTaskPassed(ns, d.task_id);
  } else if (t === "pytest_finished") {
    if (d.suite === "attempt") {
      const att = ns.attempts[`${d.task_id}:${d.attempt}`];
      if (att) {
        att.pytest_exit_code = d.exit_code;
        att.last_pytest_duration_ms = d.duration_ms;
      }
    }
  } else if (t === "attempt_finished") {
    const akey = `${d.task_id}:${d.attempt}`;
    const att = ns.attempts[akey];
    const st = d.outcome === "passed" ? "passed" : "failed";
    if (!att) {
      ns.attempts[akey] = {
        task_id: d.task_id,
        attempt: d.attempt,
        worker_id: d.worker_id ?? null,
        started_t_ms: Math.max(0, t_ms - d.duration_ms),
        ended_t_ms: t_ms,
        status: st,
        passed_count: d.passed_count,
        failed_count: d.failed_count,
        cost_usd: 0,
        input_tokens: 0,
        output_tokens: 0,
        duration_ms: d.duration_ms,
        pytest_exit_code: null,
        last_pytest_duration_ms: null,
        call_ids: [],
      };
    } else {
      att.ended_t_ms = t_ms;
      att.status = st;
      att.passed_count = d.passed_count;
      att.failed_count = d.failed_count;
      att.duration_ms = d.duration_ms;
    }
    if (ns.tasks[d.task_id]) {
      ns.tasks[d.task_id].attempts_used = Math.max(ns.tasks[d.task_id].attempts_used, d.attempt);
    }
  } else if (t === "retry_scheduled") {
    const lane = findLane(ns, d.worker_id);
    if (lane) lane.retry_flash_until_t_ms = t_ms + 1500;
  } else if (t === "task_finished") {
    const task = ns.tasks[d.task_id];
    if (task) {
      task.status = d.status;
      task.verified = Boolean(d.verified);
      task.attempts_used = Math.max(task.attempts_used, d.attempts_used);
      task.last_passed_count = d.passed;
      task.total_cost_usd = r8(d.total_cost_usd);
      task.total_tokens = d.total_tokens;
      task.ended_t_ms = t_ms;
      task.duration_ms = d.duration_ms;
      if (task.started_t_ms === null) task.started_t_ms = Math.max(0, t_ms - d.duration_ms);
    }
    const lane = findLane(ns, d.worker_id);
    if (lane) {
      if (d.verified) {
        if (!lane.completed_tasks.includes(d.task_id)) lane.completed_tasks.push(d.task_id);
      } else {
        if (!lane.failed_tasks.includes(d.task_id)) lane.failed_tasks.push(d.task_id);
      }
      lane.last_task_verified = Boolean(d.verified);
      lane.current_task_id = null;
      lane.phase = "idle";
      openLaneSegment(ns, d.worker_id, t_ms, "idle", lane.status);
    }
    let sumDur = 0;
    for (const tk of Object.values(ns.tasks)) {
      sumDur += Number(tk.duration_ms ?? 0);
    }
    ns.sum_task_durations_ms = sumDur;
  } else if (t === "cost_updated") {
    const byModel: Record<string, number> = {};
    for (const [k, v] of Object.entries(d.cost_by_model as Record<string, number>)) {
      byModel[k] = r8(v);
    }
    ns.cost = {
      cost_usd_total: r8(d.cost_usd_total),
      cost_by_model: byModel,
      tokens: { ...d.tokens },
      llm_calls: d.llm_calls,
      exact_cost_ratio: r8(d.exact_cost_ratio),
      budget_usd: r8(d.budget_usd),
      active_llm_limit: d.active_llm_limit,
    };
  } else if (t === "review_started") {
    ns.review.active = true;
    ns.review.total_to_review = d.candidate_task_ids.length;
    ns.review.total_reviewed = 0;
    ns.review.clean_room_ok = 0;
  } else if (t === "review_task_result") {
    ns.review_by_task[d.task_id] = {
      ok: Boolean(d.clean_room_ok),
      passed: d.clean_room_passed,
      duration_ms: d.duration_ms,
    };
    ns.review.total_reviewed += 1;
    if (d.clean_room_ok) {
      ns.review.clean_room_ok += 1;
    } else if (ns.tasks[d.task_id]) {
      ns.tasks[d.task_id].verified = false;
      ns.tasks[d.task_id].status = "failed";
      ns.tasks[d.task_id].last_passed_count = d.clean_room_passed;
    }
  } else if (t === "review_completed") {
    ns.review.active = false;
    ns.review.clean_room_ok = d.clean_room_ok_tasks;
    ns.review.orchestrator_summary = d.orchestrator_summary ?? null;
    ns.review.root_causes = structuredClone(d.root_causes);
    ns.review.duration_ms = d.duration_ms;
  } else if (t === "run_completed") {
    ns.status = d.status;
    ns.stage = d.status === "completed" ? "done" : d.status;
    ns.wall_time_ms = d.wall_time_ms;
    ns.sum_task_durations_ms = d.sum_task_durations_ms;
    ns.speedup_vs_sum = r8(d.speedup_vs_sum);
    ns.totals = {
      status: d.status,
      wall_time_ms: d.wall_time_ms,
      sum_task_durations_ms: d.sum_task_durations_ms,
      speedup_vs_sum: r8(d.speedup_vs_sum),
      checks_passed: d.checks_passed,
      tasks_verified: d.tasks_verified,
      task_count: d.task_count,
      first_pass_tasks: d.first_pass_tasks,
      retries_used: d.retries_used,
      retry_success_tasks: d.retry_success_tasks,
      cost_usd: r8(d.cost_usd),
      tokens: { ...d.tokens },
      llm_calls: d.llm_calls,
      events_sha256: d.events_sha256,
    };
    for (const segs of Object.values(ns.lane_segments)) {
      if (segs.length > 0 && segs[segs.length - 1].to_t_ms === null) {
        segs[segs.length - 1].to_t_ms = t_ms;
      }
    }
  }

  const logEntry = formatLogLine(ev);
  if (logEntry) {
    ns.log.push(logEntry);
    if (ns.log.length > 300) ns.log = ns.log.slice(-300);
  }
  const tickerItem = formatTickerItem(ev);
  if (tickerItem) {
    ns.ticker.push(tickerItem);
    if (ns.ticker.length > 20) ns.ticker = ns.ticker.slice(-20);
  }

  return ns;
}

export function foldEvents(events: RunEnvelope[], base?: RunState): RunState {
  // A keyframe or a previously rendered frame may still reference the base.
  const st = base ? structuredClone(base) : initialState();
  for (const ev of events) {
    applyEventInPlace(st, ev);
  }
  return st;
}
