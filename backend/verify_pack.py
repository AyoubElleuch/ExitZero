"""Zero-LLM pack self-verifier for ExitZero."""

from __future__ import annotations

import os
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from backend.config import PROJECT_ROOT
from backend.guard import guard_code
from backend.pack import TaskSpec, load_pack
from backend.sandbox import run_pytest_sandbox


def _run_code_against_spec(spec: TaskSpec, code: str) -> dict[str, Any]:
    """Run guarded reference code in the same sandbox used for model output."""
    if spec.language != "python":
        from backend.native import guard_native_code, run_native_sandbox

        guard = guard_native_code(code, spec.language)
        if not guard.ok:
            return {"ok": False, "exit_code": -2, "passed": 0,
                    "failed_tests": list(spec.test_names), "guard_errors": guard.errors}
        with tempfile.TemporaryDirectory(prefix="exitzero-native-verify-") as td:
            result = run_native_sandbox(attempt_dir=Path(td), code=code,
                                        test_source_file=spec.test_file, test_names=list(spec.test_names),
                                        language=spec.language, timeout_s=spec.pytest_timeout_s)
        return {"ok": result.suite_passed, "exit_code": result.exit_code,
                "passed": result.passed_count, "failed_tests": [r["test_name"] for r in result.results if r["status"] != "passed"],
                "guard_errors": []}

    gres = guard_code(code)
    if not gres.ok:
        return {
            "ok": False,
            "exit_code": -2,
            "passed": 0,
            "failed_tests": list(spec.test_names),
            "guard_errors": gres.errors,
        }

    tmp_base = PROJECT_ROOT / "runs" / "_verify_tmp"
    tmp_base.mkdir(parents=True, exist_ok=True)
    td = Path(tempfile.mkdtemp(prefix=f"vp_{spec.task_id[:6]}_", dir=str(tmp_base)))
    try:
        sres = run_pytest_sandbox(
            attempt_dir=td,
            test_source_file=spec.test_file,
            code=code,
            test_names=list(spec.test_names),
            timeout_s=spec.pytest_timeout_s,
        )
        failed_names = [r["test_name"] for r in sres.results if r["status"] != "passed"]
        return {
            "ok": sres.suite_passed,
            "exit_code": sres.exit_code,
            "passed": sres.passed_count,
            "failed_tests": failed_names,
            "guard_errors": [],
        }
    finally:
        shutil.rmtree(td, ignore_errors=True)


def _verify_reference(spec: TaskSpec) -> dict[str, Any]:
    return _run_code_against_spec(spec, spec.ref_solution_file.read_text(encoding="utf-8"))


def verify_pack(pack_id: str = "core-72", quiet: bool = False) -> bool:
    """Validate pack structure and execute all reference solutions (expects 100% pass)."""
    pack = load_pack(pack_id)
    total_passed = 0
    all_ok = True
    specs = [pack.tasks[tid] for tid in pack.task_ids]
    # Each pytest sandbox has its own process and temp directory. Keep compiler
    # packs serial since the native toolchains already parallelize internally.
    workers = min(6, os.cpu_count() or 1) if all(s.language == "python" for s in specs) else 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # map yields in manifest order, even if a later suite finishes first.
        for spec, res in zip(specs, pool.map(_verify_reference, specs)):
            total_passed += res["passed"]
            if not res["ok"]:
                all_ok = False
            if not quiet:
                status = "PASS" if res["ok"] else "FAIL"
                print(f"  [{status}] {spec.task_id:16s} {res['passed']}/4  exit={res['exit_code']}")
                if res["guard_errors"]:
                    print(f"         guard_errors={res['guard_errors']}")
    if not quiet:
        print(f"{total_passed}/{pack.check_count} reference tests passed (pack_hash={pack.pack_hash[:18]})")
    return all_ok and total_passed == pack.check_count
