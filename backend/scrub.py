"""Fail-closed recursive privacy scrubber and bundle auditor for public replay exports."""

from __future__ import annotations

import getpass
import os
import re
import socket
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from backend.config import PROJECT_ROOT, Settings

SECRET_ENV_TOKENS = ("KEY", "SECRET", "TOKEN", "PASSWORD", "CREDENTIAL", "AUTH")
GENERIC_USERNAMES = {"user", "admin", "administrator", "defaultuser", "public", "default", "root", "runner", "runneradmin"}

TOKEN_REGEX_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("sk_or_token", re.compile(r"sk-or-[A-Za-z0-9_-]{10,}"), "<REDACTED>"),
    ("sk_ant_token", re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"), "<REDACTED>"),
    ("sk_token", re.compile(r"sk-[A-Za-z0-9]{16,}"), "<REDACTED>"),
    ("vck_token", re.compile(r"vck_[A-Za-z0-9_-]{10,}"), "<REDACTED>"),
    ("gh_token", re.compile(r"(?:ghp_|gho_|ghs_|github_pat_)[A-Za-z0-9_]{16,}"), "<REDACTED>"),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"), "<REDACTED>"),
    ("bearer_token", re.compile(r"(?i)Bearer\s+[A-Za-z0-9._~+/=\-]{10,}"), "Bearer <REDACTED>"),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "<REDACTED_PRIVATE_KEY>"),
)

PATH_REGEX_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[A-Za-z]:[\\/]+[^\s\"'<>|]*AppData[\\/]+Local[\\/]+Temp[\\/][^\s\"'<>|]*", re.IGNORECASE), "<TMP>"),
    (re.compile(r"[A-Za-z]:[\\/]+[^\s\"'<>|]*AppData[^\s\"'<>|]*", re.IGNORECASE), "<CACHE_DIR>"),
    (re.compile(r"[A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]+[^\\/:*?\"<>|\r\n]+", re.IGNORECASE), "<HOME>"),
    (re.compile(r"/[A-Za-z]/Users/[^/\s\"'<>|]+", re.IGNORECASE), "<HOME>"),
    (re.compile(r"\\\\[^\\/\s]+[\\/](?:Users|Documents and Settings)[\\/]+[^\\/\s]+", re.IGNORECASE), "<HOME>"),
)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


class ScrubAuditError(RuntimeError):
    """Raised when an exported file still contains a forbidden literal or pattern."""


@dataclass
class ScrubContext:
    literal_replacements: list[tuple[re.Pattern[str], str]] = field(default_factory=list)
    secret_literals: list[str] = field(default_factory=list)
    forbidden_substrings_lower: list[tuple[str, str]] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=lambda: {"strings_scrubbed": 0, "replacements": 0})


def _git_config_val(key: str) -> Optional[str]:
    try:
        res = subprocess.run(
            ["git", "config", "--get", key],
            capture_output=True,
            text=True,
            timeout=3.0,
        )
        val = res.stdout.strip()
        return val if val else None
    except Exception:
        return None


def _collect_secret_literals(settings: Settings) -> list[str]:
    secrets_found: set[str] = set()
    for k, v in os.environ.items():
        ku = k.upper()
        if any(tok in ku for tok in SECRET_ENV_TOKENS):
            sv = v.strip()
            if len(sv) >= 8:
                secrets_found.add(sv)

    # Also read .env / Settings values since pydantic-settings does not export to os.environ
    for secret in settings.all_secret_values():
        if len(secret.strip()) >= 8:
            secrets_found.add(secret.strip())

    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            ku = k.strip().upper()
            sv = v.strip().strip('"').strip("'")
            if any(tok in ku for tok in SECRET_ENV_TOKENS) and len(sv) >= 8:
                secrets_found.add(sv)

    return sorted(secrets_found, key=len, reverse=True)


