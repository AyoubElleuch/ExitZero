"""Native pack contracts and opt-in real Linux isolated grading checks."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
import socket
import time
import threading
import psutil
from dataclasses import replace
from pathlib import Path

import pytest

from backend.config import Settings
from backend.engine import RunConfig, RunEngine
from backend.extract import extract_for_language
from backend.llm import CallResult
from backend.native import parse_native_results, require_native_runner, run_native_sandbox
from backend.pack import load_pack
from backend.prompts import build_initial_user_prompt, build_messages
from backend.recorder import read_events
from backend.sandbox import ActiveSandboxRegistry, SandboxError
from backend.state import fold_events
from backend.verify_pack import _run_code_against_spec

NATIVE_PACKS = ["go-24", "typescript-24"]
native_enabled = pytest.mark.skipif(os.environ.get("EXITZERO_NATIVE_RUNNER") != "bwrap",
                                    reason="native grading is opt-in; no subprocess fallback")


@pytest.mark.parametrize("pack_id", NATIVE_PACKS)
def test_native_pack_contract(pack_id: str) -> None:
    pack = load_pack(pack_id)
    assert len(pack.task_ids) == 6 and pack.check_count == 24
    for task in pack.tasks.values():
        assert task.language in {"go", "typescript"}
        assert len(task.test_names) == 4
        code = task.ref_solution_file.read_text()
        fenced = f"```{task.language}\n{code}\n```"
        parsed, method = extract_for_language(fenced, task.language)
        assert method == "fence" and parsed.strip() == code.strip()
        user = build_initial_user_prompt(task, {})
        assert task.entry_file in user and f"```{task.language}" in user
        assert "solution.py" not in build_messages(user, task.language)[0]["content"]


def test_native_requires_explicit_sandbox(monkeypatch) -> None:
    monkeypatch.delenv("EXITZERO_NATIVE_RUNNER", raising=False)
    with pytest.raises(SandboxError):
        require_native_runner("go")


@pytest.mark.parametrize("language,names", [
    ("go", ["TestA", "TestB"]),
    ("typescript", ["test_a", "test_b"]),
])
def test_native_results_require_exact_unique_complete_records(language, names) -> None:
    def line(name, status="pass"):
        return json.dumps({"Test": name, "Action": status, "Elapsed": 0.01} if language == "go" else
                          {"kind": "exitzero-test", "name": name, "action": status, "duration_ms": 1})
    valid = "\n".join(line(n) for n in names)
    assert all(r["status"] == "passed" for r in parse_native_results(language, valid, names, 0, False, False))
    for bad in [line(names[0]), valid + "\n" + line(names[0]), valid + "\n" + line("unknown")]:
        assert all(r["reason"] == "collection_error" for r in parse_native_results(language, bad, names, 0, False, False))
    assert all(r["reason"] == "timeout" for r in parse_native_results(language, valid, names, 0, True, False))
    assert all(r["reason"] == "collection_error" for r in parse_native_results(language, valid, names, 0, False, True))
    assert all(r["reason"] == "collection_error" for r in parse_native_results(language, valid, names, 1, False, False))


@native_enabled
def test_native_reference_and_negative_controls() -> None:
    specs = [s for pid in NATIVE_PACKS for s in load_pack(pid).tasks.values()]
    def verify(spec):
        passed = _run_code_against_spec(spec, spec.ref_solution_file.read_text())
        assert passed["ok"] and passed["passed"] == 4, (spec.task_id, passed)
        bad = spec.task_dir / ("solution_bad" + Path(spec.entry_file).suffix)
        negative = _run_code_against_spec(spec, bad.read_text())
        assert not negative["ok"] and negative["exit_code"] == 1 and negative["failed_tests"], (spec.task_id, negative)
    with ThreadPoolExecutor(max_workers=2) as executor:
        list(executor.map(verify, specs))


@native_enabled
def test_native_namespace_no_host_file_env_or_network(tmp_path, monkeypatch) -> None:
    # A disposable canary is outside the sandbox's read-only input mount.
    secret = tmp_path / "host_canary.txt"
    secret.write_text("synthetic-canary")
    monkeypatch.setenv("EXITZERO_CANARY", "synthetic-canary")
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    testfile = tmp_path / "checks.go"
    testfile.write_text('''package solution
import ("testing"; "os"; "net"; "time")
func TestEnvironment(t *testing.T) { if os.Getenv("EXITZERO_CANARY") != "" { t.Fatal("environment exposed") } }
func TestFile(t *testing.T) { if _, e := os.ReadFile(''' + json.dumps(str(secret)) + '''); e == nil { t.Fatal("host file exposed") } }
func TestNetwork(t *testing.T) { c, e := net.DialTimeout("tcp", "127.0.0.1:''' + str(port) + '''", 300*time.Millisecond); if e == nil { c.Close(); t.Fatal("host network exposed") } }
func TestWritableScratch(t *testing.T) { if e := os.WriteFile("/work/probe", []byte("ok"), 0600); e != nil { t.Fatal(e) } }
''')
    try:
        result = run_native_sandbox(attempt_dir=tmp_path / "attempt", test_source_file=testfile,
                                    code="package solution\n", language="go", timeout_s=60,
                                    test_names=["TestEnvironment", "TestFile", "TestNetwork", "TestWritableScratch"])
    finally:
        listener.close()
    assert result.suite_passed, result.output_text
    assert secret.read_text() == "synthetic-canary"


@native_enabled
@pytest.mark.parametrize("pack_id", NATIVE_PACKS)
def test_native_engine_uses_actual_runner_and_clean_room(pack_id, tmp_path):
    pack = load_pack(pack_id)
    task = pack.tasks[pack.task_ids[0]]
    pack = replace(pack, task_ids=(task.task_id,), tasks={task.task_id: task}, check_count=4)
    code = task.ref_solution_file.read_text()

    class Fake:
        def base_url_host(self, model_id): return "mock.local"
        async def aclose(self): pass
        async def complete(self, *, call_id, model_id, messages, **kwargs):
            assert f"```{task.language}" in messages[-1]["content"]
            assert "solution.py" not in messages[0]["content"]
            return CallResult(ok=True, content=f"```{task.language}\n{code}\n```",
                              error_summary=None, status_code=200, call_id=call_id,
                              tokens={"input": 100, "output": 80, "cached_input": 0, "reasoning": 0},
                              cost_usd=0.0001, cost_source="provider_reported",
                              latency_ms=10, ttft_ms=5, provider_request_id="mock",
                              finish_reason="stop", http_retries=0)
    engine = RunEngine(Settings(), RunConfig(pack_id=pack_id, lane_count=1, concurrency_cap=1,
                        max_attempts=1, budget_usd=1.0), llm_client=Fake(), pack=pack, runs_dir=tmp_path)
    final = asyncio.run(engine.run())
    assert final == fold_events(read_events(engine.run_dir))
    assert final["tasks"][task.task_id]["verified"]
    assert final["totals"]["checks_passed"] == 4
    assert (engine.run_dir / "artifacts/tasks" / task.task_id / "attempt_1" / ("code" + Path(task.entry_file).suffix)).is_file()
    assert json.loads((engine.run_dir / "manifest.json").read_text())["native_runners"][0]["language"] == task.language

@native_enabled
def test_native_timeout_kills_isolated_process_tree(tmp_path) -> None:
    spec = load_pack("typescript-24").tasks["card_reducer"]
    testfile = tmp_path / "timeout.test.ts"
    testfile.write_text(
        'import { hang } from "./solution";\n'
        'export function test_a() { hang(); }\n'
        'export function test_b() {}\n'
        'export function test_c() {}\n'
        'export function test_d() {}\n')
    result = run_native_sandbox(attempt_dir=tmp_path / "attempt", test_source_file=testfile,
                                code="export function hang(): never { while (true) {} }",
                                test_names=["test_a", "test_b", "test_c", "test_d"],
                                language=spec.language, timeout_s=3)
    assert result.timed_out and result.passed_count == 0 and result.duration_ms < 10000
    assert all(r["reason"] == "timeout" for r in result.results)

@native_enabled
def test_typescript_root_must_be_explicit(monkeypatch) -> None:
    monkeypatch.delenv("EXITZERO_TYPESCRIPT_ROOT", raising=False)
    with pytest.raises(SandboxError, match="EXITZERO_TYPESCRIPT_ROOT"):
        require_native_runner("typescript")


@native_enabled
def test_native_output_flood_is_bounded_and_fails(tmp_path) -> None:
    testfile = tmp_path / "flood.go"
    testfile.write_text(
        'package solution\nimport "testing"\n'
        'func TestA(t *testing.T) { Flood() }\n'
        'func TestB(t *testing.T) {}\n'
        'func TestC(t *testing.T) {}\n'
        'func TestD(t *testing.T) {}\n')
    code = 'package solution\nimport ("fmt"; "strings")\nfunc Flood() { for i:=0; i<128; i++ { fmt.Println(strings.Repeat("x", 16384)) } }'
    result = run_native_sandbox(attempt_dir=tmp_path / "attempt", test_source_file=testfile,
                                code=code, test_names=["TestA", "TestB", "TestC", "TestD"], language="go", timeout_s=50)
    assert result.output_truncated and result.passed_count == 0 and not result.suite_passed
    assert len(result.output_text.encode("utf-8")) <= 1048576
    assert all(r["reason"] == "collection_error" for r in result.results)


@native_enabled
def test_native_registry_cancellation_reaps_processes(tmp_path) -> None:
    testfile = tmp_path / "cancel.test.ts"
    testfile.write_text(
        'import { hang } from "./solution";\n'
        'export function test_a() { hang(); }\n'
        'export function test_b() {}\n'
        'export function test_c() {}\n'
        'export function test_d() {}\n')
    registry = ActiveSandboxRegistry()
    started = threading.Event()
    pid = []
    def on_pid(value):
        pid.append(value)
        started.set()

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(run_native_sandbox, attempt_dir=tmp_path / "attempt", test_source_file=testfile,
                             code="export function hang(): never { while (true) {} }",
                             test_names=["test_a", "test_b", "test_c", "test_d"],
                             language="typescript", timeout_s=30, active_registry=registry, on_pid=on_pid)
        assert started.wait(5)
        parent = psutil.Process(pid[0])
        descendants = []
        # Wait until a descendant from the isolated runner has actually started.
        for _ in range(30):
            descendants = parent.children(recursive=True)
            if descendants:
                break
            time.sleep(0.1)
        assert descendants
        started_cancel = time.monotonic()
        registry.terminate_all()
        result = future.result(timeout=10)
        assert time.monotonic() - started_cancel < 10
        assert not result.suite_passed and result.passed_count == 0
        # The namespace/reaping contract must not leave executing descendants.
        for proc in [parent, *descendants]:
            try:
                proc.wait(timeout=5)
            except psutil.NoSuchProcess:
                pass
            except psutil.TimeoutExpired:
                assert proc.status() == psutil.STATUS_ZOMBIE, f"process {proc.pid} still alive"
