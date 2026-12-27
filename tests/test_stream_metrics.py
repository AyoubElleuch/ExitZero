"""Network-isolated streaming regression: real flushed HTTP SSE, not MockTransport timing."""
import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from backend.config import Settings
from backend.llm import LlmClient
from backend.models_cfg import load_models_config
from backend.stream_metrics import aggregate_stream_measurements

@pytest.fixture
def fixture_url():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = json.dumps({"data": [{"id": "sample", "context_length": 100000}, {"id": "unlisted"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert body["stream_options"] == {"include_usage": True}
            mode = body["messages"][0]["content"]
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            def emit(chunk):
                self.wfile.write(("data: " + (chunk if isinstance(chunk, str) else json.dumps(chunk)) + "\n\n").encode())
                self.wfile.flush()
            emit({"choices": [{"delta": {"role": "assistant"}}]})
            delay = 0 if mode == "buffered" else .13
            emit({"choices": [{"delta": {"reasoning_content": "multiple tokens in first delta"}}]})
            time.sleep(delay)
            emit({"choices": [{"delta": {"content": "first visible output"}}]})
            time.sleep(delay)
            emit({"choices": [{"delta": {"content": "second visible output"}}]})
            if mode != "buffered":
                time.sleep(.20)
            if mode != "missing":
                usage = {"prompt_tokens": 2, "completion_tokens": 15}
                if mode != "ambiguous":
                    usage["completion_tokens_details"] = {"reasoning_tokens": "bad" if mode == "malformed" else 7}
                emit({"choices": [], "usage": usage})
            if mode != "incomplete":
                emit({"choices": [{"delta": {}, "finish_reason": "stop"}]})
                emit("[DONE]")
        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)

def test_live_sse_timing_and_concurrency(fixture_url):
    s = Settings(CUSTOM_API_BASE_URL=fixture_url, CUSTOM_MODEL_PROFILES='[{"id":"sample"}]')
    reg = load_models_config(s)
    async def run():
        client = LlmClient(s, reg)
        try:
            async def call(mode):
                return await client.complete(call_id=mode, model_id="custom::sample", messages=[{"role":"user","content":mode}], effort="low", max_output_tokens=128)
            concurrent = await asyncio.gather(call("slow1"), call("slow2"))
            more = await asyncio.gather(call("buffered"), call("missing"), call("incomplete"), call("ambiguous"), call("malformed"))
            return concurrent, more
        finally:
            await client.aclose()
    results, extra = asyncio.run(run())
    timings = [r.stream_timing for r in results]
    for t in timings:
        assert t["status"] == "observed"
        assert t["provider_output_tokens"] == 15
        assert t["content"]["deltas"] == 2 and t["reasoning"]["deltas"] == 1
        g = t["generated"]
        spread = g["last_ms"] - g["first_ms"]
        assert .20 < spread / 1000 < .65
        assert t["response_ended_ms"] - g["last_ms"] >= 170
        assert t["observed_stream_tps"] == pytest.approx(15000/spread, abs=.001)
        assert t["effective_output_tps"] < t["observed_stream_tps"]
    aggregate = aggregate_stream_measurements([{"ok": r.ok, "stream_timing": r.stream_timing} for r in results + extra])
    assert aggregate["measured_calls"] == 2 and aggregate["total_calls"] == 7
    assert aggregate["aggregate_stream_tps"] > 1.6 * aggregate["median_stream_tps"]
    for result, expected in zip(extra, ("buffered_or_too_short","missing_usage","incomplete_stream","ambiguous_output_usage","ambiguous_output_usage")):
        assert result.ok
        assert result.stream_timing["status"] == expected
        assert result.stream_timing["observed_stream_tps"] is None


def test_roster_api_and_legacy_cohorts(fixture_url, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.pack import load_pack
    from backend.server import create_app
    from backend.models_cfg import ModelRegistry
    s = Settings(CUSTOM_API_BASE_URL=fixture_url,
        CUSTOM_MODEL_PROFILES='[{"id":"sample","runtime_effort":"off"},{"id":"offline"},{"id":"cancelled"},{"id":"diagnostic"},{"id":"unmeasured"}]',
        CUSTOM_CONCURRENCY_CAP=2, OPENROUTER_API_KEY="test-unused", OPENAI_API_KEY="test-unused")
    monkeypatch.setattr(Settings, "runs_dir", property(lambda self: tmp_path))
    async def forbidden(*args, **kwargs):
        pytest.fail("public discovery is not allowed in custom-only mode")
    for name in ("_fetch_openrouter", "_fetch_openai", "_fetch_google", "_fetch_anthropic"):
        monkeypatch.setattr(ModelRegistry, name, forbidden)
    pack = load_pack("core-72", tasks_dir=s.tasks_dir)
    def seed(i, model, status, slots=2, diagnostic=False):
        rid = f"20261226-143000-{i:04x}"
        d = tmp_path / rid
        d.mkdir()
        (d / "manifest.json").write_text(json.dumps({
            "run_id": rid, "pack_id": pack.pack_id, "pack_hash": pack.pack_hash, "status": status,
            "models":{"executor":"custom::"+model},
            "started_at":f"2026-12-26T14:30:{i:02}Z",
            "diagnostic_only":diagnostic,
            "config":{"lane_count":18,"concurrency_cap":slots,"effort":"low","max_output_tokens":4096,
                "budget_usd":2,"max_attempts":3,"pytest_timeout_s":15,"llm_review":False,"cache_ttl":"5m",
                "prompt_options":{"spec":True,"sig":True,"trace":True}},
            "totals":{"checks_passed":72,"tasks_verified":18,"task_count":18,"first_pass_tasks":15,
                "wall_time_ms":180000,"llm_calls":20,"tokens":{"output":9000}}
        }))
    seed(1,"sample","completed")
    seed(2,"sample","completed",1)
    seed(3,"cancelled","cancelled")
    seed(4,"diagnostic","completed",diagnostic=True)
    with TestClient(create_app(s)) as client:
        roster = client.get("/api/models/catalog").json()["models"]
        assert len(roster) == 5
        assert roster[0]["availability"] == "available" and roster[0]["context_length"] == 100000
        assert all(m["availability"] == "offline" and m["context_length"] is None for m in roster[1:])
        cfg = client.get("/api/config").json()
        assert cfg["custom_only"] and len(cfg["models"]) == 5
        assert [p["id"] for p in cfg["providers"]] == ["custom"]
        assert client.post("/api/runs", json={"model":"custom::unlisted","concurrency_cap":2}).status_code == 422
        assert client.post("/api/runs", json={"model":"custom::offline","concurrency_cap":2}).status_code == 422
        assert client.post("/api/runs", json={"model":"custom::sample","concurrency_cap":3}).status_code == 422
        assert client.post("/api/user-data/api-keys", json={}).status_code == 403
        bench = client.get("/api/bench").json()
        assert len(bench["configured_models"]) == 5
        assert len(bench["models"]) == 2 and len({m["cohort_key"] for m in bench["models"]}) == 2
        for row in bench["models"]:
            assert row["model"] == "custom::sample"
            assert row["median_checks_pct"] == 100
            assert row["mean_first_pass_pct"] == 83.3
            assert row["median_tasks_per_min"] == 6
            assert row["median_stream_tps"] is None and row["median_aggregate_stream_tps"] is None
            assert row["measured_calls"] == 0 and row["total_calls"] == 20
            assert row["median_recorded_run_output_tps"] == 50
        entries = {m["id"]:m for m in bench["configured_models"]}
        assert entries["custom::unmeasured"]["latest_run"] is None
        assert entries["custom::cancelled"]["latest_run"]["status"] == "cancelled"
        assert entries["custom::diagnostic"]["latest_run"]["status"] == "diagnostic_only"

@pytest.mark.parametrize("details", ["wrong", {"reasoning_tokens":"7"}, {"reasoning_tokens":True}, {"reasoning_tokens":-1}, {"reasoning_tokens":16}, {"reasoning_tokens":0}, {}, None])
def test_any_unqualified_reasoning_metadata_never_fabricates_stream_rate(details):
    from backend.stream_metrics import StreamMeasurement
    m = StreamMeasurement(True)
    m.generated.observe(0)
    m.generated.observe(500)
    m.reasoning.observe(0)
    m.content.observe(500)
    m.qualify_reasoning_usage(15, details)
    result = m.finish(15, True)
    assert result["status"] == "ambiguous_output_usage"
    assert result["observed_stream_tps"] is None
    assert result["effective_output_tps"] is None

def test_malformed_optional_usage_does_not_break_cost_accounting():
    from backend.llm import compute_usage_and_cost
    tokens, cost, source, missing = compute_usage_and_cost(
        {"prompt_tokens": 30, "completion_tokens": 15, "completion_tokens_details": {"reasoning_tokens":"broken"}},
        {"input_per_m": 1, "output_per_m": 2})
    assert tokens["output"] == 15
    assert cost == .00006 and source == "token_estimate" and missing
