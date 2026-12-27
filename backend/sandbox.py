"""Cross-OS pytest sandbox runner (Windows Job Objects + POSIX process groups)."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

MAX_CAPTURE_BYTES = 1_048_576  # 1 MiB RAM cap during stdout drain
MAX_JUNIT_BYTES = 5 * 1024 * 1024
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
DEFAULT_DOCKER_IMAGE = "python:3.11-slim"


class SandboxError(RuntimeError):
    """Raised when sandbox isolation cannot be established (fail-closed)."""


@dataclass
class SandboxResult:
    exit_code: int
    timed_out: bool
    duration_ms: int
    passed_count: int
    failed_count: int
    suite_passed: bool
    output_text: str
    output_truncated: bool
    stdout_tail: str
    results: list[dict[str, Any]] = field(default_factory=list)
    pid: Optional[int] = None


class ActiveSandboxRegistry:
    """Thread-safe registry of running sandbox processes/jobs for atomic cancellation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[int, tuple[Any, subprocess.Popen[bytes]]] = {}

    def register(self, pid: int, job: Any, proc: subprocess.Popen[bytes]) -> None:
        with self._lock:
            self._entries[pid] = (job, proc)

    def unregister(self, pid: int) -> None:
        with self._lock:
            self._entries.pop(pid, None)

    def terminate_all(self) -> None:
        with self._lock:
            snapshot = list(self._entries.items())
        for pid, (job, proc) in snapshot:
            _terminate_tree(job, proc, pid)


def _terminate_tree(job: Any, proc: subprocess.Popen[bytes], pid: int) -> None:
    """Atomically terminate sandbox process tree on Windows or POSIX."""
    if sys.platform == "win32":
        killed = False
        if job is not None:
            try:
                import win32job

                win32job.TerminateJobObject(job, 1)
                killed = True
            except Exception:
                killed = False
        if not killed and proc.poll() is None:
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
    else:
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def build_clean_env(attempt_dir: Path, python_exe: str) -> dict[str, str]:
    """Build a minimal secret-free environment for pytest subprocesses (cross-OS)."""
    tmp_dir = attempt_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    python_home = str(Path(python_exe).resolve().parent)

    env: dict[str, str] = {
        "TEMP": str(tmp_dir),
        "TMP": str(tmp_dir),
        "TMPDIR": str(tmp_dir),
        "HOME": str(attempt_dir),
        "USERPROFILE": str(attempt_dir),
        "PYTHONPATH": str(attempt_dir),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTEST_ADDOPTS": "",
    }
    if sys.platform == "win32":
        env["SystemRoot"] = os.environ.get("SystemRoot", r"C:\Windows")
        env["WINDIR"] = os.environ.get("WINDIR", r"C:\Windows")
        env["COMSPEC"] = os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe")
        env["PATH"] = python_home + r";C:\Windows\System32;C:\Windows"
    else:
        env["PATH"] = f"{python_home}:/usr/local/bin:/usr/bin:/bin"
    return env


def build_docker_pytest_cmd(
    attempt_dir: Path,
    *,
    image: str = DEFAULT_DOCKER_IMAGE,
    memory_mb: int = 512,
    cpus: float = 1.0,
    pids_limit: int = 64,
) -> list[str]:
    """Construct an ephemeral, network-isolated Docker container command for pytest."""
    mount_src = str(attempt_dir.resolve())
    return [
        "docker",
        "run",
        "--rm",
        "--network=none",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m",
        f"--memory={memory_mb}m",
        f"--cpus={cpus}",
        f"--pids-limit={pids_limit}",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "-v",
        f"{mount_src}:/work:rw",
        "-w",
        "/work",
        "-e",
        "HOME=/tmp",
        "-e",
        "PYTHONPATH=/work",
        "-e",
        "PYTHONIOENCODING=utf-8",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        "-e",
        "PYTEST_ADDOPTS=",
        image,
        "python",
        "-m",
        "pytest",
        "/work/test_solution.py",
        "-q",
        "--tb=short",
        "--show-capture=no",
        "--color=no",
        "--junitxml=/work/report.xml",
        "-p",
        "no:cacheprovider",
        "-o",
        "addopts=",
        "-c",
        "/work/pytest.ini",
        "--rootdir=/work",
        "--basetemp=/tmp/bt",
    ]


def build_pytest_cmd(attempt_dir: Path, python_exe: Optional[str] = None) -> list[str]:
    """Construct exact isolated pytest argv."""
    exe = python_exe or sys.executable
    ini_path = attempt_dir / "pytest.ini"
    test_file = attempt_dir / "test_solution.py"
    junit_path = attempt_dir / "report.xml"
    return [
        exe,
        "-m",
        "pytest",
        str(test_file.resolve()),
        "-q",
        "--tb=short",
        "--show-capture=no",
        "--color=no",
        f"--junitxml={junit_path.resolve()}",
        "-p",
        "no:cacheprovider",
        "-o",
        "addopts=",
        "-c",
        str(ini_path.resolve()),
        f"--rootdir={attempt_dir.resolve()}",
        f"--basetemp={(attempt_dir / 'bt').resolve()}",
    ]


