"""Language-specific native grading behind mandatory Linux namespace isolation.

No target program is executed on the host. A native runner is opt-in and
refuses unsupported kernels/toolchains; there is no subprocess-only fallback.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Optional, Callable

from backend.guard import GuardResult, MAX_CODE_BYTES
from backend.sandbox import ActiveSandboxRegistry, MAX_CAPTURE_BYTES, SandboxError, SandboxResult

GO_VERSION = "go1.26.8"
NODE_VERSION = "v22.22.1"
TYPESCRIPT_VERSION = "5.9.3"
NATIVE_RUNNER_VERSION = "native-v1"
NATIVE_LANGUAGES = {"go", "typescript"}
ENTRY_FILES = {"python": "solution.py", "go": "solution.go", "typescript": "solution.ts"}
TEST_FILES = {"python": "test_solution.py", "go": "solution_test.go", "typescript": "solution.test.ts"}
REF_FILES = {"python": "solution_ref.py", "go": "solution_ref.go", "typescript": "solution_ref.ts"}
RUNNER_NAMES = {"python": "pytest", "go": "go test", "typescript": "tsc + node:test"}


def guard_native_code(code: str, language: str) -> GuardResult:
    # Not a security sandbox. Compilers enforce language syntax/types within the
    # actual isolated process; only bound input and reject invalid text here.
    if language not in NATIVE_LANGUAGES:
        raise ValueError(f"unknown native language {language}")
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        return GuardResult(False, ["code_too_large"])
    if "\x00" in code or not code.strip():
        return GuardResult(False, ["empty_or_invalid_source"])
    return GuardResult(True, [])


def _paths(language: str) -> tuple[str, list[str]]:
    if sys.platform != "linux" or os.geteuid() == 0:
        raise SandboxError("native grading requires a non-root Linux Bubblewrap worker")
    if os.environ.get("EXITZERO_NATIVE_RUNNER") != "bwrap":
        raise SandboxError("native grading disabled; configure EXITZERO_NATIVE_RUNNER=bwrap on an isolated worker")
    bwrap = "/usr/bin/bwrap"
    if not Path(bwrap).is_file():
        raise SandboxError("Bubblewrap executable unavailable")
    binds: list[str] = []
    if language == "go":
        root = Path(os.environ.get("EXITZERO_GO_ROOT", "/usr/lib/go-1.26")).resolve()
        if not (root / "bin/go").is_file():
            raise SandboxError(f"pinned Go {GO_VERSION} toolchain unavailable; configure EXITZERO_GO_ROOT")
        # Distribution packages can contain links relative to /usr (Debian
        # and Ubuntu). Preserve their path inside the read-only system mount.
        binds = (["--symlink", str(root), "/toolchain/go"] if root.is_relative_to("/usr/lib")
                 else ["--ro-bind", str(root), "/toolchain/go"])
    elif language == "typescript":
        node = Path(os.environ.get("EXITZERO_NODE", "/usr/bin/node")).resolve()
        ts_root = os.environ.get("EXITZERO_TYPESCRIPT_ROOT", "").strip()
        if not ts_root:
            raise SandboxError("set EXITZERO_TYPESCRIPT_ROOT to the trusted pinned TypeScript distribution")
        ts = Path(ts_root).resolve()
        if not node.is_file() or not (ts / "lib/tsc.js").is_file():
            raise SandboxError("pinned Node / TypeScript unavailable; configure EXITZERO_NODE and EXITZERO_TYPESCRIPT_ROOT")
        binds = ["--ro-bind", str(node), "/toolchain/node", "--ro-bind", str(ts), "/toolchain/typescript"]
    else:
        raise SandboxError(f"unknown native language {language}")
    return bwrap, binds


def _command(language: str, inputs: Path, argv: list[str]) -> list[str]:
    bwrap, toolchain = _paths(language)
    # No host /home, /etc, /run, credentials, Docker socket or network. A
    # read-only system runtime and explicit toolchain, read-only isolated inputs,
    # and bounded ephemeral scratch. PID user namespaces prevent stray children
    # surviving timeout/worker cancellation.
    return [
        bwrap, "--unshare-all", "--unshare-user", "--unshare-net", "--unshare-pid", "--disable-userns", "--new-session", "--die-with-parent",
        "--cap-drop", "ALL", "--clearenv",
        "--ro-bind", "/usr/bin", "/usr/bin",
        "--ro-bind", "/usr/lib", "/usr/lib",
        "--ro-bind-try", "/usr/lib64", "/usr/lib64",
        "--ro-bind-try", "/usr/share/go-1.26", "/usr/share/go-1.26",
        "--ro-bind-try", "/usr/share/nodejs", "/usr/share/nodejs",
        "--ro-bind-try", "/usr/share/zoneinfo", "/usr/share/zoneinfo",
        "--ro-bind-try", "/usr/share/icu", "/usr/share/icu",
        "--ro-bind-try", "/lib", "/lib", "--ro-bind-try", "/lib64", "/lib64",
        "--ro-bind-try", "/bin", "/bin",
        "--proc", "/proc", "--dev", "/dev",
        "--size", "1073741824", "--tmpfs", "/work",
        "--size", "268435456", "--tmpfs", "/tmp",
        "--tmpfs", "/run", "--dir", "/toolchain", *toolchain,
        "--ro-bind", str(inputs.resolve()), "/inputs",
        "--setenv", "PATH", "/toolchain/go/bin:/usr/bin:/bin",
        "--setenv", "HOME", "/work", "--setenv", "TMPDIR", "/tmp",
        "--setenv", "LANG", "C.UTF-8",
        "--setenv", "GOROOT", "/toolchain/go",
        "--setenv", "GOTOOLCHAIN", "local", "--setenv", "GOPROXY", "off",
        "--setenv", "GOSUMDB", "off", "--setenv", "GOENV", "off",
        "--setenv", "GOWORK", "off", "--setenv", "CGO_ENABLED", "0",
        "--setenv", "GOCACHE", "/work/go-cache", "--setenv", "GOMODCACHE", "/work/go-mod",
        "--setenv", "GOPATH", "/work/gopath", "--setenv", "GOMAXPROCS", "2",
        "--chdir", "/work",
        "/usr/bin/prlimit", "--cpu=60", "--fsize=67108864", "--nofile=256", "--nproc=256", "--",
        *argv,
    ]


def _probe(language: str) -> dict[str, str]:
    with tempfile.TemporaryDirectory(prefix="exitzero-native-probe-") as td:
        inputs = Path(td)
        if language == "go":
            argv = ["/toolchain/go/bin/go", "version"]
        elif language == "typescript":
            argv = ["/bin/sh", "-ec", "/toolchain/node --version && /toolchain/node /toolchain/typescript/lib/tsc.js --version"]
        else:
            raise SandboxError(f"unknown native language {language}")
        try:
            proc = subprocess.run(_command(language, inputs, argv), env={}, cwd=td,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SandboxError(f"native isolation probe failed: {exc}") from exc
        lines = proc.stdout.decode("utf-8", "replace").strip().splitlines()
        expected = [f"go version {GO_VERSION} linux/"] if language == "go" else [
            NODE_VERSION, f"Version {TYPESCRIPT_VERSION}"]
        valid = len(lines) == len(expected) and all(
            actual.startswith(want) if language == "go" else actual == want
            for actual, want in zip(lines, expected))
        if proc.returncode or not valid:
            raise SandboxError(f"native isolation/toolchain probe failed for {language}: "
                               f"{proc.stderr.decode('utf-8', 'replace')[-240:]} "
                               f"expected {expected}, got {lines[:2]}")
        return {"language": language, "runner": RUNNER_NAMES[language],
                "versions": " | ".join(lines), "isolation": "bubblewrap"}


def require_native_runner(language: str) -> dict[str, str]:
    """Fail closed before model spend and recheck pinned versions on each use."""
    return _probe(language)


def native_descriptor(language: str) -> str:
    if language == "go":
        return GO_VERSION
    if language == "typescript":
        return f"node {NODE_VERSION}; typescript {TYPESCRIPT_VERSION}"
    return "pytest"


def _failed(names: list[str], reason: str, message: str, duration: int = 0) -> list[dict[str, Any]]:
    return [{"test_name": n, "status": "failed", "reason": reason, "outcome": reason,
             "duration_ms": duration, "message": message[:240]} for n in names]


def parse_native_results(language: str, output: str, names: list[str], exit_code: int,
                         timed_out: bool, truncated: bool) -> list[dict[str, Any]]:
    if timed_out:
        return _failed(names, "timeout", "native sandbox timed out")
    if truncated:
        return _failed(names, "collection_error", "native test output exceeded capture limit")
    if exit_code not in (0, 1):
        return _failed(names, "collection_error", output.strip()[-240:] or f"runner exited {exit_code}")
    facts: dict[str, dict[str, Any]] = {}
    diagnostics: dict[str, list[str]] = {}
    malformed = False
    for line in output.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        if language == "go":
            name, action = record.get("Test"), record.get("Action")
            if name in names and action == "output":
                diagnostics.setdefault(name, []).append(str(record.get("Output", ""))[:240])
            if action not in ("pass", "fail", "skip") or not name:
                continue
            try:
                elapsed = int(float(record.get("Elapsed", 0)) * 1000)
            except (TypeError, ValueError, OverflowError):
                malformed = True
                continue
            message = "".join(diagnostics.get(name, []))[-240:]
        else:
            if record.get("kind") != "exitzero-test":
                continue
            name, action = record.get("name"), record.get("action")
            try:
                elapsed = int(float(record.get("duration_ms", 0)))
            except (TypeError, ValueError, OverflowError):
                malformed = True
                continue
            message = str(record.get("message", ""))[-240:]
        if not isinstance(name, str) or name not in names or name in facts or action not in ("pass", "fail", "skip"):
            malformed = True
            continue
        passed = action == "pass"
        reason = "passed" if passed else "skipped" if action == "skip" else "assertion"
        facts[name] = {"test_name": name, "status": "passed" if passed else "failed",
                       "reason": reason, "outcome": "passed" if passed else "skipped" if action == "skip" else "failed",
                       "duration_ms": max(0, elapsed), "message": None if passed else (message or reason)}
    if malformed or set(facts) != set(names) or (exit_code == 0 and any(r["reason"] == "assertion" for r in facts.values())) or (exit_code == 1 and all(r["status"] == "passed" for r in facts.values())):
        return _failed(names, "collection_error",
                       "missing, duplicate, unexpected or inconsistent native test results: " + output.strip()[-180:])
    return [facts[n] for n in names]


# Node's test runner executes the candidate in a child test process, and this
# reporter observes its native test events. Console output is not result JSON.
_TS_HARNESS = """const { test } = require('node:test');
const checks = require('/work/out/solution.test.js');
const names = JSON.parse(require('node:fs').readFileSync('/inputs/names.json','utf8'));
for (const name of names) {
  test(name, async () => {
    if (typeof checks[name] !== 'function') throw new Error('test missing: ' + name);
    await checks[name]();
  });
}
"""
_TS_REPORTER = """export default async function* (source) {
  for await (const event of source) {
    if (!['test:pass','test:fail'].includes(event.type)) continue;
    const d = event.data;
    if (d.nesting !== 0 || d.name === '/inputs/harness.cjs') continue;
    yield JSON.stringify({kind:'exitzero-test', name:d.name,
      action:d.skip || d.todo ? 'skip' : event.type==='test:pass' ? 'pass':'fail',
      duration_ms:d.details?.duration_ms ?? 0,
      message:d.details?.error?.message ?? ''}) + '\\n';
  }
}
"""


def run_native_sandbox(*, attempt_dir: Path, test_source_file: Path, code: str,
                       test_names: list[str], language: str, timeout_s: float = 60,
                       on_pid: Optional[Callable[[int], None]] = None,
                       active_registry: Optional[ActiveSandboxRegistry] = None) -> SandboxResult:
    require_native_runner(language)
    if not guard_native_code(code, language).ok:
        raise SandboxError("native code exceeds input limits")
    attempt_dir = attempt_dir.resolve()
    attempt_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="exitzero-native-inputs-") as td:
        inputs = Path(td)
        (inputs / ENTRY_FILES[language]).write_text(code, encoding="utf-8")
        shutil.copyfile(test_source_file, inputs / TEST_FILES[language])
        if language == "go":
            (inputs / "go.mod").write_text("module example.test/solution\n\ngo 1.26\n", encoding="utf-8")
            # All work including compiler-generated files lives in tmpfs.
            selection = "^(" + "|".join(re.escape(n) for n in test_names) + ")$"
            argv = ["/bin/sh", "-ec", 'cp /inputs/*.go /inputs/go.mod /work/ && exec /toolchain/go/bin/go test -mod=readonly -p 2 -count=1 -json -run "$1" -timeout 50s .', "runner", selection]
        else:
            (inputs / "harness.cjs").write_text(_TS_HARNESS, encoding="utf-8")
            (inputs / "reporter.mjs").write_text(_TS_REPORTER, encoding="utf-8")
            (inputs / "names.json").write_text(json.dumps(test_names), encoding="utf-8")
            argv = ["/bin/sh", "-ec", "mkdir -p /work/out && /toolchain/node --max-old-space-size=256 /toolchain/typescript/lib/tsc.js --strict --skipLibCheck --target ES2022 --module commonjs --outDir /work/out /inputs/solution.ts /inputs/solution.test.ts && exec /toolchain/node --test --test-reporter=/inputs/reporter.mjs /inputs/harness.cjs"]
        cmd = _command(language, inputs, argv)
        timed_out = False
        proc = subprocess.Popen(cmd, cwd=td, env={}, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                close_fds=True, start_new_session=True)
        if active_registry:
            active_registry.register(proc.pid, None, proc)
        if on_pid:
            on_pid(proc.pid)
        def kill() -> None:
            nonlocal timed_out
            timed_out = True
            # The sandbox PID namespace and die-with-parent terminate descendants.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        timer = threading.Timer(timeout_s, kill)
        timer.daemon = True
        timer.start()
        captured = bytearray()
        truncated = False
        try:
            assert proc.stdout is not None
            while chunk := proc.stdout.read(65536):
                remaining = MAX_CAPTURE_BYTES - len(captured)
                captured.extend(chunk[:remaining])
                truncated |= len(chunk) > remaining
            exit_code = proc.wait(timeout=3)
        finally:
            timer.cancel()
            if proc.poll() is None:
                kill()
                proc.wait(timeout=3)
            if active_registry:
                active_registry.unregister(proc.pid)
        output = captured.decode("utf-8", "replace")
    duration_ms = int((time.monotonic() - t0) * 1000)
    results = parse_native_results(language, output, test_names, exit_code, timed_out, truncated)
    passed = sum(r["status"] == "passed" for r in results)
    (attempt_dir / "output.txt").write_text(output, encoding="utf-8")
    return SandboxResult(exit_code=-1 if timed_out else exit_code, timed_out=timed_out,
                         duration_ms=duration_ms, passed_count=passed,
                         failed_count=len(results)-passed,
                         suite_passed=exit_code == 0 and not timed_out and passed == len(test_names),
                         output_text=output, output_truncated=truncated,
                         stdout_tail=output.strip()[-400:].replace("\n", " ↵ "), results=results, pid=proc.pid)
