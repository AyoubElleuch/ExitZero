import { describe, expect, it } from "vitest";
import golden from "../../../../tests/fixtures/reducer_golden.json";
import { applyEvent, initialState } from "../../state/reducer";
import type { RunEnvelope, RunState } from "../../state/types";
import { buildStateAt, effectivePlaybackRate, findNextRetryMs, ReplayEngine } from "../ReplayEngine";

describe("ReplayEngine determinism", () => {
  const events = golden.events as unknown as RunEnvelope[];
  const durationMs = events[events.length - 1].t_ms;

  it("buildStateAt matches sequential fold at 10 sample timestamps", () => {
    for (let i = 0; i <= 10; i++) {
      const t = Math.floor((durationMs * i) / 10);
      const expected = events.filter((e) => e.t_ms <= t).reduce(applyEvent, initialState());
      expect(buildStateAt(events, t)).toEqual(expected);
    }
  });

  it("preserves keyframes and previously emitted states across forward and backward seeks", () => {
    const frames: RunState[] = [];
    const replay = new ReplayEngine(events, {
      onState: (state) => frames.push(state),
      onPlayChange: () => {},
    });
    const times = [620, 700, durationMs, 0, 620, durationMs];
    for (const t of times) replay.seek(t);
    replay.destroy();
    times.forEach((t, i) => expect(frames[i]).toEqual(buildStateAt(events, t)));
    expect(frames[2]).toEqual(golden.expected);
  });

  it("checks sequence gaps even on superseded progress ticks", () => {
    const progress = { ...events[0], type: "worker_progress", data: { worker_id: "exec-01" } };
    expect(() => buildStateAt([{ ...progress, seq: 2 }, progress], 0)).toThrow("Non-contiguous");
  });

  it("computes FIT 45s rate and locates retry timestamps", () => {
    expect(effectivePlaybackRate("fit45", 90000)).toBeCloseTo(2.0, 5);
    const retryT = findNextRetryMs(events, 0);
    expect(retryT).toBe(620);
  });
});
