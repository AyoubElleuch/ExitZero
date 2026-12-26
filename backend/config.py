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
    moonshot_api_key: Optional[str] = Field(default=None, alias="MOONSHOT_API_KEY")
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
    def frontend_dir(self) -> Path:
        return self.project_root / "frontend"

    def api_key_for_env(self, env_name: str) -> Optional[str]:
        """Return configured secret for a named provider env var."""
        if env_name == "OPENROUTER_API_KEY":
            return self.openrouter_api_key or None
        if env_name == "MOONSHOT_API_KEY":
            return self.moonshot_api_key or None
        return None
