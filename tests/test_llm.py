"""Minimal unit tests for LlmClient using httpx.MockTransport (zero API spend)."""

from __future__ import annotations

import asyncio
import json

import httpx

from backend.config import Settings
from backend.extract import extract_code
from backend.llm import AimdLimiter, LlmClient, compute_usage_and_cost
from backend.models_cfg import load_models_config


def _sse_bytes(chunks: list[dict]) -> bytes:
    lines = [f"data: {json.dumps(c)}\n\n" for c in chunks]
    lines.append("data: [DONE]\n\n")
    return "".join(lines).encode("utf-8")


def test_sse_ignores_reasoning_code_and_omits_temperature() -> None:
    captured_bodies: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8"))
        captured_bodies.append(body)
        payload = _sse_bytes(
            [
                {
                    "id": "gen-mock-1",
                    "choices": [{"delta": {"reasoning_content": "```python\nBAD=1\n```"}}],
                },
                {
                    "id": "gen-mock-1",
                    "choices": [{"delta": {"content": "```python\ndef add(a, b):\n    return a + b\n```"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50, "cost": 0.000123},
                },
            ]
        )
        return httpx.Response(200, content=payload, headers={"content-type": "text/event-stream"})

    settings = Settings()
    reg = load_models_config(settings)
    client = LlmClient(settings, reg, transport=httpx.MockTransport(handler))

    async def _run():
        res = await client.complete(
            call_id="c-1",
            model_id="deepseek/deepseek-v4.1-flash-1214:floor",
            messages=[{"role": "user", "content": "hi"}],
            max_output_tokens=2048,
            effort="low",
        )
        await client.aclose()
        return res

    res = asyncio.run(_run())
    assert res.ok is True
    assert res.cost_usd == 0.000123
    assert res.cost_source == "provider_reported"
    assert "temperature" not in captured_bodies[0]
    assert "top_p" not in captured_bodies[0]
    assert captured_bodies[0]["max_tokens"] == 2048
    assert captured_bodies[0]["reasoning_effort"] == "low"
    code, method = extract_code(res.content)
    assert method == "fence" and code is not None and "def add" in code and "BAD=1" not in code


def test_400_param_fallback_and_cost_math() -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(req.content.decode("utf-8"))
        if calls["n"] == 1:
            assert "stream_options" in body
            return httpx.Response(400, text="Unknown field: stream_options")
        assert "stream_options" not in body
        assert "max_tokens" in body  # Safety invariant: never stripped
        payload = _sse_bytes(
            [{"id": "gen-2", "choices": [{"delta": {"content": "def ok(): return 1"}, "finish_reason": "stop"}]}]
        )
        return httpx.Response(200, content=payload)

    settings = Settings()
    reg = load_models_config(settings)
    client = LlmClient(settings, reg, transport=httpx.MockTransport(handler))

    async def _run():
        res = await client.complete(
            call_id="c-2",
            model_id="deepseek/deepseek-v4.1-flash-1214:floor",
            messages=[{"role": "user", "content": "hi"}],
            limiter=AimdLimiter(10),
        )
        await client.aclose()
        return res

    res = asyncio.run(_run())
    assert res.ok is True
    assert "strip:stream_options" in res.param_fallbacks

    # Exact token cost math check
    toks, cost, src, _ = compute_usage_and_cost(
        {"prompt_tokens": 1000, "completion_tokens": 200, "prompt_tokens_details": {"cached_tokens": 600}},
        {"input_per_m": 0.3, "output_per_m": 1.2, "cache_read_per_m": 0.006},
    )
    assert src == "token_estimate"
    assert cost == 0.0003636
    assert toks["cached_input"] == 600
