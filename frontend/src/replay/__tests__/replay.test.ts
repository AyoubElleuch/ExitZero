import { describe, expect, it } from "vitest";
import golden from "../../../../tests/fixtures/reducer_golden.json";
import { foldEvents } from "../../state/reducer";
import type { RunEnvelope } from "../../state/types";
import { buildStateAt, effectivePlaybackRate, findNextRetryMs } from "../ReplayEngine";

describe("ReplayEngine determinism", () => {
  const events = golden.events as unknown as RunEnvelope[];
  const durationMs = events[events.length - 1].t_ms;

  it("buildStateAt matches sequential fold at 10 sample timestamps", () => {
    for (let i = 0; i <= 10; i++) {
      const t = Math.floor((durationMs * i) / 10);
      const expected = foldEvents(events.filter((e) => e.t_ms <= t));
      expect(buildStateAt(events, t)).toEqual(expected);
    }
  });

  it("computes FIT 45s rate and locates retry timestamps", () => {
    expect(effectivePlaybackRate("fit45", 90000)).toBeCloseTo(2.0, 5);
    const retryT = findNextRetryMs(events, 0);
    expect(retryT).toBe(620);
  });
});