def build_scrub_context(run_dir: Optional[Path] = None, settings: Optional[Settings] = None) -> ScrubContext:
    """Build fresh ScrubContext collecting local paths, usernames, hostnames, git IDs, and secrets."""
    cfg = settings or Settings()
    ctx = ScrubContext()

    path_pairs: list[tuple[str, str]] = []
    if run_dir is not None:
        r_str = str(run_dir.resolve())
        path_pairs.append((r_str, "<RUN>"))
        path_pairs.append((r_str.replace("\\", "/"), "<RUN>"))
    p_str = str(PROJECT_ROOT.resolve())
    path_pairs.append((p_str, "<PROJECT>"))
    path_pairs.append((p_str.replace("\\", "/"), "<PROJECT>"))

    home_str = str(Path.home())
    path_pairs.append((home_str, "<HOME>"))
    path_pairs.append((home_str.replace("\\", "/"), "<HOME>"))

    # Longest literals first so full paths are replaced before shorter prefixes
    seen_paths: set[str] = set()
    for lit, placeholder in sorted(path_pairs, key=lambda x: len(x[0]), reverse=True):
        if len(lit) > 3 and lit.lower() not in seen_paths:
            seen_paths.add(lit.lower())
            ctx.literal_replacements.append((re.compile(re.escape(lit), re.IGNORECASE), placeholder))
            ctx.forbidden_substrings_lower.append((f"path_{placeholder}", lit.lower()))

    # Local username
    usernames = {getpass.getuser()}
    if os.environ.get("USERNAME"):
        usernames.add(os.environ["USERNAME"])
    for u in sorted(usernames, key=len, reverse=True):
        if len(u) >= 3 and u.lower() not in GENERIC_USERNAMES:
            ctx.literal_replacements.append(
                (re.compile(r"(?i)(?<![A-Za-z0-9_])" + re.escape(u) + r"(?![A-Za-z0-9_])"), "<LOCAL_USER>")
            )
            if len(u) >= 4:
                ctx.forbidden_substrings_lower.append(("local_username", u.lower()))

    # Hostname
    host = socket.gethostname()
    if len(host) >= 4 and host.lower() != "localhost":
        ctx.literal_replacements.append(
            (re.compile(r"(?i)(?<![A-Za-z0-9_])" + re.escape(host) + r"(?![A-Za-z0-9_])"), "<HOST>")
        )
        if len(host) >= 5:
            ctx.forbidden_substrings_lower.append(("hostname", host.lower()))

    # Git identity
    for key, placeholder, min_len in (
        ("user.name", "<AUTHOR>", 4),
        ("user.email", "<EMAIL>", 5),
    ):
        val = _git_config_val(key)
        if val and len(val) >= min_len:
            ctx.literal_replacements.append((re.compile(re.escape(val), re.IGNORECASE), placeholder))
            ctx.forbidden_substrings_lower.append((f"git_{key}", val.lower()))

    # Fixed forbidden OS path substrings
    for name, sub in (
        ("appdata", "appdata"),
        ("win_users_bs", "c:\\users\\"),
        ("win_users_fs", "c:/users/"),
        ("gitbash_users", "/c/users/"),
        ("docs_and_settings", "documents and settings"),
    ):
        ctx.forbidden_substrings_lower.append((name, sub))

    ctx.secret_literals = _collect_secret_literals(cfg)
    return ctx


def scrub_text(text: str, ctx: ScrubContext) -> str:
    """Scrub a single string deterministically."""
    if not text:
        return text
    out = text
    hits = 0

    for secret in ctx.secret_literals:
        if secret in out:
            out = out.replace(secret, "<REDACTED>")
            hits += 1

    for pat, repl in ctx.literal_replacements:
        out, n = pat.subn(repl, out)
        hits += n

    for pat, repl in PATH_REGEX_RULES:
        out, n = pat.subn(repl, out)
        hits += n

    out, n_email = EMAIL_RE.subn("<EMAIL>", out)
    hits += n_email

    for _, pat, repl in TOKEN_REGEX_RULES:
        out, n = pat.subn(repl, out)
        hits += n

    if hits > 0:
        ctx.stats["strings_scrubbed"] += 1
        ctx.stats["replacements"] += hits
    return out


def scrub_value(value: Any, ctx: ScrubContext) -> Any:
    """Recursively scrub strings in dicts/lists without touching keys, numbers, bools, or nulls."""
    if isinstance(value, str):
        return scrub_text(value, ctx)
    if isinstance(value, list):
        return [scrub_value(item, ctx) for item in value]
    if isinstance(value, dict):
        return {k: scrub_value(v, ctx) for k, v in value.items()}
    return value


def audit_bundle(out_dir: Path, ctx: ScrubContext) -> None:
    """Fail-closed byte scan over every file under out_dir (never prints matched secret!)."""
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = str(path.relative_to(out_dir)).replace("\\", "/")
        text = path.read_text(encoding="utf-8", errors="replace")
        lower = text.lower()
        rel_lower = rel.lower()

        for secret in ctx.secret_literals:
            if secret in text:
                raise ScrubAuditError(f"Audit failed rule=secret_literal file={rel}")

        for rule_name, sub_lower in ctx.forbidden_substrings_lower:
            if sub_lower in lower or sub_lower in rel_lower:
                raise ScrubAuditError(f"Audit failed rule={rule_name} file={rel}")

        for rule_name, pat, _ in TOKEN_REGEX_RULES:
            if pat.search(text):
                raise ScrubAuditError(f"Audit failed rule={rule_name} file={rel}")