def parse_junit(
    junit_path: Path,
    test_names: list[str],
    *,
    exit_code: int,
    timed_out: bool,
    timeout_s: float,
    output_text: str,
) -> list[dict[str, Any]]:
    """Parse JUnit XML into per-test results in exact spec.test_names order."""
    if timed_out:
        msg = f"pytest exceeded {timeout_s}s timeout (sandbox terminated)"
        return [
            {
                "test_name": name,
                "status": "failed",
                "reason": "timeout",
                "outcome": "timeout",
                "duration_ms": int(timeout_s * 1000),
                "message": msg,
            }
            for name in test_names
        ]

    tail_msg = (output_text.strip()[-500:] if output_text.strip() else f"pytest exited {exit_code}")

    if exit_code not in (0, 1) or not junit_path.exists():
        return [
            {
                "test_name": name,
                "status": "failed",
                "reason": "collection_error",
                "outcome": "collection_error",
                "duration_ms": 0,
                "message": tail_msg,
            }
            for name in test_names
        ]

    raw_bytes = junit_path.read_bytes()
    if len(raw_bytes) > MAX_JUNIT_BYTES:
        return [
            {
                "test_name": name,
                "status": "failed",
                "reason": "collection_error",
                "outcome": "collection_error",
                "duration_ms": 0,
                "message": "JUnit XML exceeded 5 MB limit",
            }
            for name in test_names
        ]

    raw_text = raw_bytes.decode("utf-8", errors="replace")
    if "<!DOCTYPE" in raw_text.upper() or "<!ENTITY" in raw_text.upper():
        return [
            {
                "test_name": name,
                "status": "failed",
                "reason": "collection_error",
                "outcome": "collection_error",
                "duration_ms": 0,
                "message": "Rejected JUnit XML containing DOCTYPE/ENTITY",
            }
            for name in test_names
        ]

    try:
        root = ET.fromstring(raw_text)
    except ET.ParseError as exc:
        return [
            {
                "test_name": name,
                "status": "failed",
                "reason": "collection_error",
                "outcome": "collection_error",
                "duration_ms": 0,
                "message": f"Malformed JUnit XML: {exc}",
            }
            for name in test_names
        ]

    by_name: dict[str, ET.Element] = {}
    for tc in root.iter("testcase"):
        tc_name = tc.attrib.get("name", "")
        by_name[tc_name] = tc

    expected_set = set(test_names)
    if set(by_name.keys()) != expected_set:
        return [
            {
                "test_name": name,
                "status": "failed",
                "reason": "collection_error",
                "outcome": "collection_error",
                "duration_ms": 0,
                "message": "unexpected/missing test nodeids",
            }
            for name in test_names
        ]

    results: list[dict[str, Any]] = []
    for name in test_names:
        tc = by_name[name]
        dur_ms = int(round(float(tc.attrib.get("time", "0") or 0.0) * 1000))
        skipped = tc.find("skipped")
        err = tc.find("error")
        fail = tc.find("failure")
        if skipped is not None:
            results.append(
                {
                    "test_name": name,
                    "status": "failed",
                    "reason": "skipped",
                    "outcome": "skipped",
                    "duration_ms": dur_ms,
                    "message": (skipped.attrib.get("message") or "test was skipped")[:240],
                }
            )
        elif err is not None:
            msg = (err.attrib.get("message") or (err.text or "error")).strip().splitlines()[0][:240]
            results.append(
                {
                    "test_name": name,
                    "status": "failed",
                    "reason": "error",
                    "outcome": "error",
                    "duration_ms": dur_ms,
                    "message": msg,
                }
            )
        elif fail is not None:
            raw_m = (fail.attrib.get("message") or (fail.text or "assertion failed")).strip()
            first_line = raw_m.splitlines()[0][:240] if raw_m else "assertion failed"
            results.append(
                {
                    "test_name": name,
                    "status": "failed",
                    "reason": "assertion",
                    "outcome": "failed",
                    "duration_ms": dur_ms,
                    "message": first_line,
                }
            )
        else:
            results.append(
                {
                    "test_name": name,
                    "status": "passed",
                    "reason": "passed",
                    "outcome": "passed",
                    "duration_ms": dur_ms,
                    "message": None,
                }
            )
    return results


def _create_windows_job() -> Any:
    try:
        import win32job

        job = win32job.CreateJobObject(None, "")
        info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        info["BasicLimitInformation"]["LimitFlags"] = (
            win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
            | win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
            | win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
        )
        info["BasicLimitInformation"]["ActiveProcessLimit"] = 2
        info["JobMemoryLimit"] = 512 * 1024 * 1024
        info["ProcessMemoryLimit"] = 512 * 1024 * 1024
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
        return job
    except Exception as exc:
        raise SandboxError(f"Failed to create Windows Job Object: {exc}") from exc


