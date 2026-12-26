import type { TaskInspector } from "../transport/types";

/**
 * Filter a TaskInspector payload to a replay clock timestamp so scrubbing backward
 * never leaks future attempts, code, or clean-room review results.
 */
export function filterInspectorAtTime(inspector: TaskInspector, clockMs: number): TaskInspector {
  const filteredAttempts = inspector.attempts
    .filter((a) => a.started_t_ms === null || a.started_t_ms <= clockMs)
    .map((a) => {
      if (a.ended_t_ms !== null && a.ended_t_ms > clockMs) {
        return {
          ...a,
          status: "in_progress" as const,
          outcome: null,
          checks: [],
          pytest_output: "",
          pytest_exit_code: null,
          ended_t_ms: null,
        };
      }
      return a;
    });

  const lastEnded = filteredAttempts.reduce((acc, a) => Math.max(acc, a.ended_t_ms ?? 0), 0);
  const showReview = inspector.review !== null && filteredAttempts.length === inspector.attempts.length && clockMs >= lastEnded;

  return {
    ...inspector,
    attempts: filteredAttempts,
    review: showReview ? inspector.review : null,
  };
}
