import { applyEvent, foldEvents, initialState } from "../state/reducer";
import type { RunEnvelope, RunState } from "../state/types";

export type ReplaySpeed = "0.5" | "1" | "2" | "4" | "fit45";

/**
 * Fast-forward `events` from `startIdx` up to `targetMs` (inclusive),
 * skipping superseded intermediate `worker_progress` ticks so 10,000-event
 * runs seek in <3ms instead of deep-cloning 10,000 times.
 */
function advanceEvents(
  startState: RunState,
  events: RunEnvelope[],
  startIdx: number,
  targetMs: number
): { state: RunState; nextIdx: number; lastEv: RunEnvelope | null } {
  let endIdx = startIdx;
  while (endIdx < events.length && events[endIdx].t_ms <= targetMs) {
    endIdx += 1;
  }

  // Find the last worker_progress index per worker_id in [startIdx, endIdx)
  // so we only apply the final progress tick for each worker before targetMs.
  const lastProgByWorker = new Map<string, number>();
  for (let i = startIdx; i < endIdx; i++) {
    const ev = events[i];
    if (ev.type === "worker_progress") {
      const wid = String(ev.data?.worker_id || "");
      lastProgByWorker.set(wid, i);
    }
  }

  let st = startState;
  let lastEv: RunEnvelope | null = null;
  for (let i = startIdx; i < endIdx; i++) {
    const ev = events[i];
    if (ev.type === "worker_progress") {
      const wid = String(ev.data?.worker_id || "");
      if (lastProgByWorker.get(wid) !== i) {
        // Keep last_seq contiguous without deep-cloning RunState
        if (ev.seq === st.last_seq + 1) {
          st = { ...st, last_seq: ev.seq, t_ms: Math.max(st.t_ms, ev.t_ms) };
        }
        continue;
      }
    }
    st = applyEvent(st, ev);
    lastEv = ev;
  }

  return { state: st, nextIdx: endIdx, lastEv };
}

export function buildStateAt(events: RunEnvelope[], targetMs: number): RunState {
  return advanceEvents(initialState(), events, 0, targetMs).state;
}

export function effectivePlaybackRate(speed: ReplaySpeed, durationMs: number): number {
  if (speed === "fit45") {
    return durationMs > 0 ? durationMs / 45000 : 1;
  }
  return Number(speed);
}

export function findNextRetryMs(events: RunEnvelope[], currentMs: number): number | null {
  for (const ev of events) {
    if (ev.type === "retry_scheduled" && ev.t_ms > currentMs + 50) {
      return ev.t_ms;
    }
  }
  for (const ev of events) {
    if (ev.type === "retry_scheduled") return ev.t_ms;
  }
  return null;
}

export interface ReplayCallbacks {
  onState: (state: RunState, clockMs: number, lastEvent: RunEnvelope | null) => void;
  onPlayChange: (playing: boolean) => void;
}

interface Keyframe {
  tMs: number;
  nextIdx: number;
  state: RunState;
}

export class ReplayEngine {
  readonly events: RunEnvelope[];
  readonly durationMs: number;
  private cb: ReplayCallbacks;
  private playing = false;
  private speed: ReplaySpeed = "1";
  private clockMs = 0;
  private appliedIdx = 0;
  private state: RunState = initialState();
  private rafId: number | null = null;
  private seekRafId: number | null = null;
  private pendingSeekMs: number | null = null;
  private lastPerfMs = 0;
  private keyframes: Keyframe[] = [];

  constructor(events: RunEnvelope[], cb: ReplayCallbacks) {
    this.events = events;
    this.durationMs = events.length > 0 ? events[events.length - 1].t_ms : 0;
    this.cb = cb;
    this.buildKeyframes();
  }

