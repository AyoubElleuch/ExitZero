"""Zero-LLM pack self-verifier for ExitZero."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from backend.config import PROJECT_ROOT
from backend.pack import TaskSpec, load_pack


def _run_code_against_spec(spec: TaskSpec, code: str) -> dict[str, Any]:
    """Run code against spec.test_file; uses full sandbox runner once available."""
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

    try:
        from backend.guard import guard_code
        from backend.sandbox import run_pytest_sandbox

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
    except ImportError:
        pass

    # Pre-P1-T5 fallback: isolated temp directory with direct pytest + JUnit XML
    with tempfile.TemporaryDirectory(prefix=f"vp_{spec.task_id[:6]}_") as td_str:
        td = Path(td_str)
        (td / "solution.py").write_text(code, encoding="utf-8")
        shutil.copy2(spec.test_file, td / "test_solution.py")
        ini = td / "pytest.ini"
        ini.write_text("[pytest]\n", encoding="utf-8")
        xml_path = td / "report.xml"
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            str(td / "test_solution.py"),
            "-c",
            str(ini),
            f"--rootdir={td}",
            f"--basetemp={td / 'bt'}",
            "-p",
            "no:cacheprovider",
            "-o",
            "addopts=",
            f"--junitxml={xml_path}",
            "-q",
            "--tb=short",
            "--show-capture=no",
            "--color=no",
        ]
        res = subprocess.run(cmd, cwd=str(td), capture_output=True, text=True, timeout=spec.pytest_timeout_s)
        passed = 0
        failed_names: list[str] = []
        if xml_path.exists():
            root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
            seen: dict[str, bool] = {}
            for tc in root.iter("testcase"):
                name = tc.attrib.get("name", "")
                bad = (
                    tc.find("failure") is not None
                    or tc.find("error") is not None
                    or tc.find("skipped") is not None
                )
                seen[name] = not bad
            for tn in spec.test_names:
                if seen.get(tn, False):
                    passed += 1
                else:
                    failed_names.append(tn)
        else:
            failed_names = list(spec.test_names)
        return {
            "ok": res.returncode == 0 and passed == 4,
            "exit_code": res.returncode,
            "passed": passed,
            "failed_tests": failed_names,
            "guard_errors": [],
        }


def verify_pack(pack_id: str = "core-72", quiet: bool = False) -> bool:
    """Validate pack structure and execute all reference solutions (expects 100% pass)."""
    pack = load_pack(pack_id)
    total_passed = 0
    all_ok = True
    for tid in pack.task_ids:
        spec = pack.tasks[tid]
        code = spec.ref_solution_file.read_text(encoding="utf-8")
        res = _run_code_against_spec(spec, code)
        total_passed += res["passed"]
        if not res["ok"]:
            all_ok = False
        if not quiet:
            status = "PASS" if res["ok"] else "FAIL"
            print(f"  [{status}] {tid:16s} {res['passed']}/4  exit={res['exit_code']}")
            if res["guard_errors"]:
                print(f"         guard_errors={res['guard_errors']}")
    if not quiet:
        print(f"{total_passed}/{pack.check_count} reference tests passed (pack_hash={pack.pack_hash[:18]})")
    return all_ok and total_passed == pack.check_count
