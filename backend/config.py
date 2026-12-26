"""Application settings and canonical workspace paths."""

from __future__ import annotations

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

    openrouter_api_key: Optional[str] = Field(default=None, alias="OPENROUTER_API_KEY")
    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    openai_base_url: str = Field(default="https://api.openai.com/v1", alias="OPENAI_BASE_URL")
    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")
    google_api_key: Optional[str] = Field(default=None, alias="GOOGLE_API_KEY")
    anthropic_api_key: Optional[str] = Field(default=None, alias="ANTHROPIC_API_KEY")
    custom_api_base_url: Optional[str] = Field(default=None, alias="CUSTOM_API_BASE_URL")
    custom_api_key: Optional[str] = Field(default=None, alias="CUSTOM_API_KEY")
    custom_provider_name: str = Field(default="Private", alias="CUSTOM_PROVIDER_NAME")

    executor_model: Optional[str] = Field(default=None, alias="EXECUTOR_MODEL")
    orchestrator_model: Optional[str] = Field(default=None, alias="ORCHESTRATOR_MODEL")
    run_budget_usd: float = Field(default=2.0, alias="RUN_BUDGET_USD", gt=0.0)
    port: int = Field(default=8741, alias="PORT", ge=1, le=65535)
    env: Literal["production", "development"] = Field(default="production", alias="ENV")
    host: Literal["127.0.0.1"] = "127.0.0.1"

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
        if env_name == "OPENROUTER_API_KEY":
            return self.openrouter_api_key or None
        if env_name == "OPENAI_API_KEY":
            return self.openai_api_key or None
        if env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            return self.gemini_api_key or self.google_api_key or None
        if env_name == "ANTHROPIC_API_KEY":
            return self.anthropic_api_key or None
        if env_name == "CUSTOM_API_KEY":
            return self.custom_api_key or None
        return None

    def all_secret_values(self) -> list[str]:
        """Return all non-empty configured API keys for error sanitization."""
        vals = [
            self.openrouter_api_key,
            self.openai_api_key,
            self.gemini_api_key,
            self.google_api_key,
            self.anthropic_api_key,
            self.custom_api_key,
        ]
        return [v for v in vals if v]

    def is_provider_configured(self, provider: str) -> bool:
        if provider == "openrouter":
            return bool(self.openrouter_api_key)
        if provider == "openai":
            return bool(self.openai_api_key)
        if provider == "google":
            return bool(self.gemini_api_key or self.google_api_key)
        if provider == "anthropic":
            return bool(self.anthropic_api_key)
        if provider == "custom":
            return bool(self.custom_api_base_url)
        return False
