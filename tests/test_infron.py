"""Offline checks for Infron profile selection, cost accounting and isolation."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.llm import LlmClient
from backend.models_cfg import load_models_config
from backend.server import create_app


MODEL = "infron::deepseek/deepseek-v4-flash"
KEY = "canary-infron-fixture"


@pytest.mark.parametrize(("raw", "token_field", "estimate"), [
    ("deepseek/deepseek-v4-flash", "max_tokens", 0.000028),
    ("openai/gpt-4o-mini", "max_tokens", 0.000045),
    ("openai/gpt-5-mini", "max_completion_tokens", 0.0001),
])
def test_infron_stream_keeps_upstream_id_and_has_its_own_pricing(
    raw: str, token_field: str, estimate: float,
) -> None:
    model = f"infron::{raw}"
    settings = Settings(_env_file=None, INFRON_API_KEY=KEY, OPENROUTER_API_KEY="canary-other")
    registry = load_models_config(settings)
    registry._all_openrouter[raw] = {
        "name": raw, "context_length": 32000, "efforts": ["high"], "pricing": {"input_per_m": 99},
    }
    assert registry.has_model(model)
    assert model in {item["id"] for item in registry.list_catalog_models()}
    assert KEY in settings.all_secret_values()
    assert registry.estimate_worst_case_call_usd(model, 1000) == pytest.approx(20 * estimate)

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://llm.onerouter.pro/v1/chat/completions"
        assert request.headers["authorization"] == f"Bearer {KEY}"
        assert "x-title" not in request.headers
        body = json.loads(request.content)
        assert body["model"] == raw
        assert body[token_field] == 1000
        assert body["stream"] and body["stream_options"]["include_usage"]
        assert not {"reasoning", "reasoning_effort", "usage"} & body.keys()
        chunks = [
            {"choices": [{"delta": {"content": "ok"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 50}},
        ]
        stream = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, text=stream, headers={"content-type": "text/event-stream"})

    async def run():
        client = LlmClient(settings, registry, transport=httpx.MockTransport(handler))
        try:
            return await client.complete(
                call_id="canary", model_id=model, messages=[{"role": "user", "content": "hi"}],
                max_output_tokens=1000, effort="high",
            )
        finally:
            await client.aclose()

    result = asyncio.run(run())
    assert result.ok and result.cost_source == "token_estimate"
    assert result.cost_usd == pytest.approx(estimate)


def test_infron_does_not_fall_through_or_escape_custom_only_mode() -> None:
    settings = Settings(_env_file=None, INFRON_API_KEY="", OPENROUTER_API_KEY="canary-other")
    registry = load_models_config(settings)
    assert settings.api_key_for_env("INFRON_API_KEY") is None
    assert MODEL not in {item["id"] for item in registry.list_catalog_models()}
    assert not registry.has_model("infron::unknown/model")
    assert registry.resolve_profile(registry.default_executor_model).provider == "openrouter"

    private = Settings(
        _env_file=None, INFRON_API_KEY=KEY, CUSTOM_API_BASE_URL="http://localhost:11434/v1",
        CUSTOM_MODEL_PROFILES='[{"id":"local"}]',
    )
    registry = load_models_config(private)
    assert not private.is_provider_configured("infron")
    assert not registry.has_model(MODEL)
    assert [p["id"] for p in registry.configured_providers()] == ["custom"]
    with pytest.raises(ValueError):
        registry.resolve_profile(MODEL)


def test_infron_keys_and_spend_are_separate(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(_env_file=None, INFRON_API_KEY=KEY, INFRON_BUDGET_USD=1.25)
    monkeypatch.setattr(Settings, "runs_dir", property(lambda self: tmp_path))
    monkeypatch.setattr(Settings, "data_dir", property(lambda self: tmp_path / "data"))
    run = tmp_path / "fixture"
    run.mkdir()
    (run / "manifest.json").write_text(
        json.dumps({"models": {"executor": MODEL}, "totals": {"cost_usd": 0.25}}), encoding="utf-8"
    )
    response = TestClient(create_app(settings)).get("/api/user-data/api-keys")
    assert response.status_code == 200 and KEY not in response.text
    providers = response.json()["providers"]
    assert providers["infron"]["configured"]
    assert providers["infron"]["usage"]["remaining_usd"] == 1.0
    assert providers["openrouter"]["usage"]["spent_usd"] == 0
