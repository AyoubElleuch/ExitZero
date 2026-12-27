"""Measure client-observed generation windows without pretending SSE chunks are tokens."""
from __future__ import annotations

import math
import statistics
import time
from dataclasses import dataclass
from typing import Any, Optional

# A single process-relative monotonic clock lets concurrent calls share a timeline.
_ORIGIN = time.perf_counter()
_MIN_STREAM_SPREAD_MS = 100.0


def monotonic_ms() -> float:
    return (time.perf_counter() - _ORIGIN) * 1000.0


def reported_output_tokens(value: Any) -> Optional[int]:
    """Only a provider-reported nonnegative integer is a token count."""
    return value if type(value) is int and value >= 0 else None


@dataclass
class DeltaWindow:
    first_ms: Optional[float] = None
    last_ms: Optional[float] = None
    deltas: int = 0

    def observe(self, now: float) -> None:
        if self.first_ms is None:
            self.first_ms = now
        self.last_ms = now
        self.deltas += 1

    def as_dict(self) -> dict[str, Any]:
        return {'first_ms': self.first_ms, 'last_ms': self.last_ms, 'deltas': self.deltas}


class StreamMeasurement:
    def __init__(self, streamed: bool) -> None:
        self.started_ms = monotonic_ms()
        self.streamed = streamed
        self.generated = DeltaWindow()
        self.content = DeltaWindow()
        self.reasoning = DeltaWindow()
        self.unobserved_output = False
        self.ambiguous_output_usage = False

    def observe(self, content: str, reasoning: str) -> None:
        # Role, finish, usage, empty deltas and SSE keepalives must not advance timing.
        if not content and not reasoning:
            return
        now = monotonic_ms()
        self.generated.observe(now)
        if content:
            self.content.observe(now)
        if reasoning:
            self.reasoning.observe(now)

    def qualify_reasoning_usage(self, output: Any, details: Any) -> None:
        """A mixed reasoning/content window needs a valid provider breakdown.

        Without one, completion_tokens may exclude reasoning on compatible APIs.
        An observed reasoning delta does not prove which tokens were included.
        """
        count = reported_output_tokens(output)
        if details is None:
            self.ambiguous_output_usage = bool(self.reasoning.deltas)
            return
        if not isinstance(details, dict):
            self.ambiguous_output_usage = True
            return
        if "reasoning_tokens" not in details:
            self.ambiguous_output_usage = bool(self.reasoning.deltas)
            return
        reasoning = reported_output_tokens(details["reasoning_tokens"])
        if reasoning is None or count is None or reasoning > count:
            self.ambiguous_output_usage = True
        elif self.reasoning.deltas and (reasoning == 0 or (self.content.deltas and reasoning == count)):
            self.ambiguous_output_usage = True
        elif reasoning > 0 and not self.reasoning.deltas:
            self.unobserved_output = True

    def finish(self, output: Any, terminal: bool) -> dict[str, Any]:
        ended_ms = monotonic_ms()
        count = reported_output_tokens(output)
        duration = max(0.0, ended_ms - self.started_ms)
        spread = ((self.generated.last_ms or 0.0) - (self.generated.first_ms or 0.0)) if self.generated.deltas else 0.0
        if count is None:
            status = 'missing_usage'
        elif not terminal:
            status = 'incomplete_stream'
        elif not self.streamed:
            status = 'non_streaming'
        elif self.unobserved_output:
            status = 'unobserved_output'
        elif self.ambiguous_output_usage:
            status = 'ambiguous_output_usage'
        elif count < 2 or self.generated.deltas < 2:
            status = 'insufficient_samples'
        elif spread < _MIN_STREAM_SPREAD_MS:
            # Genuine very short streams and buffered transport are indistinguishable.
            status = 'buffered_or_too_short'
        else:
            status = 'observed'
        return {
            'status': status,
            'streamed': self.streamed,
            'provider_output_tokens': count,
            'request_started_ms': self.started_ms,
            'response_ended_ms': ended_ms,
            'generated': self.generated.as_dict(),
            'content': self.content.as_dict(),
            'reasoning': self.reasoning.as_dict(),
            # SSE messages may carry multiple tokens. Do not subtract an invented
            # first token or call this exact engine decode throughput.
            'observed_stream_tps': round(count * 1000.0 / spread, 3) if status == 'observed' else None,
            'effective_output_tps': round(count * 1000.0 / duration, 3) if count is not None and terminal and duration > 0 and not self.ambiguous_output_usage else None,
        }


def aggregate_stream_measurements(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate only qualified executor calls from one run's shared monotonic clock.

    Sum reported output counts over the union of active generation intervals, not
    the mean of per-request ratios. Overlapping streams thus count as concurrent
    output. Unqualified calls are excluded and coverage is always explicit.
    """
    intervals: list[tuple[float, float]] = []
    rates: list[float] = []
    tokens = 0
    for call in calls:
        timing = call.get('stream_timing') or {}
        if timing.get('status') != 'observed' or not call.get('ok', False):
            continue
        gen = timing.get('generated') or {}
        a, b = gen.get('first_ms'), gen.get('last_ms')
        count = reported_output_tokens(timing.get('provider_output_tokens'))
        if count is None or count < 2 or not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or not math.isfinite(a) or not math.isfinite(b) or b - a < _MIN_STREAM_SPREAD_MS:
            continue
        intervals.append((a, b)); tokens += count
        rates.append(count * 1000.0 / (b - a))
    union_ms = 0.0
    if intervals:
        a, b = sorted(intervals)[0]
        for start, end in sorted(intervals)[1:]:
            if start <= b:
                b = max(b, end)
            else:
                union_ms += b - a; a, b = start, end
        union_ms += b - a
    return {
        'measured_calls': len(intervals), 'total_calls': len(calls),
        'measured_output_tokens': tokens if intervals else None,
        'active_stream_ms': round(union_ms, 3) if intervals else None,
        'median_stream_tps': round(statistics.median(rates), 3) if rates else None,
        'aggregate_stream_tps': round(tokens * 1000.0 / union_ms, 3) if union_ms > 0 else None,
    }
