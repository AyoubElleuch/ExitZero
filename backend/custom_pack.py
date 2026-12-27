"""Custom test pack storage, AST validation, and sandbox verification."""

from __future__ import annotations

import ast
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Optional

from backend.config import PROJECT_ROOT
from backend.guard import guard_code
from backend.recorder import utc_now_iso_ms, write_json_atomic
from backend.sandbox import run_pytest_sandbox

CUSTOM_PACK_ID = "custom"
DEFAULT_CUSTOM_TITLE = "Custom"
PACK_BUNDLE_FORMAT = "exitzero-pack-v1"
TASK_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")


def _custom_pack_dir(tasks_dir: Optional[Path] = None) -> Path:
    root = tasks_dir or (PROJECT_ROOT / "tasks")
    return root / CUSTOM_PACK_ID


def slugify_task_id(raw: str) -> str:
    """Convert an arbitrary title or identifier into a valid task_id slug."""
    s = re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")
    if not s:
        s = "custom_task"
    if not s[0].isalpha():
        s = f"t_{s}"
    return s[:40]


def normalize_tag(raw: str, fallback: str = "CUSTOM") -> str:
    """Normalize a task tag to uppercase <= 14 chars."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "", (raw or "").strip().upper())[:14]
    return cleaned or fallback[:14]


def extract_and_validate_test_names(test_code: str) -> tuple[list[str], list[str]]:
    """Parse test_code AST and return (test_names, errors).

    Enforces ExitZero's 4-test-function invariant:
    - Valid Python syntax
    - No async test functions
    - No @pytest.mark.parametrize decorators
    - Exactly 4 top-level `def test_*` functions with unique names
    """
    errors: list[str] = []
    if not test_code or not test_code.strip():
        return [], ["test_solution.py cannot be empty."]

    try:
        tree = ast.parse(test_code, filename="test_solution.py")
    except SyntaxError as exc:
        line = f" (line {exc.lineno})" if exc.lineno else ""
        return [], [f"Python syntax error in test_solution.py{line}: {exc.msg}"]

    found: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name.startswith("test_"):
            errors.append(f"Async test function '{node.name}' is not allowed; use a regular 'def {node.name}():'.")
        elif isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            for dec in node.decorator_list:
                try:
                    dec_src = ast.unparse(dec)
                except Exception:
                    dec_src = ""
                if "parametrize" in dec_src:
                    errors.append(f"parametrize decorator is not allowed on '{node.name}'.")
            found.append(node.name)

    if len(found) != len(set(found)):
        errors.append("Duplicate test function names found; all 4 test functions must have unique names.")
    if len(found) != 4:
        errors.append(
            f"Expected exactly 4 top-level 'def test_*' functions, found {len(found)}"
            + (f" ({', '.join(found)})" if found else "")
            + "."
        )
    return found, errors


def get_custom_pack_snapshot(tasks_dir: Optional[Path] = None) -> dict[str, Any]:
    """Return full editable snapshot of tasks/custom/ including source files."""
    pack_dir = _custom_pack_dir(tasks_dir)
    pack_json = pack_dir / "pack.json"
    if not pack_json.exists():
        return {
            "exists": False,
            "pack_id": CUSTOM_PACK_ID,
            "version": "1.0.0",
            "title": DEFAULT_CUSTOM_TITLE,
            "task_count": 0,
            "check_count": 0,
            "tasks": [],
        }

    raw_pack = json.loads(pack_json.read_text(encoding="utf-8"))
    title = str(raw_pack.get("title") or DEFAULT_CUSTOM_TITLE).strip() or DEFAULT_CUSTOM_TITLE
    task_ids = [str(tid) for tid in raw_pack.get("tasks") or [] if isinstance(tid, str)]
    tasks_out: list[dict[str, Any]] = []

    for tid in task_ids:
        tdir = pack_dir / tid
        spec_path = tdir / "spec.json"
        test_path = tdir / "test_solution.py"
        ref_path = tdir / "solution_ref.py"
        if not spec_path.exists() or not test_path.exists():
            continue
        try:
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        test_code = test_path.read_text(encoding="utf-8")
        ref_code = ref_path.read_text(encoding="utf-8") if ref_path.exists() else ""
        tasks_out.append(
            {
                "task_id": tid,
                "title": str(spec.get("title") or tid),
                "tag": str(spec.get("tag") or "CUSTOM"),
                "difficulty": int(spec.get("difficulty") or 2),
                "signature": str(spec.get("signature") or ""),
                "prompt": str(spec.get("prompt") or ""),
                "test_names": list(spec.get("test_names") or []),
                "pytest_timeout_s": float(spec.get("pytest_timeout_s") or 15.0),
                "test_code": test_code,
                "ref_code": ref_code,
            }
        )

    return {
        "exists": True,
        "pack_id": CUSTOM_PACK_ID,
        "version": str(raw_pack.get("version") or "1.0.0"),
        "title": title,
        "task_count": len(tasks_out),
        "check_count": len(tasks_out) * 4,
        "tasks": tasks_out,
    }


def _write_pack_manifest(pack_dir: Path, title: str, task_ids: list[str]) -> None:
    pack_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "pack_id": CUSTOM_PACK_ID,
        "version": "1.0.0",
        "title": (title.strip() or DEFAULT_CUSTOM_TITLE)[:48],
        "check_count": len(task_ids) * 4,
        "tasks": task_ids,
    }
    write_json_atomic(pack_dir / "pack.json", manifest)


def update_custom_pack_title(title: str, tasks_dir: Optional[Path] = None) -> dict[str, Any]:
    """Rename the custom pack display title."""
    cleaned = title.strip()[:48] or DEFAULT_CUSTOM_TITLE
    pack_dir = _custom_pack_dir(tasks_dir)
    snap = get_custom_pack_snapshot(tasks_dir)
    task_ids = [t["task_id"] for t in snap["tasks"]]
    _write_pack_manifest(pack_dir, cleaned, task_ids)
    return get_custom_pack_snapshot(tasks_dir)


def upsert_custom_task(
    *,
    task_id: Optional[str],
    original_task_id: Optional[str] = None,
    title: str,
    tag: str,
    difficulty: int,
    signature: str,
    prompt: str,
    test_code: str,
    ref_code: str = "",
    pytest_timeout_s: float = 15.0,
    tasks_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Create or update a task in tasks/custom/ and rewrite pack.json atomically."""
    clean_title = title.strip()[:80]
    if not clean_title:
        raise ValueError("Task title is required.")
    clean_sig = signature.strip()
    if not clean_sig:
        raise ValueError("Function signature is required.")
    clean_prompt = prompt.strip()
    if not clean_prompt:
        raise ValueError("Task prompt / instructions are required.")

    test_names, ast_errors = extract_and_validate_test_names(test_code)
    if ast_errors:
        raise ValueError(" ".join(ast_errors))

    tid = slugify_task_id(task_id or clean_title)
    if not TASK_ID_RE.match(tid):
        raise ValueError(f"Invalid task_id '{tid}'. Use lowercase letters, digits, and underscores.")

    clean_tag = normalize_tag(tag, fallback=tid.upper())
    clamped_diff = max(1, min(3, int(difficulty or 2)))
    clamped_timeout = max(2.0, min(60.0, float(pytest_timeout_s or 15.0)))

    pack_dir = _custom_pack_dir(tasks_dir)
    snap = get_custom_pack_snapshot(tasks_dir)
    pack_title = snap["title"]
    task_ids = [t["task_id"] for t in snap["tasks"]]

    # Handle renaming an existing task_id
    if original_task_id and original_task_id != tid:
        if tid in task_ids:
            raise ValueError(f"A custom test with id '{tid}' already exists.")
        old_dir = (pack_dir / original_task_id).resolve()
        try:
            old_dir.relative_to(pack_dir.resolve())
            if old_dir.exists() and old_dir.is_dir():
                shutil.rmtree(old_dir)
        except ValueError:
            pass
        task_ids = [tid if x == original_task_id else x for x in task_ids]

    if tid not in task_ids:
        # Ensure unique slug when creating a brand-new task with duplicate title
        if not original_task_id and (pack_dir / tid).exists():
            base = tid[:36]
            n = 2
            while f"{base}_{n}" in task_ids:
                n += 1
            tid = f"{base}_{n}"
        task_ids.append(tid)

    tdir = pack_dir / tid
    tdir.mkdir(parents=True, exist_ok=True)

    spec_obj = {
        "task_id": tid,
        "title": clean_title,
        "tag": clean_tag,
        "difficulty": clamped_diff,
        "entry_file": "solution.py",
        "signature": clean_sig,
        "prompt": clean_prompt,
        "test_names": test_names,
        "pytest_timeout_s": clamped_timeout,
    }
    write_json_atomic(tdir / "spec.json", spec_obj)
    (tdir / "test_solution.py").write_text(test_code.replace("\r\n", "\n"), encoding="utf-8")

    ref_path = tdir / "solution_ref.py"
    if ref_code and ref_code.strip():
        ref_path.write_text(ref_code.replace("\r\n", "\n"), encoding="utf-8")
    elif ref_path.exists():
        ref_path.unlink()

    _write_pack_manifest(pack_dir, pack_title, task_ids)
    return {
        "task_id": tid,
        "pack": get_custom_pack_snapshot(tasks_dir),
    }


