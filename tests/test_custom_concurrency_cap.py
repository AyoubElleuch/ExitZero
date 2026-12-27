"""Custom-only concurrency limits must apply before creating any run."""

import pytest

from backend import cli
from backend.config import Settings
from backend.engine import RunConfig, RunEngine
from backend.models_cfg import load_models_config


@pytest.fixture
def custom_settings(monkeypatch):
    monkeypatch.setenv("CUSTOM_API_BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("CUSTOM_MODEL_PROFILES", '[{"id":"fixture-model"}]')
    monkeypatch.setenv("CUSTOM_CONCURRENCY_CAP", "2")
    return Settings(_env_file=None)


def test_sweep_rejects_entire_over_cap_plan_before_first_run(monkeypatch, custom_settings):
    monkeypatch.setattr(cli, "Settings", lambda: custom_settings)
    def must_not_create(*args, **kwargs):
        pytest.fail("over-cap sweep started a run before validating all requested counts")
    monkeypatch.setattr(cli, "RunEngine", must_not_create)
    assert cli.main(["sweep", "--sessions", "1,4"]) == 2


def test_engine_rejects_before_constructing_provider_or_loading_pack(monkeypatch, custom_settings):
    import backend.engine as engine_module
    reg = load_models_config(custom_settings)
    def must_not_create(*args, **kwargs):
        pytest.fail("over-cap engine constructed provider or loaded pack")
    monkeypatch.setattr(engine_module, "LlmClient", must_not_create)
    monkeypatch.setattr(engine_module, "load_pack", must_not_create)
    with pytest.raises(ValueError, match="custom-only cap"):
        RunEngine(custom_settings, RunConfig(lane_count=4, concurrency_cap=4), registry=reg)


def test_exact_cap_and_lower_are_accepted_by_shared_check(custom_settings):
    reg = load_models_config(custom_settings)
    reg.validate_concurrency_cap(1)
    reg.validate_concurrency_cap(2)
    with pytest.raises(ValueError, match="custom-only cap"):
        reg.validate_concurrency_cap(3)


@pytest.mark.parametrize("command", [["run", "--concurrency", "4"], ["ci", "--concurrency", "4"]])
def test_normal_cli_paths_report_over_cap(monkeypatch, custom_settings, command):
    monkeypatch.setattr(cli, "Settings", lambda: custom_settings)
    assert cli.main(command) == 2


def test_http_rejects_before_pack_or_live_discovery(monkeypatch, custom_settings):
    from fastapi.testclient import TestClient
    import backend.server as server_module

    def must_not_load(*args, **kwargs):
        pytest.fail("over-cap HTTP request tried to load a pack or refresh the provider")
    app = server_module.create_app(custom_settings)
    monkeypatch.setattr(server_module, "load_pack", must_not_load)
    monkeypatch.setattr(app.state.registry, "refresh_live_pricing", must_not_load)
    response = TestClient(app).post("/api/runs", json={"model": "custom::fixture-model", "concurrency_cap": 4})
    assert response.status_code == 422
    assert response.json()["detail"] == "Concurrency exceeds configured custom-only cap"


def test_non_custom_mode_preserves_previous_behavior(monkeypatch):
    for key in ("CUSTOM_API_BASE_URL", "CUSTOM_MODEL_PROFILES", "CUSTOM_CONCURRENCY_CAP"):
        monkeypatch.delenv(key, raising=False)
    load_models_config(Settings(_env_file=None)).validate_concurrency_cap(12)
