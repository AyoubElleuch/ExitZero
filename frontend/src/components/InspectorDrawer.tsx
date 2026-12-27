import React, { useEffect, useState } from "react";
import { useHudStore } from "../state/store";
import type { DataSource, OverviewInspector, TaskInspector } from "../transport/types";
import { formatDurationMs, formatUsd } from "../utils/format";
import { downloadMarkdownReport } from "../utils/exportReport";
import { filterInspectorAtTime } from "../utils/inspectorFilter";

type TaskTab = "code" | "diff" | "pytest" | "prompt" | "review";

export const InspectorDrawer: React.FC<{ dataSource: DataSource }> = ({ dataSource }) => {
  const selected = useHudStore((s) => s.selectedInspector);
  const closeInspector = useHudStore((s) => s.closeInspector);
  const runState = useHudStore((s) => s.runState);
  const hudMode = useHudStore((s) => s.hudMode);
  const replayClockMs = useHudStore((s) => s.replayClockMs);
  const replaySlug = useHudStore((s) => s.replaySlug);

  const [taskData, setTaskData] = useState<TaskInspector | null>(null);
  const [overviewData, setOverviewData] = useState<OverviewInspector | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [tab, setTab] = useState<TaskTab>("code");
  const [attIdx, setAttIdx] = useState<number>(0);
  const [err, setErr] = useState<string | null>(null);

  const runKey = hudMode === "static-replay" ? replaySlug || runState.run_id : runState.run_id;

  useEffect(() => {
    if (!selected || !runKey) return;
    let cancelled = false;
    setErr(null);
    setTaskData(null);
    setOverviewData(null);
    setLoading(true);

    const load = async (isPoll = false) => {
      try {
        if (selected.kind === "task" && selected.taskId) {
          const data = await dataSource.getTaskInspector(runKey, selected.taskId);
          if (!cancelled) {
            setTaskData(data);
            setOverviewData(null);
            if (!isPoll) {
              if (selected.attempt && selected.attempt >= 1 && selected.attempt <= data.attempts.length) {
                setAttIdx(selected.attempt - 1);
              } else {
                setAttIdx(Math.max(0, data.attempts.length - 1));
              }
            }
          }
        } else {
          const data = await dataSource.getOverviewInspector(runKey);
          if (!cancelled) {
            setOverviewData(data);
            setTaskData(null);
          }
        }
      } catch (e) {
        if (!cancelled) setErr(String(e));
      } finally {
        if (!cancelled && !isPoll) setLoading(false);
      }
    };

    load(false);

    // Poll every 1s only when inspecting an active live run
    let timer: number | null = null;
    if (hudMode === "live" && runState.status === "running") {
      timer = window.setInterval(() => load(true), 1000);
    }
    return () => {
      cancelled = true;
      if (timer !== null) window.clearInterval(timer);
    };
  }, [selected, runKey, hudMode, runState.status, dataSource]);

  if (!selected) return null;

  const effectiveTask =
    taskData && hudMode !== "live" ? filterInspectorAtTime(taskData, replayClockMs) : taskData;
  const activeAttempt =
    effectiveTask && effectiveTask.attempts.length > 0
      ? effectiveTask.attempts[Math.min(attIdx, effectiveTask.attempts.length - 1)]
      : null;

  return (
    <div className="inspector-backdrop" onClick={closeInspector}>
      <div className="inspector-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="inspector-header">
          <div>
            <div style={{ fontSize: 14, fontWeight: 700 }}>
              {selected.kind === "task"
                ? `${effectiveTask?.title || selected.taskId} (${effectiveTask?.tag || ""})`
                : `Run Overview · ${runState.run_id || "—"}`}
            </div>
            <div style={{ fontSize: 11, color: "var(--text-secondary)", marginTop: 2 }}>
              {selected.kind === "task"
                ? `task_id: ${selected.taskId} · ${effectiveTask?.attempts.length ?? 0} attempt(s)`
                : `status: ${runState.status} · stage: ${runState.stage}`}
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            {runState.run_id && (
              <button
                className="pill-btn active"
                onClick={() => downloadMarkdownReport(runState)}
                title="Download clean Markdown report (.md)"
              >
                ↓ REPORT (.md)
              </button>
            )}
            {runKey && (
              <a
                href={dataSource.getEventsDownloadUrl(runKey)}
                download
                className="pill-btn"
                style={{ textDecoration: "none" }}
              >
                ↓ events.jsonl
              </a>
            )}
            <button className="pill-btn" onClick={closeInspector}>
              ESC
            </button>
          </div>
        </div>

        {selected.kind === "task" && (
          <div className="inspector-tabs">
            {(["code", "diff", "pytest", "prompt", "review"] as TaskTab[]).map((t) => (
              <button key={t} className={`pill-btn ${tab === t ? "active" : ""}`} onClick={() => setTab(t)}>
                {t === "pytest" ? "TESTS" : t.toUpperCase()}
              </button>
            ))}
            {effectiveTask && effectiveTask.attempts.length > 1 && (
              <div style={{ marginLeft: "auto", display: "flex", gap: 4 }}>
                {effectiveTask.attempts.map((a, i) => (
                  <button
                    key={a.attempt}
                    className={`pill-btn ${i === Math.min(attIdx, effectiveTask.attempts.length - 1) ? "active" : ""}`}
                    onClick={() => setAttIdx(i)}
                  >
                    R{a.attempt} ({a.passed_count}/4)
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="inspector-body">
          {err && <div style={{ color: "var(--red)", marginBottom: 10 }}>{err}</div>}

          {loading && !err && selected.kind === "task" && (
            <div>
              <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
                <div className="ez-skel" style={{ width: 92, height: 12 }} />
                <div className="ez-skel" style={{ width: 84, height: 12 }} />
                <div className="ez-skel" style={{ width: 64, height: 12 }} />
                <div className="ez-skel" style={{ width: 110, height: 12 }} />
              </div>
              <div className="ez-skel-block">
                {[58, 86, 74, 92, 46, 82, 68, 95, 52, 78, 63, 40].map((pct, i) => (
                  <div key={i} className="ez-skel" style={{ width: `${pct}%`, height: 10 }} />
                ))}
              </div>
            </div>
          )}

          {loading && !err && selected.kind === "overview" && (
            <div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 14 }}>
                <div className="ez-skel" style={{ width: "55%", height: 12 }} />
                <div className="ez-skel" style={{ width: "42%", height: 12 }} />
              </div>
              <div className="ez-skel-block">
                {[70, 62, 78, 54, 68, 72, 60, 66].map((pct, i) => (
                  <div key={i} className="ez-skel-row">
                    <div className="ez-skel" style={{ width: `${pct * 0.5}%`, height: 10 }} />
                    <div className="ez-skel" style={{ width: "24%", height: 10 }} />
                  </div>
                ))}
              </div>
            </div>
          )}

          {!loading && selected.kind === "task" && !effectiveTask && !err && (
            <div style={{ color: "var(--text-dim)" }}>No recorded data for this task yet.</div>
          )}

          {!loading && selected.kind === "task" && effectiveTask && (
            <>
              {!activeAttempt ? (
                <div style={{ color: "var(--text-dim)" }}>No completed attempt yet at this timestamp.</div>
              ) : (
                <>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 12, fontSize: 11, color: "var(--text-secondary)", marginBottom: 10 }}>
                    <span>worker: <strong>{activeAttempt.worker_id || "—"}</strong></span>
                    <span>outcome: <strong>{activeAttempt.outcome || activeAttempt.status}</strong></span>
                    <span>exit: <strong>{activeAttempt.pytest_exit_code ?? "—"}</strong></span>
                    <span>cost: <strong>{formatUsd(activeAttempt.cost_usd)}</strong></span>
                    <span>req: <code>{activeAttempt.provider_request_id || "—"}</code></span>
                  </div>

                  {tab === "code" && (
                    <pre className="code-block">{activeAttempt.code || "(no code extracted)"}</pre>
                  )}

                  {tab === "diff" && (
                    <pre className="code-block">
                      {(activeAttempt.diff_from_prev || "(no diff available)").split("\n").map((line, i) => {
                        const cls = line.startsWith("+")
                          ? "diff-add"
                          : line.startsWith("-")
                          ? "diff-del"
                          : line.startsWith("@@")
                          ? "diff-hunk"
                          : "";
                        return (
                          <span key={i} className={cls}>
                            {line}
                            {"\n"}
                          </span>
                        );
                      })}
                    </pre>
                  )}

                  {tab === "pytest" && (
                    <>
                      <div style={{ marginBottom: 10 }}>
                        {activeAttempt.checks.map((chk) => (
                          <div key={chk.test_name} style={{ display: "flex", justifyContent: "space-between", padding: "3px 0", borderBottom: "1px solid var(--border-hairline)" }}>
                            <span style={{ color: chk.outcome === "passed" ? "var(--emerald)" : "var(--red)" }}>
                              {chk.outcome === "passed" ? "✓" : "✗"} {chk.test_name}
                            </span>
                            <span style={{ color: "var(--text-dim)" }}>{chk.duration_ms}ms</span>
                          </div>
                        ))}
                      </div>
                      <pre className="code-block">{activeAttempt.pytest_output || "(test runner did not run)"}</pre>
                    </>
                  )}

                  {tab === "prompt" && (
                    <>
                      <div style={{ fontSize: 11, color: "var(--text-secondary)", marginBottom: 6 }}>
                        Tokens: in={activeAttempt.tokens.input} · cached={activeAttempt.tokens.cached_input} · out={activeAttempt.tokens.output} · reasoning={activeAttempt.tokens.reasoning} · {activeAttempt.cost_source}
                      </div>
                      <pre className="code-block">{activeAttempt.prompt}</pre>
                    </>
                  )}

                  {tab === "review" && (
                    effectiveTask.review ? (
                      <>
                        <div style={{ marginBottom: 8, color: effectiveTask.review.clean_room_ok ? "var(--emerald)" : "var(--red)" }}>
                          Clean-room verdict: <strong>{effectiveTask.review.clean_room_ok ? "PASSED (4/4)" : "FAILED"}</strong> · exit={effectiveTask.review.exit_code} · {effectiveTask.review.duration_ms}ms
                        </div>
                        <pre className="code-block">{effectiveTask.review.output || "(no review output)"}</pre>
                      </>
                    ) : (
                      <div style={{ color: "var(--text-dim)" }}>No clean-room review recorded for this task yet.</div>
                    )
                  )}
                </>
              )}
            </>
          )}

          {!loading && selected.kind === "overview" && (
            <div>
              <div style={{ marginBottom: 12, fontSize: 11.5, color: "var(--text-secondary)", lineHeight: 1.6 }}>
                <div>Wall time: <strong>{formatDurationMs(runState.wall_time_ms ?? runState.t_ms)}</strong> · Sum tasks: <strong>{formatDurationMs(runState.sum_task_durations_ms)}</strong></div>
                <div>Cost: <strong>{formatUsd(runState.cost.cost_usd_total)}</strong> · Calls: <strong>{runState.cost.llm_calls}</strong></div>
                {overviewData?.provenance?.events_sha256_raw_prefix && (
                  <div style={{ marginTop: 4 }}>
                    Raw events SHA-256: <code>{overviewData.provenance.events_sha256_raw_prefix}</code>
                  </div>
                )}
                {overviewData?.provenance?.exported_events_sha256 && (
                  <div>
                    Exported events SHA-256: <code>{overviewData.provenance.exported_events_sha256}</code>
                  </div>
                )}
              </div>

              {runState.plan && (
                <>
                  <div className="panel-title" style={{ marginBottom: 6 }}>LPT Scheduler Queue Order</div>
                  <pre className="code-block" style={{ marginBottom: 12 }}>
                    {JSON.stringify(runState.plan.queue_order, null, 2)}
                  </pre>
                </>
              )}

              <div className="panel-title" style={{ marginBottom: 6 }}>Tasks Summary</div>
              {Object.values(runState.tasks).map((t) => (
                <div key={t.task_id} style={{ display: "flex", justifyContent: "space-between", padding: "4px 0", borderBottom: "1px solid var(--border-hairline)", fontSize: 11 }}>
                  <span style={{ color: t.verified ? "var(--emerald)" : t.status === "failed" ? "var(--red)" : "var(--text-secondary)" }}>
                    {t.task_id} [{t.tag}]
                  </span>
                  <span style={{ color: "var(--text-dim)" }}>
                    {t.last_passed_count}/4 · a{t.attempts_used} · {formatDurationMs(t.duration_ms)} · {formatUsd(t.total_cost_usd)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