def delete_custom_task(task_id: str, tasks_dir: Optional[Path] = None) -> dict[str, Any]:
    """Delete a task from tasks/custom/ and update pack.json."""
    if not TASK_ID_RE.match(task_id):
        raise ValueError(f"Invalid task_id: {task_id}")
    pack_dir = _custom_pack_dir(tasks_dir)
    snap = get_custom_pack_snapshot(tasks_dir)
    task_ids = [t["task_id"] for t in snap["tasks"] if t["task_id"] != task_id]

    tdir = (pack_dir / task_id).resolve()
    tdir.relative_to(pack_dir.resolve())
    if tdir.exists() and tdir.is_dir():
        shutil.rmtree(tdir)

    _write_pack_manifest(pack_dir, snap["title"], task_ids)
    return get_custom_pack_snapshot(tasks_dir)


def export_custom_pack_bundle(tasks_dir: Optional[Path] = None) -> dict[str, Any]:
    """Export tasks/custom/ as a portable, shareable JSON pack bundle."""
    snap = get_custom_pack_snapshot(tasks_dir)
    return {
        "format": PACK_BUNDLE_FORMAT,
        "title": snap["title"],
        "exported_at": utc_now_iso_ms(),
        "task_count": snap["task_count"],
        "check_count": snap["check_count"],
        "tasks": [
            {
                "task_id": t["task_id"],
                "title": t["title"],
                "tag": t["tag"],
                "difficulty": t["difficulty"],
                "signature": t["signature"],
                "prompt": t["prompt"],
                "test_code": t["test_code"],
                "ref_code": t.get("ref_code") or "",
                "pytest_timeout_s": t.get("pytest_timeout_s") or 15.0,
            }
            for t in snap["tasks"]
        ],
    }


