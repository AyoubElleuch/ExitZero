"""Async OpenAI-compatible LLM client with SSE streaming, AIMD concurrency, and exact cost math."""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import urlsplit

import httpx

from backend.config import Settings
from backend.models_cfg import ModelProfile, ModelRegistry
from backend.stream_metrics import StreamMeasurement, reported_output_tokens

_SECRET_RE = re.compile(r"(?:sk-or-v1-[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{12,}|vck_[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]{8,})")

REMOVABLE_PARAMS: tuple[str, ...] = (
    "prompt_cache_options",
    "stream_options",
    "usage",
    "response_format",
    "temperature",
    "top_p",
)


def sanitize_error_text(text: str, extra_secrets: Optional[list[str]] = None) -> str:
    """Strip API keys and Bearer tokens from any error text before logging/persisting."""
    out = _SECRET_RE.sub("<REDACTED>", text or "")
    for secret in extra_secrets or []:
        if secret and len(secret) >= 6:
            out = out.replace(secret, "<REDACTED>")
    return out


class _HttpStatusError(Exception):
    def __init__(self, status_code: int, body: str, headers: dict[str, str]) -> None:
        super().__init__(f"HTTP {status_code}: {body[:200]}")
        self.status_code = status_code
        self.body = body
        self.headers = headers


@dataclass
class CallResult:
    ok: bool
    content: str
    error_summary: Optional[str]
    status_code: Optional[int]
    call_id: str
    tokens: dict[str, int]
    cost_usd: float
    cost_source: str
    latency_ms: int
    ttft_ms: Optional[int]
    provider_request_id: Optional[str]
    finish_reason: Optional[str]
    http_retries: int
    param_fallbacks: list[str] = field(default_factory=list)
    gateway_request_id: Optional[str] = None
    usage_missing: bool = False
    stream_timing: Optional[dict[str, Any]] = None


