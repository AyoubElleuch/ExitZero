"""Application settings and canonical workspace paths."""

from __future__ import annotations

import os
import json
import re
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration loaded from environment and optional local .env."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    infron_api_key: Optional[str] = Field(default=None, alias="INFRON_API_KEY")
    openrouter_api_key: Optional[str] = Field(default=None, alias="OPENROUTER_API_KEY")
    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    openai_base_url: str = Field(default="https://api.openai.com/v1", alias="OPENAI_BASE_URL")
    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")
    google_api_key: Optional[str] = Field(default=None, alias="GOOGLE_API_KEY")
    anthropic_api_key: Optional[str] = Field(default=None, alias="ANTHROPIC_API_KEY")
    ai_gateway_api_key: Optional[str] = Field(default=None, alias="AI_GATEWAY_API_KEY")
    vercel_api_key: Optional[str] = Field(default=None, alias="VERCEL_API_KEY")
    custom_api_base_url: Optional[str] = Field(default=None, alias="CUSTOM_API_BASE_URL")
    custom_api_key: Optional[str] = Field(default=None, alias="CUSTOM_API_KEY")
    custom_provider_name: str = Field(default="Private", alias="CUSTOM_PROVIDER_NAME")
    custom_model_profiles: Optional[str] = Field(default=None, alias="CUSTOM_MODEL_PROFILES")
    custom_concurrency_cap: Optional[int] = Field(default=None, alias="CUSTOM_CONCURRENCY_CAP", ge=1, le=10)

    executor_model: Optional[str] = Field(default=None, alias="EXECUTOR_MODEL")
    orchestrator_model: Optional[str] = Field(default=None, alias="ORCHESTRATOR_MODEL")
    run_budget_usd: float = Field(default=2.0, alias="RUN_BUDGET_USD", gt=0.0)
    infron_budget_usd: Optional[float] = Field(default=None, alias="INFRON_BUDGET_USD")
    openrouter_budget_usd: Optional[float] = Field(default=None, alias="OPENROUTER_BUDGET_USD")
    openai_budget_usd: Optional[float] = Field(default=None, alias="OPENAI_BUDGET_USD")
    gemini_budget_usd: Optional[float] = Field(default=None, alias="GEMINI_BUDGET_USD")
    anthropic_budget_usd: Optional[float] = Field(default=None, alias="ANTHROPIC_BUDGET_USD")
    vercel_budget_usd: Optional[float] = Field(default=None, alias="VERCEL_BUDGET_USD")
    custom_budget_usd: Optional[float] = Field(default=None, alias="CUSTOM_BUDGET_USD")
    port: int = Field(default=8741, alias="PORT", ge=1, le=65535)
    env: Literal["production", "development"] = Field(default="production", alias="ENV")
    host: Literal["127.0.0.1"] = "127.0.0.1"

    def local_profiles(self) -> dict[str, dict]:
        """Explicit custom-only roster, including currently unavailable models.

        Opt-in, so ordinary deployments keep provider discovery unchanged. Values
        are operator-declared metadata, not observations or credentials.
        """
        if self.custom_model_profiles is None:
            return {}
        if not self.custom_api_base_url:
            raise ValueError("CUSTOM_MODEL_PROFILES requires CUSTOM_API_BASE_URL")
        profiles = json.loads(self.custom_model_profiles)
        if not isinstance(profiles, list) or not profiles:
            raise ValueError("CUSTOM_MODEL_PROFILES must be a nonempty JSON list")
        result = {}
        for profile in profiles:
            if not isinstance(profile, dict) or set(profile) - {"id", "label", "runtime_effort"}:
                raise ValueError("invalid custom model profile")
            raw = profile.get("id")
            if not isinstance(raw, str) or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,256}", raw):
                raise ValueError("invalid custom model id")
            mid = "custom::" + raw
            if mid in result:
                raise ValueError("duplicate custom model id")
            label = profile.get("label", raw)
            effort = profile.get("runtime_effort")
            if not isinstance(label, str) or not label.strip() or len(label) > 120 or (effort is not None and (not isinstance(effort, str) or not effort.strip() or len(effort) > 40)):
                raise ValueError("invalid custom model display metadata")
            result[mid] = {"label": label, "runtime_effort": effort}
        return result

    @property
    def custom_only(self) -> bool:
        return self.custom_model_profiles is not None

    @property
    def project_root(self) -> Path:
        return PROJECT_ROOT

    @property
    def config_dir(self) -> Path:
        return self.project_root / "config"

    @property
    def tasks_dir(self) -> Path:
        return self.project_root / "tasks"

    @property
    def runs_dir(self) -> Path:
        return self.project_root / "runs"

    @property
    def data_dir(self) -> Path:
        return self.project_root / "data"

    @property
    def frontend_dir(self) -> Path:
        return self.project_root / "frontend"

    def api_key_for_env(self, env_name: str) -> Optional[str]:
        """Return configured secret for a named provider env var."""
        if env_name == "INFRON_API_KEY":
            return self.infron_api_key or None
        if env_name == "OPENROUTER_API_KEY":
            return self.openrouter_api_key or None
        if env_name == "OPENAI_API_KEY":
            return self.openai_api_key or None
        if env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            return self.gemini_api_key or self.google_api_key or None
        if env_name == "ANTHROPIC_API_KEY":
            return self.anthropic_api_key or None
        if env_name in ("AI_GATEWAY_API_KEY", "VERCEL_API_KEY"):
            return self.ai_gateway_api_key or self.vercel_api_key or None
        if env_name == "CUSTOM_API_KEY":
            return self.custom_api_key or None
        return None

    def all_secret_values(self) -> list[str]:
        """Return all non-empty configured API keys for error sanitization."""
        vals = [
            self.infron_api_key,
            self.openrouter_api_key,
            self.openai_api_key,
            self.gemini_api_key,
            self.google_api_key,
            self.anthropic_api_key,
            self.ai_gateway_api_key,
            self.vercel_api_key,
            self.custom_api_key,
        ]
        return [v for v in vals if v]

    def is_provider_configured(self, provider: str) -> bool:
        if self.custom_only and provider != "custom":
            return False
        if provider == "infron":
            return bool(self.infron_api_key)
        if provider == "openrouter":
            return bool(self.openrouter_api_key)
        if provider == "openai":
            return bool(self.openai_api_key)
        if provider == "google":
            return bool(self.gemini_api_key or self.google_api_key)
        if provider == "anthropic":
            return bool(self.anthropic_api_key)
        if provider == "vercel":
            return bool(self.ai_gateway_api_key or self.vercel_api_key)
        if provider == "custom":
            return bool(self.custom_api_base_url)
        return False


