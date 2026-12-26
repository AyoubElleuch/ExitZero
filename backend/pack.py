"""Task pack loader, AST test-file validator, and canonical pack_hash builder."""

from __future__ import annotations

import ast
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from backend.config import PROJECT_ROOT


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    title: str
    tag: str
    difficulty: int
    entry_file: str
    signature: str
    prompt: str
    test_names: tuple[str, ...]
    pytest_timeout_s: float
    task_dir: Path
    test_file: Path
    ref_solution_file: Path


@dataclass(frozen=True)
class TaskPack:
    pack_id: str
    version: str
    title: str
    check_count: int
    task_ids: tuple[str, ...]
    tasks: dict[str, TaskSpec]
    pack_hash: str
    pack_dir: Path


def expected_nodeids(spec: TaskSpec) -> list[str]:
    """Return expected JUnit testcase names in stable spec order."""
    return list(spec.test_names)


def _validate_test_file_ast(test_file: Path, expected_names: list[str]) -> None:
    src = test_file.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(test_file))
    found: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name.startswith("test_"):
            raise ValueError(f"{test_file}: async test function '{node.name}' is not allowed")
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            for dec in node.decorator_list:
                dec_src = ast.unparse(dec)
                if "parametrize" in dec_src:
                    raise ValueError(f"{test_file}: parametrize decorator not allowed on '{node.name}'")
            found.append(node.name)
    if len(found) != 4:
        raise ValueError(f"{test_file}: expected exactly 4 test functions, found {len(found)}: {found}")
    if set(found) != set(expected_names):
        raise ValueError(f"{test_file}: test names {found} do not match spec.test_names {expected_names}")


PACK_ORDER: tuple[str, ...] = ("core-72", "hard-72", "extreme-72")


def list_available_packs(tasks_dir: Optional[Path] = None) -> list[TaskPack]:
    """Discover and load all valid task packs under tasks/, ordered by difficulty."""
    root = tasks_dir or (PROJECT_ROOT / "tasks")
    if not root.exists():
        return []
    found_ids: list[str] = []
    for pid in PACK_ORDER:
        if (root / pid / "pack.json").exists():
            found_ids.append(pid)
    for child in sorted(root.iterdir()):
        if child.is_dir() and child.name not in found_ids and (child / "pack.json").exists():
            found_ids.append(child.name)
    return [load_pack(pid, tasks_dir=root) for pid in found_ids]


def load_pack(pack_id: str, tasks_dir: Optional[Path] = None) -> TaskPack:
    """Load and validate a task pack from tasks/<pack_id>/."""
    root = tasks_dir or (PROJECT_ROOT / "tasks")
    pack_dir = root / pack_id
    pack_json_path = pack_dir / "pack.json"
    if not pack_json_path.exists():
        raise FileNotFoundError(f"Pack manifest not found: {pack_json_path}")

    raw_pack = json.loads(pack_json_path.read_text(encoding="utf-8"))
    task_ids = list(raw_pack["tasks"])
    if len(task_ids) != len(set(task_ids)):
        raise ValueError(f"Duplicate task_ids in {pack_json_path}")

    expected_checks = len(task_ids) * 4
    check_count = int(raw_pack["check_count"])
    if check_count != expected_checks:
        raise ValueError(f"Pack check_count={check_count} != len(tasks)*4 ({expected_checks})")

    hasher = hashlib.sha256()
    tasks: dict[str, TaskSpec] = {}
    for tid in task_ids:
        tdir = pack_dir / tid
        spec_path = tdir / "spec.json"
        test_path = tdir / "test_solution.py"
        ref_path = tdir / "solution_ref.py"
        if not spec_path.exists():
            raise FileNotFoundError(f"Missing spec.json for task '{tid}': {spec_path}")
        if not test_path.exists():
            raise FileNotFoundError(f"Missing test_solution.py for task '{tid}': {test_path}")

        spec_bytes = spec_path.read_bytes()
        test_bytes = test_path.read_bytes()
        raw_spec = json.loads(spec_bytes.decode("utf-8"))

        if raw_spec["task_id"] != tid:
            raise ValueError(f"spec.json task_id '{raw_spec['task_id']}' != dir '{tid}'")
        if raw_spec.get("entry_file") != "solution.py":
            raise ValueError(f"{tid}: entry_file must be 'solution.py'")
        tag = str(raw_spec["tag"])
        if not tag or len(tag) > 14 or tag != tag.upper():
            raise ValueError(f"{tid}: tag '{tag}' must be uppercase and <= 14 chars")
        test_names = list(raw_spec["test_names"])
        if len(test_names) != 4 or len(set(test_names)) != 4:
            raise ValueError(f"{tid}: test_names must have 4 unique entries")

        _validate_test_file_ast(test_path, test_names)

        # Normalize CRLF -> LF for cross-OS pack_hash stability
        hasher.update(tid.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(spec_bytes.replace(b"\r\n", b"\n"))
        hasher.update(b"\x00")
        hasher.update(test_bytes.replace(b"\r\n", b"\n"))
        hasher.update(b"\x00")

        tasks[tid] = TaskSpec(
            task_id=tid,
            title=str(raw_spec["title"]),
            tag=tag,
            difficulty=int(raw_spec["difficulty"]),
            entry_file="solution.py",
            signature=str(raw_spec["signature"]),
            prompt=str(raw_spec["prompt"]),
            test_names=tuple(test_names),
            pytest_timeout_s=float(raw_spec.get("pytest_timeout_s", 15.0)),
            task_dir=tdir,
            test_file=test_path,
            ref_solution_file=ref_path,
        )

    return TaskPack(
        pack_id=str(raw_pack["pack_id"]),
        version=str(raw_pack["version"]),
        title=str(raw_pack["title"]),
        check_count=check_count,
        task_ids=tuple(task_ids),
        tasks=tasks,
        pack_hash=f"sha256:{hasher.hexdigest()}",
        pack_dir=pack_dir,
    )