class AimdLimiter:
    """Adaptive concurrency limiter (AIMD: x0.7 on 429, +1 after 10 clean successes)."""

    def __init__(self, concurrency_cap: int) -> None:
        self.concurrency_cap = max(1, int(concurrency_cap))
        self.current_limit = self.concurrency_cap
        self.in_flight = 0
        self.success_streak = 0
        self.cond = asyncio.Condition()

    async def acquire(
        self,
        *,
        on_queued: Optional[Callable[[], Awaitable[None]]] = None,
        on_acquired: Optional[Callable[[], Awaitable[None]]] = None,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> None:
        notified_queued = False
        async with self.cond:
            while self.in_flight >= self.current_limit:
                if cancel_event is not None and cancel_event.is_set():
                    raise asyncio.CancelledError("Run cancelled while waiting for LLM slot")
                if not notified_queued and on_queued is not None:
                    notified_queued = True
                    await on_queued()
                await self.cond.wait()
            self.in_flight += 1
        if notified_queued and on_acquired is not None:
            await on_acquired()

    async def release(self) -> None:
        async with self.cond:
            self.in_flight = max(0, self.in_flight - 1)
            self.cond.notify_all()

    async def on_success(self) -> int:
        async with self.cond:
            self.success_streak += 1
            if self.success_streak >= 10 and self.current_limit < self.concurrency_cap:
                self.current_limit += 1
                self.success_streak = 0
                self.cond.notify_all()
            return self.current_limit

    async def on_throttle(self) -> int:
        async with self.cond:
            self.current_limit = max(2, int(self.current_limit * 0.7)) if self.concurrency_cap >= 2 else 1
            self.success_streak = 0
            self.cond.notify_all()
            return self.current_limit

    async def wake_all(self) -> None:
        async with self.cond:
            self.cond.notify_all()


def compute_usage_and_cost(
    usage: Optional[dict[str, Any]],
    pricing: dict[str, Any],
) -> tuple[dict[str, int], float, str, bool]:
    """Compute canonical token counts, USD cost, cost_source, and usage_missing flag."""
    if not isinstance(usage, dict) or not usage:
        return ({"input": 0, "output": 0, "cached_input": 0, "reasoning": 0}, 0.0, "unavailable", True)

    input_count = reported_output_tokens(usage.get("prompt_tokens"))
    output_count = reported_output_tokens(usage.get("completion_tokens"))
    input_t, output_t = input_count or 0, output_count or 0
    prompt_det = usage.get("prompt_tokens_details")
    comp_det = usage.get("completion_tokens_details")
    malformed = (prompt_det is not None and not isinstance(prompt_det, dict)) or (comp_det is not None and not isinstance(comp_det, dict))
    prompt_det = prompt_det if isinstance(prompt_det, dict) else {}
    comp_det = comp_det if isinstance(comp_det, dict) else {}
    cached_raw = prompt_det.get("cached_tokens", usage.get("prompt_cache_hit_tokens", 0))
    reason_raw = comp_det.get("reasoning_tokens", 0)
    cached_count = reported_output_tokens(cached_raw)
    reasoning_count = reported_output_tokens(reason_raw)
    usage_missing = input_count is None or output_count is None or malformed or cached_count is None or reasoning_count is None
    cached_t = min(cached_count or 0, input_t)
    reasoning_t = min(reasoning_count or 0, output_t)

    tokens = {
        "input": max(0, input_t),
        "output": max(0, output_t),
        "cached_input": max(0, cached_t),
        "reasoning": max(0, reasoning_t),
    }

    reported_cost = usage.get("cost")
    if isinstance(reported_cost, (int, float)) and reported_cost >= 0:
        return tokens, round(float(reported_cost), 8), "provider_reported", usage_missing

    in_p = pricing.get("input_per_m")
    out_p = pricing.get("output_per_m")
    if in_p is not None and out_p is not None and input_count is not None and output_count is not None:
        cache_p = pricing.get("cache_read_per_m")
        cache_rate = float(cache_p) if cache_p is not None else float(in_p)
        uncached = max(0, tokens["input"] - tokens["cached_input"])
        est = ((uncached * float(in_p)) + (tokens["cached_input"] * cache_rate) + (tokens["output"] * float(out_p))) / 1_000_000
        return tokens, round(est, 8), "token_estimate", usage_missing

    return tokens, 0.0, "unavailable", usage_missing


async def _cancellable_sleep(delay_s: float, cancel_event: Optional[asyncio.Event]) -> None:
    if delay_s <= 0:
        return
    if cancel_event is None:
        await asyncio.sleep(delay_s)
        return
    sleep_task = asyncio.create_task(asyncio.sleep(delay_s))
    cancel_task = asyncio.create_task(cancel_event.wait())
    done, pending = await asyncio.wait({sleep_task, cancel_task}, return_when=asyncio.FIRST_COMPLETED)
    for t in pending:
        t.cancel()
    if cancel_task in done and cancel_event.is_set():
        raise asyncio.CancelledError("Cancelled during retry backoff")


class LlmClient:
    """Async OpenAI-compatible client with SSE streaming, retries, and param fallback."""

    def __init__(
        self,
        settings: Settings,
        registry: ModelRegistry,
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        call_timeout_s: float = 150.0,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._transport = transport
        self._call_timeout_s = call_timeout_s
        self._clients: dict[str, httpx.AsyncClient] = {}
        self._secrets: list[str] = settings.all_secret_values()

    def _get_client(self, profile: ModelProfile) -> httpx.AsyncClient:
        if profile.provider not in self._clients:
            kwargs: dict[str, Any] = {
                "base_url": profile.base_url,
                "timeout": httpx.Timeout(connect=10.0, read=45.0, write=15.0, pool=30.0),
                "limits": httpx.Limits(max_connections=32, max_keepalive_connections=16),
                "http2": False,
            }
            if self._transport is not None:
                kwargs["transport"] = self._transport
            self._clients[profile.provider] = httpx.AsyncClient(**kwargs)
        return self._clients[profile.provider]

    async def aclose(self) -> None:
        for client in self._clients.values():
            await client.aclose()
        self._clients.clear()

    def base_url_host(self, model_id: str) -> str:
        profile = self._registry.resolve_profile(model_id)
        return urlsplit(profile.base_url).hostname or profile.base_url

    def _build_body(
        self,
        profile: ModelProfile,
        messages: list[dict[str, str]],
        *,
        max_output_tokens: int,
        effort: str,
        cache_ttl: str,
        stream: bool,
        max_token_param: str,
        effort_style: str,
        stripped_params: set[str],
    ) -> dict[str, Any]:
        upstream = profile.effective_upstream_model()
        if profile.api_protocol == "anthropic":
            sys_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
            non_sys = [
                {"role": m["role"], "content": m["content"]}
                for m in messages
                if m.get("role") != "system"
            ]
            body: dict[str, Any] = {
                "model": upstream,
                "messages": non_sys,
                "max_tokens": max_output_tokens,
                "stream": stream,
            }
            if sys_parts:
                body["system"] = "\n\n".join(sys_parts)
            if (
                effort in ("medium", "high", "max")
                and "thinking" not in stripped_params
                and max_output_tokens >= 2048
            ):
                budget_map = {"medium": 2048, "high": 4096, "max": 8192}
                budget = min(max_output_tokens - 1024, budget_map.get(effort, 4096))
                if budget >= 1024:
                    body["thinking"] = {"type": "enabled", "budget_tokens": budget}
            return body

        body = {
            "model": upstream,
            "messages": messages,
            "stream": stream,
            max_token_param: max_output_tokens,
        }
        if (
            effort_style == "top_level"
            and effort in profile.allowed_efforts
            and "reasoning_effort" not in stripped_params
            and not (profile.omit_effort_if_unsupported and profile.provider == "custom")
        ):
            body["reasoning_effort"] = effort
        elif (
            effort_style == "reasoning_obj"
            and effort in profile.allowed_efforts
            and "reasoning" not in stripped_params
        ):
            body["reasoning"] = {"effort": effort}

        if profile.supports_cache_ttl and cache_ttl in ("5m", "1h") and "prompt_cache_options" not in stripped_params:
            body["prompt_cache_options"] = {"ttl": cache_ttl}

        for k, v in profile.extra_body.items():
            if k not in stripped_params and k not in body:
                body[k] = v

        if (
            stream
            and "stream_options" not in stripped_params
            and "stream_options" not in body
        ):
            body["stream_options"] = {"include_usage": True}

        return body

    async def _single_http_call(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        body: dict[str, Any],
        *,
        protocol: str = "openai",
        on_progress: Optional[Callable[[int, int, float], Awaitable[None]]],
        cancel_event: Optional[asyncio.Event],
    ) -> tuple[str, Optional[dict[str, Any]], Optional[str], Optional[str], Optional[int], Optional[str], dict[str, Any]]:
        t0 = time.perf_counter()
        measurement = StreamMeasurement(bool(body.get("stream", True)))
        output_reported: Optional[int] = None
        terminal = False
        ttft_ms: Optional[int] = None
        content_parts: list[str] = []
        content_chars = 0
        reasoning_chars = 0
        last_usage: Optional[dict[str, Any]] = None
        req_id: Optional[str] = None
        finish_reason: Optional[str] = None
        gw_req_id: Optional[str] = None

        last_emit_t = t0
        last_emit_chars = 0

        if protocol == "anthropic":
            in_tok = 0
            out_tok = 0
            cache_read_tok = 0
            if body.get("stream", True):
                async with client.stream("POST", "/messages", headers=headers, json=body) as resp:
                    gw_req_id = resp.headers.get("request-id") or resp.headers.get("x-request-id")
                    if resp.status_code != 200:
                        raw_err = (await resp.aread()).decode("utf-8", errors="replace")[:4096]
                        raise _HttpStatusError(resp.status_code, raw_err, dict(resp.headers))
                    line_iter = resp.aiter_lines()
                    while True:
                        if cancel_event is not None and cancel_event.is_set():
                            raise asyncio.CancelledError("Run cancelled during SSE stream")
                        try:
                            line = await asyncio.wait_for(line_iter.__anext__(), timeout=45.0)
                        except StopAsyncIteration:
                            break
                        except asyncio.TimeoutError:
                            raise asyncio.TimeoutError("SSE stream stalled for >45s without data")
                        if not line or not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if not payload:
                            continue
                        try:
                            evt = json.loads(payload)
                        except json.JSONDecodeError:
                            continue
                        etype = evt.get("type")
                        if etype == "error":
                            raise _HttpStatusError(502, json.dumps(evt.get("error") or evt)[:500], {})
                        if etype == "message_start":
                            msg = evt.get("message") or {}
                            req_id = req_id or msg.get("id")
                            u = msg.get("usage") or {}
                            in_tok = int(u.get("input_tokens") or 0)
                            cache_read_tok = int(u.get("cache_read_input_tokens") or 0)
                        elif etype == "message_stop":
                            terminal = True
                        elif etype == "content_block_start":
                            block = evt.get("content_block") or {}
                            if block.get("type") not in ("text", "thinking") or block.get("text") or block.get("thinking"):
                                measurement.unobserved_output = True
                        elif etype == "content_block_delta":
                            delta = evt.get("delta") or {}
                            dtype = delta.get("type")
                            if dtype == "text_delta":
                                c = delta.get("text") or ""
                                if c:
                                    measurement.observe(c, "")
                                    if ttft_ms is None:
                                        ttft_ms = int((time.perf_counter() - t0) * 1000)
                                    content_parts.append(c)
                                    content_chars += len(c)
                            elif dtype == "thinking_delta":
                                rc = delta.get("thinking") or ""
                                if rc:
                                    measurement.observe("", rc)
                                    if ttft_ms is None:
                                        ttft_ms = int((time.perf_counter() - t0) * 1000)
                                    reasoning_chars += len(rc)
                            elif dtype not in ("signature_delta",):
                                measurement.unobserved_output = True
                        elif etype == "message_delta":
                            delta = evt.get("delta") or {}
                            if delta.get("stop_reason"):
                                finish_reason = str(delta["stop_reason"])
                                terminal = True
                            u = evt.get("usage") or {}
                            if u.get("output_tokens") is not None:
                                out_tok = int(u["output_tokens"])
                                output_reported = reported_output_tokens(u["output_tokens"])
                        if on_progress is not None:
                            now = time.perf_counter()
                            total_c = content_chars + reasoning_chars
                            if (now - last_emit_t) >= 0.25 and (total_c - last_emit_chars) >= 40:
                                dt = max(0.001, now - last_emit_t)
                                rate = round((total_c - last_emit_chars) / dt, 1)
                                last_emit_t = now
                                last_emit_chars = total_c
                                await on_progress(content_chars, reasoning_chars, rate)
            else:
                resp = await client.post("/messages", headers=headers, json=body)
                gw_req_id = resp.headers.get("request-id") or resp.headers.get("x-request-id")
                if resp.status_code != 200:
                    raise _HttpStatusError(resp.status_code, resp.text[:4096], dict(resp.headers))
                data = resp.json()
                req_id = data.get("id")
                finish_reason = data.get("stop_reason")
                u = data.get("usage") or {}
                in_tok = int(u.get("input_tokens") or 0)
                out_tok = int(u.get("output_tokens") or 0)
                output_reported = reported_output_tokens(u.get("output_tokens"))
                terminal = True
                cache_read_tok = int(u.get("cache_read_input_tokens") or 0)
                for blk in data.get("content") or []:
                    if isinstance(blk, dict) and blk.get("type") == "text":
                        content_parts.append(str(blk.get("text") or ""))
                ttft_ms = int((time.perf_counter() - t0) * 1000)
            last_usage = {
                "prompt_tokens": in_tok + cache_read_tok,
                "completion_tokens": out_tok,
                "prompt_tokens_details": {"cached_tokens": cache_read_tok},
            }
            measurement.qualify_reasoning_usage(output_reported, None)
            return "".join(content_parts), last_usage, req_id, finish_reason, ttft_ms, gw_req_id, measurement.finish(output_reported, terminal)

        if body.get("stream", True):
            async with client.stream("POST", "/chat/completions", headers=headers, json=body) as resp:
                gw_req_id = resp.headers.get("x-request-id")
                if resp.status_code != 200:
                    raw_err = (await resp.aread()).decode("utf-8", errors="replace")[:4096]
                    raise _HttpStatusError(resp.status_code, raw_err, dict(resp.headers))

                line_iter = resp.aiter_lines()
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise asyncio.CancelledError("Run cancelled during SSE stream")
                    try:
                        line = await asyncio.wait_for(line_iter.__anext__(), timeout=45.0)
                    except StopAsyncIteration:
                        break
                    except asyncio.TimeoutError:
                        raise asyncio.TimeoutError("SSE stream stalled for >45s without data")
                    if cancel_event is not None and cancel_event.is_set():
                        raise asyncio.CancelledError("Run cancelled during SSE stream")
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if not payload:
                        continue
                    if payload == "[DONE]":
                        terminal = True
                        break
                    try:
                        chunk = json.loads(payload)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(chunk, dict) and chunk.get("error"):
                        raise _HttpStatusError(502, json.dumps(chunk["error"])[:500], {})
                    req_id = req_id or chunk.get("id")
                    u = chunk.get("usage")
                    if isinstance(u, dict):
                        last_usage = u
                        output_reported = reported_output_tokens(u.get("completion_tokens"))
                    for choice in chunk.get("choices") or []:
                        if choice.get("finish_reason"):
                            finish_reason = choice["finish_reason"]
                            terminal = True
                        delta = choice.get("delta") or {}
                        rc = delta.get("reasoning_content") or delta.get("reasoning") or ""
                        c = delta.get("content") or ""
                        if choice.get("index", 0) != 0 or delta.get("tool_calls") or delta.get("function_call") or not isinstance(c, str) or not isinstance(rc, str):
                            measurement.unobserved_output = True
                        c = c if isinstance(c, str) else ""
                        rc = rc if isinstance(rc, str) else ""
                        measurement.observe(c, rc)
                        if (c or rc) and ttft_ms is None:
                            ttft_ms = int((time.perf_counter() - t0) * 1000)
                        if rc:
                            reasoning_chars += len(rc)
                        if c:
                            content_parts.append(c)
                            content_chars += len(c)

                    if on_progress is not None:
                        now = time.perf_counter()
                        total_c = content_chars + reasoning_chars
                        if (now - last_emit_t) >= 0.25 and (total_c - last_emit_chars) >= 40:
                            dt = max(0.001, now - last_emit_t)
                            rate = round((total_c - last_emit_chars) / dt, 1)
                            last_emit_t = now
                            last_emit_chars = total_c
                            await on_progress(content_chars, reasoning_chars, rate)
        else:
            resp = await client.post("/chat/completions", headers=headers, json=body)
            gw_req_id = resp.headers.get("x-request-id")
            if resp.status_code != 200:
                raise _HttpStatusError(resp.status_code, resp.text[:4096], dict(resp.headers))
            data = resp.json()
            req_id = data.get("id")
            if isinstance(data.get("usage"), dict):
                last_usage = data["usage"]
                output_reported = reported_output_tokens(last_usage.get("completion_tokens"))
            terminal = True
            choices = data.get("choices") or []
            if choices:
                finish_reason = choices[0].get("finish_reason")
                msg = choices[0].get("message") or {}
                c = msg.get("content") or ""
                if c:
                    content_parts.append(c)
                    ttft_ms = int((time.perf_counter() - t0) * 1000)

        measurement.qualify_reasoning_usage(output_reported, last_usage.get("completion_tokens_details") if isinstance(last_usage, dict) else None)
        return "".join(content_parts), last_usage, req_id, finish_reason, ttft_ms, gw_req_id, measurement.finish(output_reported, terminal)

    async def complete(
        self,
        *,
        call_id: str,
        model_id: str,
        messages: list[dict[str, str]],
        max_output_tokens: int = 4096,
        effort: str = "low",
        cache_ttl: str = "5m",
        limiter: Optional[AimdLimiter] = None,
        on_progress: Optional[Callable[[int, int, float], Awaitable[None]]] = None,
        on_throttled: Optional[Callable[[str, int, int, int, str], Awaitable[None]]] = None,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> CallResult:
        """Execute one logical LLM call with retries, AIMD updates, and safe HTTP 400 fallback."""
        profile = self._registry.resolve_profile(model_id)
        pricing = self._registry.get_pricing(model_id)
        api_key = self._settings.api_key_for_env(profile.api_key_env)
        if profile.requires_api_key and not api_key and self._transport is None:
            return CallResult(
                ok=False,
                content="",
                error_summary=f"Missing API key env {profile.api_key_env}",
                status_code=401,
                call_id=call_id,
                tokens={"input": 0, "output": 0, "cached_input": 0, "reasoning": 0},
                cost_usd=0.0,
                cost_source="unavailable",
                latency_ms=0,
                ttft_ms=None,
                provider_request_id=None,
                finish_reason=None,
                http_retries=0,
            )

        if profile.api_protocol == "anthropic":
            headers: dict[str, str] = {
                "x-api-key": api_key or "test-key",
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            }
        else:
            headers = {"Content-Type": "application/json"}
            if api_key or self._transport is not None:
                headers["Authorization"] = f"Bearer {api_key or 'test-key'}"
            if profile.provider == "openrouter":
                headers["X-Title"] = "ExitZero"
        client = self._get_client(profile)

        t_start = time.perf_counter()
        stream = True
        max_token_param = profile.max_token_param
        effort_style = profile.effort_style
        stripped_params: set[str] = set()
        param_fallbacks: list[str] = []
        param_mutations = 0
        network_retries = 0
        total_http_attempts = 0
        toggled_token_param = False
        toggled_effort_style = False

        while total_http_attempts < 8:
            total_http_attempts += 1
            body = self._build_body(
                profile,
                messages,
                max_output_tokens=max_output_tokens,
                effort=effort,
                cache_ttl=cache_ttl,
                stream=stream,
                max_token_param=max_token_param,
                effort_style=effort_style,
                stripped_params=stripped_params,
            )

            try:
                http_task = asyncio.create_task(
                    self._single_http_call(
                        client,
                        headers,
                        body,
                        protocol=profile.api_protocol,
                        on_progress=on_progress,
                        cancel_event=cancel_event,
                    )
                )
                if cancel_event is not None:
                    cancel_wait = asyncio.create_task(cancel_event.wait())
                    done, pending = await asyncio.wait(
                        {http_task, cancel_wait},
                        timeout=self._call_timeout_s,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for p in pending:
                        p.cancel()
                    if not done:
                        raise asyncio.TimeoutError(f"LLM call exceeded {self._call_timeout_s}s timeout")
                    if cancel_wait in done and cancel_event.is_set():
                        raise asyncio.CancelledError("Run cancelled during HTTP call")
                    content, usage, req_id, finish_reason, ttft_ms, gw_req_id, stream_timing = http_task.result()
                else:
                    content, usage, req_id, finish_reason, ttft_ms, gw_req_id, stream_timing = await asyncio.wait_for(
                        http_task,
                        timeout=self._call_timeout_s,
                    )
                if limiter is not None:
                    await limiter.on_success()
                latency_ms = int((time.perf_counter() - t_start) * 1000)
                tokens, cost_usd, cost_source, usage_missing = compute_usage_and_cost(usage, pricing)

                if not content or not content.strip():
                    return CallResult(
                        ok=False,
                        content="",
                        error_summary=f"empty completion (finish_reason={finish_reason})",
                        status_code=200,
                        call_id=call_id,
                        tokens=tokens,
                        cost_usd=cost_usd,
                        cost_source=cost_source,
                        latency_ms=latency_ms,
                        ttft_ms=ttft_ms,
                        provider_request_id=req_id,
                        finish_reason=finish_reason,
                        http_retries=network_retries,
                        param_fallbacks=param_fallbacks,
                        gateway_request_id=gw_req_id,
                        usage_missing=usage_missing,
                        stream_timing=stream_timing,
                    )

                return CallResult(
                    ok=True,
                    content=content,
                    error_summary=None,
                    status_code=200,
                    call_id=call_id,
                    tokens=tokens,
                    cost_usd=cost_usd,
                    cost_source=cost_source,
                    latency_ms=latency_ms,
                    ttft_ms=ttft_ms,
                    provider_request_id=req_id,
                    finish_reason=finish_reason,
                    http_retries=network_retries,
                    param_fallbacks=param_fallbacks,
                    gateway_request_id=gw_req_id,
                    usage_missing=usage_missing,
                    stream_timing=stream_timing,
                )

            except asyncio.CancelledError:
                raise

            except _HttpStatusError as exc:
                status = exc.status_code
                clean_err = sanitize_error_text(exc.body, self._secrets)

                if status in (401, 403, 404):
                    return CallResult(
                        ok=False,
                        content="",
                        error_summary=f"HTTP {status}: {clean_err[:200]}",
                        status_code=status,
                        call_id=call_id,
                        tokens={"input": 0, "output": 0, "cached_input": 0, "reasoning": 0},
                        cost_usd=0.0,
                        cost_source="unavailable",
                        latency_ms=int((time.perf_counter() - t_start) * 1000),
                        ttft_ms=None,
                        provider_request_id=None,
                        finish_reason=None,
                        http_retries=network_retries,
                        param_fallbacks=param_fallbacks,
                    )

                if status == 400 and param_mutations < 3:
                    low_err = clean_err.lower()
                    mutated = False
                    # 1. Strip removable non-safety params mentioned in error
                    removable = list(REMOVABLE_PARAMS) + (
                        ["reasoning_effort", "reasoning", "thinking"]
                        if profile.omit_effort_if_unsupported
                        else []
                    )
                    for rp in removable:
                        if rp in body and rp in low_err:
                            stripped_params.add(rp)
                            param_fallbacks.append(f"strip:{rp}")
                            mutated = True
                            break
                    # 2. Toggle max_tokens <-> max_completion_tokens (NEVER omit)
                    if not mutated and not toggled_token_param and (
                        "max_tokens" in low_err or "max_completion_tokens" in low_err
                    ):
                        max_token_param = (
                            "max_completion_tokens" if max_token_param == "max_tokens" else "max_tokens"
                        )
                        toggled_token_param = True
                        param_fallbacks.append(f"token_param:{max_token_param}")
                        mutated = True
                    # 3. Translate reasoning_effort <-> reasoning.effort (NEVER omit)
                    if not mutated and not toggled_effort_style and (
                        "reasoning_effort" in low_err or "reasoning" in low_err
                    ):
                        effort_style = "reasoning_obj" if effort_style == "top_level" else "top_level"
                        toggled_effort_style = True
                        param_fallbacks.append(f"effort_style:{effort_style}")
                        mutated = True
                    # 4. Non-streaming fallback if stream rejected
                    if not mutated and stream and "stream" in low_err:
                        stream = False
                        param_fallbacks.append("stream:false")
                        mutated = True

                    if mutated:
                        param_mutations += 1
                        continue

                    return CallResult(
                        ok=False,
                        content="",
                        error_summary=f"HTTP 400: {clean_err[:200]}",
                        status_code=400,
                        call_id=call_id,
                        tokens={"input": 0, "output": 0, "cached_input": 0, "reasoning": 0},
                        cost_usd=0.0,
                        cost_source="unavailable",
                        latency_ms=int((time.perf_counter() - t_start) * 1000),
                        ttft_ms=None,
                        provider_request_id=None,
                        finish_reason=None,
                        http_retries=network_retries,
                        param_fallbacks=param_fallbacks,
                    )

                if status == 429 or status in (500, 502, 503, 504):
                    new_limit = limiter.current_limit if limiter is not None else 10
                    if status == 429 and limiter is not None:
                        new_limit = await limiter.on_throttle()
                    network_retries += 1
                    if network_retries > 4:
                        return CallResult(
                            ok=False,
                            content="",
                            error_summary=f"HTTP {status} after {network_retries - 1} retries: {clean_err[:160]}",
                            status_code=status,
                            call_id=call_id,
                            tokens={"input": 0, "output": 0, "cached_input": 0, "reasoning": 0},
                            cost_usd=0.0,
                            cost_source="unavailable",
                            latency_ms=int((time.perf_counter() - t_start) * 1000),
                            ttft_ms=None,
                            provider_request_id=None,
                            finish_reason=None,
                            http_retries=network_retries - 1,
                            param_fallbacks=param_fallbacks,
                        )
                    ra_raw = exc.headers.get("retry-after") or exc.headers.get("Retry-After")
                    ra_s: Optional[float] = None
                    if ra_raw:
                        try:
                            ra_s = float(ra_raw)
                        except ValueError:
                            ra_s = None
                    exp = min(30.0, 1.0 * (2 ** (network_retries - 1)))
                    jitter = random.uniform(0.5, 1.5) * exp
                    delay_s = max(jitter, min(60.0, ra_s)) if ra_s is not None else jitter
                    scope = "http_429" if status == 429 else "http_5xx"
                    if on_throttled is not None:
                        await on_throttled(scope, int(delay_s * 1000), network_retries, new_limit, clean_err[:160])
                    await _cancellable_sleep(delay_s, cancel_event)
                    continue

                return CallResult(
                    ok=False,
                    content="",
                    error_summary=f"HTTP {status}: {clean_err[:200]}",
                    status_code=status,
                    call_id=call_id,
                    tokens={"input": 0, "output": 0, "cached_input": 0, "reasoning": 0},
                    cost_usd=0.0,
                    cost_source="unavailable",
                    latency_ms=int((time.perf_counter() - t_start) * 1000),
                    ttft_ms=None,
                    provider_request_id=None,
                    finish_reason=None,
                    http_retries=network_retries,
                    param_fallbacks=param_fallbacks,
                )

            except (httpx.TransportError, asyncio.TimeoutError) as exc:
                clean_err = sanitize_error_text(str(exc), self._secrets)
                network_retries += 1
                new_limit = limiter.current_limit if limiter is not None else 10
                if network_retries > 4:
                    return CallResult(
                        ok=False,
                        content="",
                        error_summary=f"network error: {clean_err[:160]}",
                        status_code=None,
                        call_id=call_id,
                        tokens={"input": 0, "output": 0, "cached_input": 0, "reasoning": 0},
                        cost_usd=0.0,
                        cost_source="unavailable",
                        latency_ms=int((time.perf_counter() - t_start) * 1000),
                        ttft_ms=None,
                        provider_request_id=None,
                        finish_reason=None,
                        http_retries=network_retries - 1,
                        param_fallbacks=param_fallbacks,
                    )
                exp = min(30.0, 1.0 * (2 ** (network_retries - 1)))
                delay_s = random.uniform(0.5, 1.5) * exp
                if on_throttled is not None:
                    await on_throttled("network", int(delay_s * 1000), network_retries, new_limit, clean_err[:160])
                await _cancellable_sleep(delay_s, cancel_event)
                continue

        return CallResult(
            ok=False,
            content="",
            error_summary="exceeded max HTTP attempts",
            status_code=None,
            call_id=call_id,
            tokens={"input": 0, "output": 0, "cached_input": 0, "reasoning": 0},
            cost_usd=0.0,
            cost_source="unavailable",
            latency_ms=int((time.perf_counter() - t_start) * 1000),
            ttft_ms=None,
            provider_request_id=None,
            finish_reason=None,
            http_retries=network_retries,
            param_fallbacks=param_fallbacks,
        )