def mask_secret(val: Optional[str]) -> Optional[str]:
    """Return a non-sensitive masked preview of an API key."""
    if not val:
        return None
    s = val.strip()
    if not s:
        return None
    if len(s) <= 8:
        return "••••••••"
    return f"{s[:5]}••••{s[-4:]}"


_ENV_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")


def update_env_file(env_path: Path, updates: dict[str, Optional[str]]) -> None:
    """Atomically update or remove keys in a local .env file while preserving comments and other keys."""
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    handled: set[str] = set()
    new_lines: list[str] = []

    for line in lines:
        m = _ENV_LINE_RE.match(line)
        if m and m.group(1) in updates:
            key = m.group(1)
            handled.add(key)
            val = updates[key]
            if val is not None and val.strip() != "":
                clean = val.strip().replace("\r", "").replace("\n", "")
                new_lines.append(f"{key}={clean}")
            # If None or "", omit the line to clear it
        else:
            new_lines.append(line)

    for key, val in updates.items():
        if key not in handled and val is not None and val.strip() != "":
            clean = val.strip().replace("\r", "").replace("\n", "")
            new_lines.append(f"{key}={clean}")

    content = "\n".join(new_lines).rstrip("\n") + "\n" if new_lines else ""
    tmp = env_path.with_suffix(".env.tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, env_path)