def import_custom_pack_bundle(
    bundle: dict[str, Any],
    *,
    mode: str = "merge",
    tasks_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Validate and import a portable pack bundle into tasks/custom/."""
    if not isinstance(bundle, dict):
        raise ValueError("Pack bundle must be a JSON object.")
    raw_tasks = bundle.get("tasks")
    if not isinstance(raw_tasks, list) or len(raw_tasks) == 0:
        raise ValueError("Pack bundle must contain a non-empty 'tasks' list.")
    if len(raw_tasks) > 64:
        raise ValueError("Pack bundle exceeds maximum of 64 tasks.")
    if mode not in ("merge", "replace"):
        raise ValueError("Import mode must be 'merge' or 'replace'.")

    # Validate every task upfront before mutating disk
    validated: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_tasks, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Task #{idx} must be an object.")
        title = str(item.get("title") or "").strip()[:80]
        if not title:
            raise ValueError(f"Task #{idx} is missing a title.")
        sig = str(item.get("signature") or "def solve(...): ...").strip()
        prompt = str(item.get("prompt") or f"Implement {title} in solution.py.").strip()
        test_code = str(item.get("test_code") or item.get("testCode") or "")
        ref_code = str(item.get("ref_code") or item.get("refCode") or "")
        test_names, ast_errors = extract_and_validate_test_names(test_code)
        if ast_errors:
            raise ValueError(f"Task #{idx} ('{title}'): {' '.join(ast_errors)}")
        tid = slugify_task_id(str(item.get("task_id") or title))
        tag = normalize_tag(str(item.get("tag") or ""), fallback=tid.upper())
        diff = max(1, min(3, int(item.get("difficulty") or 2)))
        timeout = max(2.0, min(60.0, float(item.get("pytest_timeout_s") or 15.0)))
        validated.append(
            {
                "task_id": tid,
                "title": title,
                "tag": tag,
                "difficulty": diff,
                "signature": sig,
                "prompt": prompt,
                "test_names": test_names,
                "test_code": test_code,
                "ref_code": ref_code,
                "pytest_timeout_s": timeout,
            }
        )

    pack_dir = _custom_pack_dir(tasks_dir)
    existing = get_custom_pack_snapshot(tasks_dir)
    bundle_title = str(bundle.get("title") or "").strip()[:48]

    if mode == "replace":
        if pack_dir.exists():
            shutil.rmtree(pack_dir)
        pack_dir.mkdir(parents=True, exist_ok=True)
        task_ids: list[str] = []
        final_title = bundle_title or DEFAULT_CUSTOM_TITLE
    else:
        task_ids = [t["task_id"] for t in existing["tasks"]]
        final_title = (
            bundle_title
            if (not existing["tasks"] and bundle_title)
            else existing["title"]
        )

    imported_ids: list[str] = []
    for item in validated:
        tid = item["task_id"]
        if tid in task_ids:
            base = tid[:36]
            n = 2
            while f"{base}_{n}" in task_ids:
                n += 1
            tid = f"{base}_{n}"
        task_ids.append(tid)
        imported_ids.append(tid)

        tdir = pack_dir / tid
        tdir.mkdir(parents=True, exist_ok=True)
        write_json_atomic(
            tdir / "spec.json",
            {
                "task_id": tid,
                "title": item["title"],
                "tag": item["tag"],
                "difficulty": item["difficulty"],
                "entry_file": "solution.py",
                "signature": item["signature"],
                "prompt": item["prompt"],
                "test_names": item["test_names"],
                "pytest_timeout_s": item["pytest_timeout_s"],
            },
        )
        (tdir / "test_solution.py").write_text(
            item["test_code"].replace("\r\n", "\n"), encoding="utf-8"
        )
        ref_path = tdir / "solution_ref.py"
        if item["ref_code"].strip():
            ref_path.write_text(
                item["ref_code"].replace("\r\n", "\n"), encoding="utf-8"
            )
        elif ref_path.exists():
            ref_path.unlink()

    _write_pack_manifest(pack_dir, final_title, task_ids)
    return {
        "imported_count": len(imported_ids),
        "imported_task_ids": imported_ids,
        "pack": get_custom_pack_snapshot(tasks_dir),
    }


def verify_custom_task_code(
    *,
    test_code: str,
    ref_code: str = "",
    pytest_timeout_s: float = 15.0,
    runs_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Validate test_code AST and optionally execute ref_code in the ExitZero sandbox."""
    test_names, ast_errors = extract_and_validate_test_names(test_code)
    if ast_errors:
        return {
            "ok": False,
            "ast_ok": False,
            "ast_errors": ast_errors,
            "test_names": test_names,
            "ref_tested": False,
            "passed": 0,
            "total": 4,
            "results": [],
            "guard_errors": [],
            "output": "",
            "exit_code": None,
            "timed_out": False,
        }

    if not ref_code or not ref_code.strip():
        return {
            "ok": True,
            "ast_ok": True,
            "ast_errors": [],
            "test_names": test_names,
            "ref_tested": False,
            "passed": 0,
            "total": 4,
            "results": [
                {"test_name": tn, "status": "ready", "duration_ms": 0, "message": None}
                for tn in test_names
            ],
            "guard_errors": [],
            "output": "AST syntax and 4 pytest checks look valid. Add a reference solution in solution_ref.py to run live sandbox verification.",
            "exit_code": 0,
            "timed_out": False,
        }

    gres = guard_code(ref_code)
    if not gres.ok:
        return {
            "ok": False,
            "ast_ok": True,
            "ast_errors": [],
            "test_names": test_names,
            "ref_tested": True,
            "passed": 0,
            "total": 4,
            "results": [
                {"test_name": tn, "status": "failed", "duration_ms": 0, "message": "Blocked by AST guard"}
                for tn in test_names
            ],
            "guard_errors": list(gres.errors),
            "output": "\n".join(gres.errors),
            "exit_code": -2,
            "timed_out": False,
        }

    tmp_base = (runs_dir or (PROJECT_ROOT / "runs")) / "_verify_tmp"
    tmp_base.mkdir(parents=True, exist_ok=True)
    td = Path(tempfile.mkdtemp(prefix="cv_", dir=str(tmp_base)))
    try:
        test_file = td / "_src_test_solution.py"
        test_file.write_text(test_code.replace("\r\n", "\n"), encoding="utf-8")
        attempt_dir = td / "attempt"
        attempt_dir.mkdir(parents=True, exist_ok=True)
        sres = run_pytest_sandbox(
            attempt_dir=attempt_dir,
            test_source_file=test_file,
            code=ref_code.replace("\r\n", "\n"),
            test_names=test_names,
            timeout_s=max(2.0, min(60.0, float(pytest_timeout_s or 15.0))),
        )
        return {
            "ok": sres.suite_passed,
            "ast_ok": True,
            "ast_errors": [],
            "test_names": test_names,
            "ref_tested": True,
            "passed": sres.passed_count,
            "total": len(test_names),
            "results": sres.results,
            "guard_errors": [],
            "output": sres.output_text,
            "exit_code": sres.exit_code,
            "timed_out": sres.timed_out,
        }
    finally:
        shutil.rmtree(td, ignore_errors=True)
