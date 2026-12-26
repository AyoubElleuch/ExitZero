import { applyEvent, foldEvents, initialState } from "../state/reducer";
import type { RunEnvelope, RunState } from "../state/types";

export type ReplaySpeed = "0.5" | "1" | "2" | "4" | "fit45";

export function buildStateAt(events: RunEnvelope[], targetMs: number): RunState {
  let st = initialState();
  for (const ev of events) {
    if (ev.t_ms > targetMs) break;
    st = applyEvent(st, ev);
  }
  return st;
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
  private lastPerfMs = 0;

  constructor(events: RunEnvelope[], cb: ReplayCallbacks) {
    this.events = events;
    this.durationMs = events.length > 0 ? events[events.length - 1].t_ms : 0;
    this.cb = cb;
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

  seek(targetMs: number): void {
    const clamped = Math.max(0, Math.min(this.durationMs, Math.round(targetMs)));
    this.clockMs = clamped;
    this.state = buildStateAt(this.events, clamped);
    let idx = 0;
    let lastEv: RunEnvelope | null = null;
    while (idx < this.events.length && this.events[idx].t_ms <= clamped) {
      lastEv = this.events[idx];
      idx += 1;
    }
    this.appliedIdx = idx;
    this.cb.onState(this.state, this.clockMs, lastEv);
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
  }

  private tick = (nowPerf: number): void => {
    if (!this.playing) return;
    const dtWall = Math.max(0, Math.min(200, nowPerf - this.lastPerfMs));
    this.lastPerfMs = nowPerf;
    const rate = this.getEffectiveRate();
    this.clockMs = Math.min(this.durationMs, this.clockMs + dtWall * rate);

    let lastEv: RunEnvelope | null = null;
    while (this.appliedIdx < this.events.length && this.events[this.appliedIdx].t_ms <= this.clockMs) {
      const ev = this.events[this.appliedIdx];
      this.state = applyEvent(this.state, ev);
      lastEv = ev;
      this.appliedIdx += 1;
    }

    this.cb.onState(this.state, Math.round(this.clockMs), lastEv);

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