def run_pytest_sandbox(
    *,
    attempt_dir: Path,
    test_source_file: Path,
    code: str,
    test_names: list[str],
    timeout_s: float = 15.0,
    on_pid: Optional[Callable[[int], None]] = None,
    active_registry: Optional[ActiveSandboxRegistry] = None,
    sandbox_mode: str = "local",
    docker_image: str = DEFAULT_DOCKER_IMAGE,
) -> SandboxResult:
    """Execute pristine tests against `code` inside an isolated sandbox directory or Docker container."""
    attempt_dir = attempt_dir.resolve()
    attempt_dir.mkdir(parents=True, exist_ok=True)

    # Always write fresh pristine tests, pytest.ini, and solution.py
    shutil.copy2(test_source_file, attempt_dir / "test_solution.py")
    (attempt_dir / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (attempt_dir / "solution.py").write_text(code, encoding="utf-8")

    junit_path = attempt_dir / "report.xml"
    if junit_path.exists():
        junit_path.unlink()

    use_docker = sandbox_mode == "docker"
    if use_docker:
        if not shutil.which("docker"):
            raise SandboxError("Docker sandbox requested (--sandbox docker) but 'docker' binary not found on PATH")
        cmd = build_docker_pytest_cmd(attempt_dir, image=docker_image)
        env = os.environ.copy()
    else:
        cmd = build_pytest_cmd(attempt_dir, sys.executable)
        env = build_clean_env(attempt_dir, sys.executable)

    job: Any = None
    proc: Optional[subprocess.Popen[bytes]] = None
    timed_out_flag = False
    t0 = time.monotonic()

    if sys.platform == "win32" and not use_docker:
        job = _create_windows_job()

    popen_kwargs: dict[str, Any] = {
        "cwd": str(attempt_dir),
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "bufsize": -1,
        "close_fds": True,
    }
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = (
            subprocess.CREATE_NO_WINDOW
            | subprocess.CREATE_NEW_PROCESS_GROUP
            | BELOW_NORMAL_PRIORITY_CLASS
        )
    else:
        popen_kwargs["start_new_session"] = True

    timer: Optional[threading.Timer] = None
    try:
        proc = subprocess.Popen(cmd, **popen_kwargs)
        if sys.platform == "win32" and job is not None:
            try:
                import win32job

                win32job.AssignProcessToJobObject(job, proc._handle)
            except Exception as exc:
                proc.kill()
                try:
                    proc.wait(timeout=3.0)
                except Exception:
                    pass
                raise SandboxError(f"Failed to assign process to Windows Job Object: {exc}") from exc

        if active_registry is not None:
            active_registry.register(proc.pid, job, proc)
        if on_pid is not None:
            on_pid(proc.pid)

        def _on_timeout() -> None:
            nonlocal timed_out_flag
            timed_out_flag = True
            _terminate_tree(job, proc, proc.pid)

        timer = threading.Timer(timeout_s, _on_timeout)
        timer.daemon = True
        timer.start()

        chunks: list[bytes] = []
        captured = 0
        truncated = False
        assert proc.stdout is not None
        while True:
            chunk = proc.stdout.read(65536)
            if not chunk:
                break
            if captured < MAX_CAPTURE_BYTES:
                rem = MAX_CAPTURE_BYTES - captured
                if len(chunk) > rem:
                    chunks.append(chunk[:rem])
                    captured += rem
                    truncated = True
                else:
                    chunks.append(chunk)
                    captured += len(chunk)
            else:
                truncated = True

        try:
            exit_code = proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            _terminate_tree(job, proc, proc.pid)
            exit_code = proc.wait(timeout=3.0)
    finally:
        if timer is not None:
            timer.cancel()
        if proc is not None and active_registry is not None:
            active_registry.unregister(proc.pid)
        if job is not None:
            try:
                job.Close()
            except Exception:
                try:
                    import win32api

                    win32api.CloseHandle(job)
                except Exception:
                    pass

    duration_ms = int((time.monotonic() - t0) * 1000)
    output_text = b"".join(chunks).decode("utf-8", errors="replace")
    (attempt_dir / "output.txt").write_text(output_text, encoding="utf-8")

    results = parse_junit(
        junit_path,
        test_names,
        exit_code=exit_code,
        timed_out=timed_out_flag,
        timeout_s=timeout_s,
        output_text=output_text,
    )
    passed_count = sum(1 for r in results if r["status"] == "passed")
    failed_count = len(results) - passed_count
    suite_passed = (not timed_out_flag) and (exit_code == 0) and (passed_count == len(test_names))
    stdout_tail = output_text.strip()[-400:].replace("\r\n", "\n").replace("\n", " ↵ ")

    return SandboxResult(
        exit_code=-1 if timed_out_flag else exit_code,
        timed_out=timed_out_flag,
        duration_ms=duration_ms,
        passed_count=passed_count,
        failed_count=failed_count,
        suite_passed=suite_passed,
        output_text=output_text,
        output_truncated=truncated,
        stdout_tail=stdout_tail,
        results=results,
        pid=proc.pid if proc is not None else None,
    )
