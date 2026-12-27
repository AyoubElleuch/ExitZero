"""Tests for optional Docker container sandbox mode."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from backend.sandbox import SandboxError, build_docker_pytest_cmd, run_pytest_sandbox


def test_build_docker_pytest_cmd_hardening(tmp_path: Path):
    cmd = build_docker_pytest_cmd(tmp_path, image="python:3.12-slim")
    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "--network=none" in cmd
    assert "--read-only" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges" in cmd
    assert "python:3.12-slim" in cmd
    assert "--junitxml=/work/report.xml" in cmd


def test_docker_sandbox_fails_closed_when_docker_missing(tmp_path: Path):
    test_file = tmp_path / "src_test.py"
    test_file.write_text("def test_a(): assert True\n", encoding="utf-8")
    with patch("backend.sandbox.shutil.which", return_value=None):
        with pytest.raises(SandboxError, match="docker"):
            run_pytest_sandbox(
                attempt_dir=tmp_path / "attempt",
                test_source_file=test_file,
                code="x = 1\n",
                test_names=["test_a"],
                sandbox_mode="docker",
            )
