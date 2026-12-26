"""AST static guard for LLM-generated single-file solution.py."""

from __future__ import annotations

import ast
from dataclasses import dataclass

MAX_CODE_BYTES = 32_768

ALLOWED_IMPORTS: frozenset[str] = frozenset(
    {
        "math",
        "re",
        "json",
        "csv",
        "datetime",
        "collections",
        "itertools",
        "functools",
        "heapq",
        "bisect",
        "typing",
        "dataclasses",
        "enum",
        "string",
        "decimal",
        "fractions",
        "statistics",
        "copy",
        "hashlib",
        "random",
        "textwrap",
    }
)

FORBIDDEN_CALLS: frozenset[str] = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "input",
        "breakpoint",
        "exit",
        "quit",
        "help",
        "globals",
        "locals",
        "vars",
        "getattr",
        "setattr",
        "delattr",
    }
)

FORBIDDEN_ATTR_CALLS: frozenset[str] = frozenset({"eval", "exec", "compile", "open"})

ALLOWED_DUNDERS: frozenset[str] = frozenset(
    {
        "__init__",
        "__repr__",
        "__eq__",
        "__lt__",
        "__le__",
        "__gt__",
        "__ge__",
        "__len__",
        "__getitem__",
        "__setitem__",
        "__contains__",
        "__iter__",
        "__next__",
        "__call__",
        "__enter__",
        "__exit__",
        "__hash__",
    }
)

FORBIDDEN_ATTRS: frozenset[str] = frozenset(
    {
        "gi_frame",
        "gi_code",
        "gi_yieldfrom",
        "cr_frame",
        "cr_code",
        "ag_frame",
        "ag_code",
        "f_builtins",
        "f_globals",
        "f_locals",
        "f_back",
        "f_code",
        "tb_frame",
        "tb_next",
        "co_code",
        "co_consts",
        "func_globals",
        "func_code",
        "im_func",
        "im_self",
        "format",
        "format_map",
    }
)


@dataclass(frozen=True)
class GuardResult:
    ok: bool
    errors: list[str]
    syntax_error: bool = False


def guard_code(code: str) -> GuardResult:
    """Validate generated Python source against ExitZero's AST safety allowlist."""
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        return GuardResult(ok=False, errors=["code_too_large"], syntax_error=False)

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        msg = f"syntax_error: {exc.msg} (line {exc.lineno})"
        return GuardResult(ok=False, errors=[msg], syntax_error=True)

    errors: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in ALLOWED_IMPORTS:
                    errors.append(f"import_not_allowed:{root}")
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                errors.append("relative_import_not_allowed")
            elif node.module:
                root = node.module.split(".")[0]
                if root not in ALLOWED_IMPORTS:
                    errors.append(f"import_not_allowed:{root}")
            else:
                errors.append("relative_import_not_allowed")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                errors.append(f"call_not_allowed:{node.func.id}")
            elif isinstance(node.func, ast.Attribute) and node.func.attr in FORBIDDEN_ATTR_CALLS:
                is_re_compile = (
                    node.func.attr == "compile"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "re"
                )
                if not is_re_compile:
                    errors.append(f"call_not_allowed:{node.func.attr}")
        elif isinstance(node, ast.Attribute):
            attr = node.attr
            if attr in FORBIDDEN_ATTRS:
                errors.append(f"attr_not_allowed:{attr}")
            elif attr.startswith("__") and attr not in ALLOWED_DUNDERS:
                errors.append(f"dunder_attr_not_allowed:{attr}")
        elif isinstance(node, ast.Name):
            name = node.id
            if name.startswith("__") and name.endswith("__") and len(name) > 4:
                errors.append(f"dunder_name_not_allowed:{name}")

    # Deduplicate preserving order
    unique_errors = list(dict.fromkeys(errors))
    return GuardResult(ok=len(unique_errors) == 0, errors=unique_errors, syntax_error=False)