  private buildKeyframes(): void {
    // Precompute ~12 evenly-spaced keyframes (skipping superseded worker_progress)
    // so seeking anywhere on a 10+ minute run is O(1) instant.
    this.keyframes = [{ tMs: 0, nextIdx: 0, state: initialState() }];
    if (this.events.length < 40 || this.durationMs <= 0) return;

    const bucketCount = 12;
    let curState = initialState();
    let curIdx = 0;
    for (let b = 1; b <= bucketCount; b++) {
      const targetT = Math.round((this.durationMs * b) / bucketCount);
      const res = advanceEvents(curState, this.events, curIdx, targetT);
      curState = res.state;
      curIdx = res.nextIdx;
      this.keyframes.push({ tMs: targetT, nextIdx: curIdx, state: curState });
    }
  }

  getClockMs(): number {
    return this.clockMs;
  }

  getSpeed(): ReplaySpeed {
    return this.speed;
  }

  getEffectiveRate(): number {
    return effectivePlaybackRate(this.speed, this.durationMs);
  }

  isPlaying(): boolean {
    return this.playing;
  }

  setSpeed(speed: ReplaySpeed): void {
    this.speed = speed;
  }

  /** Coalesced 60fps seek for smooth range-slider dragging */
  seekSmooth(targetMs: number): void {
    this.pendingSeekMs = targetMs;
    if (this.seekRafId !== null) return;
    this.seekRafId = requestAnimationFrame(() => {
      this.seekRafId = null;
      if (this.pendingSeekMs !== null) {
        const ms = this.pendingSeekMs;
        this.pendingSeekMs = null;
        this.seek(ms);
      }
    });
  }

  seek(targetMs: number): void {
    const clamped = Math.max(0, Math.min(this.durationMs, Math.round(targetMs)));
    this.clockMs = clamped;

    // Pick nearest keyframe <= clamped (or current state if seeking forward and closer)
    let baseState = this.keyframes[0].state;
    let baseIdx = this.keyframes[0].nextIdx;
    for (const kf of this.keyframes) {
      if (kf.tMs <= clamped) {
        baseState = kf.state;
        baseIdx = kf.nextIdx;
      } else {
        break;
      }
    }
    if (this.appliedIdx >= baseIdx && this.appliedIdx <= this.events.length) {
      const curT = this.appliedIdx > 0 ? this.events[this.appliedIdx - 1].t_ms : 0;
      if (curT <= clamped) {
        baseState = this.state;
        baseIdx = this.appliedIdx;
      }
    }

    const res = advanceEvents(baseState, this.events, baseIdx, clamped);
    this.state = res.state;
    this.appliedIdx = res.nextIdx;
    this.cb.onState(this.state, this.clockMs, res.lastEv);
  }

  play(): void {
    if (this.playing) return;
    if (this.clockMs >= this.durationMs && this.durationMs > 0) {
      this.seek(0);
    }
    this.playing = true;
    this.lastPerfMs = performance.now();
    this.cb.onPlayChange(true);
    this.tick(this.lastPerfMs);
  }

  pause(): void {
    if (!this.playing) return;
    this.playing = false;
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    this.cb.onPlayChange(false);
  }

  destroy(): void {
    this.pause();
    if (this.seekRafId !== null) {
      cancelAnimationFrame(this.seekRafId);
      this.seekRafId = null;
    }
  }

  private tick = (nowPerf: number): void => {
    if (!this.playing) return;
    const dtWall = Math.max(0, Math.min(200, nowPerf - this.lastPerfMs));
    this.lastPerfMs = nowPerf;
    const rate = this.getEffectiveRate();
    this.clockMs = Math.min(this.durationMs, this.clockMs + dtWall * rate);

    const res = advanceEvents(this.state, this.events, this.appliedIdx, this.clockMs);
    this.state = res.state;
    this.appliedIdx = res.nextIdx;

    this.cb.onState(this.state, Math.round(this.clockMs), res.lastEv);

    if (this.clockMs >= this.durationMs) {
      this.pause();
      return;
    }
    this.rafId = requestAnimationFrame(this.tick);
  };
}

export function foldAll(events: RunEnvelope[]): RunState {
  return foldEvents(events);
}
