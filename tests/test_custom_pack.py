"""Tests for custom test pack CRUD, renaming, AST validation, and sandbox verification."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.pack import load_pack
from backend.server import create_app

VALID_TEST_CODE = """from solution import double

def test_zero():
    assert double(0) == 0

def test_positive():
    assert double(4) == 8

def test_negative():
    assert double(-3) == -6

def test_large():
    assert double(1000) == 2000
"""

VALID_REF_CODE = """def double(n: int) -> int:
    return n * 2
"""

BROKEN_REF_CODE = """def double(n: int) -> int:
    return n + 1
"""


@pytest.fixture
def custom_app(tmp_path: Path, monkeypatch) -> tuple[TestClient, Settings]:
    tasks_dir = tmp_path / "tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    # These paths are computed properties. Settings ignores extra constructor
    # arguments, which would let the replace-import test overwrite a real pack.
    monkeypatch.setattr(Settings, "tasks_dir", property(lambda self: tasks_dir))
    monkeypatch.setattr(Settings, "runs_dir", property(lambda self: runs_dir))
    monkeypatch.setattr(Settings, "data_dir", property(lambda self: data_dir))
    settings = Settings(_env_file=None)
    assert settings.tasks_dir == tmp_path / "tasks"
    app = create_app(settings)
    return TestClient(app), settings


def test_custom_pack_crud_rename_and_verify(custom_app):
    client, settings = custom_app

    # 1. Initially empty with default title "Custom"
    r0 = client.get("/api/custom-pack")
    assert r0.status_code == 200
    d0 = r0.json()
    assert d0["exists"] is False
    assert d0["title"] == "Custom"
    assert d0["task_count"] == 0

    # Bench for empty custom pack returns 200 with empty models
    rb = client.get("/api/bench?pack_id=custom")
    assert rb.status_code == 200
    assert rb.json()["models"] == []

    # 2. Verify valid test + passing ref solution in real sandbox
    rv_ok = client.post(
        "/api/custom-pack/verify",
        json={"test_code": VALID_TEST_CODE, "ref_code": VALID_REF_CODE},
    )
    assert rv_ok.status_code == 200
    v_ok = rv_ok.json()
    assert v_ok["ok"] is True
    assert v_ok["ast_ok"] is True
    assert v_ok["ref_tested"] is True
    assert v_ok["passed"] == 4

    # 3. Verify failing ref solution reports failure cleanly
    rv_fail = client.post(
        "/api/custom-pack/verify",
        json={"test_code": VALID_TEST_CODE, "ref_code": BROKEN_REF_CODE},
    )
    assert rv_fail.status_code == 200
    assert rv_fail.json()["ok"] is False
    assert rv_fail.json()["passed"] < 4

    # 4. Reject test file with wrong number of test functions
    rv_bad = client.post(
        "/api/custom-pack/verify",
        json={"test_code": "def test_only_one():\n    assert True\n"},
    )
    assert rv_bad.status_code == 200
    assert rv_bad.json()["ok"] is False
    assert rv_bad.json()["ast_ok"] is False

    # 5. Add a custom task
    rc = client.post(
        "/api/custom-pack/tasks",
        json={
            "title": "Double Number",
            "tag": "MATH",
            "difficulty": 1,
            "signature": "def double(n: int) -> int: ...",
            "prompt": "Return n * 2.",
            "test_code": VALID_TEST_CODE,
            "ref_code": VALID_REF_CODE,
        },
    )
    assert rc.status_code == 200
    tid = rc.json()["task_id"]
    assert tid == "double_number"
    assert rc.json()["pack"]["task_count"] == 1
    assert rc.json()["pack"]["check_count"] == 4

    # Confirm it loads as a valid native ExitZero TaskPack
    loaded = load_pack("custom", tasks_dir=settings.tasks_dir)
    assert loaded.pack_id == "custom"
    assert loaded.check_count == 4
    assert loaded.task_ids == ("double_number",)

    # 6. Rename pack
    rm = client.post("/api/custom-pack/meta", json={"title": "My Algo Suite"})
    assert rm.status_code == 200
    assert rm.json()["title"] == "My Algo Suite"

    # 7. Edit existing task
    re_ = client.post(
        "/api/custom-pack/tasks",
        json={
            "task_id": tid,
            "original_task_id": tid,
            "title": "Double Integer",
            "tag": "MATH2",
            "difficulty": 2,
            "signature": "def double(n: int) -> int: ...",
            "prompt": "Return 2 * n.",
            "test_code": VALID_TEST_CODE,
            "ref_code": VALID_REF_CODE,
        },
    )
    assert re_.status_code == 200
    assert re_.json()["pack"]["tasks"][0]["title"] == "Double Integer"

    # 8. Verify-all endpoint
    rva = client.post("/api/custom-pack/verify-all", json={})
    assert rva.status_code == 200
    assert rva.json()["ok"] is True
    assert rva.json()["task_count"] == 1

    # 9. Delete task
    rd = client.delete(f"/api/custom-pack/tasks/{tid}")
    assert rd.status_code == 200
    assert rd.json()["task_count"] == 0


def test_custom_pack_export_and_import_bundle(custom_app):
    client, _ = custom_app

    # Seed one task and rename pack
    client.post(
        "/api/custom-pack/tasks",
        json={
            "title": "Double Number",
            "tag": "MATH",
            "difficulty": 1,
            "signature": "def double(n: int) -> int: ...",
            "prompt": "Return n * 2.",
            "test_code": VALID_TEST_CODE,
            "ref_code": VALID_REF_CODE,
        },
    )
    client.post("/api/custom-pack/meta", json={"title": "Shared Math Pack"})

    # Export bundle
    rexp = client.get("/api/custom-pack/export")
    assert rexp.status_code == 200
    assert "shared-math-pack.exitzero-pack.json" in rexp.headers.get("content-disposition", "")
    bundle = rexp.json()
    assert bundle["format"] == "exitzero-pack-v1"
    assert bundle["title"] == "Shared Math Pack"
    assert len(bundle["tasks"]) == 1

    # Import in merge mode -> deduplicates task_id so now 2 tasks
    rmerge = client.post("/api/custom-pack/import", json={"bundle": bundle, "mode": "merge"})
    assert rmerge.status_code == 200
    assert rmerge.json()["imported_count"] == 1
    assert rmerge.json()["pack"]["task_count"] == 2

    # Import in replace mode -> resets back to 1 task with bundle title
    rrep = client.post("/api/custom-pack/import", json={"bundle": bundle, "mode": "replace"})
    assert rrep.status_code == 200
    assert rrep.json()["pack"]["task_count"] == 1
    assert rrep.json()["pack"]["title"] == "Shared Math Pack"

    # Reject invalid bundle
    rbad = client.post("/api/custom-pack/import", json={"bundle": {"tasks": []}, "mode": "merge"})
    assert rbad.status_code == 422

