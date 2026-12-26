"""Model catalog, provider profile resolution, and pricing snapshot loader."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import httpx

from backend.config import PROJECT_ROOT, Settings

_OPENROUTER_ID_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._:-]+$")


@dataclass(frozen=True)
class ModelProfile:
    model_id: str
    provider: str
    label: str
    short_label: str
    base_url: str
    api_key_env: str
    max_token_param: str
    effort_style: str
    omit_sampling: bool
    extra_body: dict[str, Any]
    supports_cache_ttl: bool
    context_length: int
    allowed_efforts: tuple[str, ...]
    omit_effort_if_unsupported: bool = False


class ModelRegistry:
    """Loads config/models.json and merges live OpenRouter pricing with fallback snapshot."""

    def __init__(self, config_dir: Optional[Path] = None) -> None:
        self._config_dir = config_dir or (PROJECT_ROOT / "config")
        self._models_raw: dict[str, Any] = json.loads(
            (self._config_dir / "models.json").read_text(encoding="utf-8")
        )
        self._fallback_raw: dict[str, Any] = json.loads(
            (self._config_dir / "pricing_fallback.json").read_text(encoding="utf-8")
        )
        self._live_pricing: dict[str, dict[str, Any]] = {}
        self._all_openrouter: dict[str, dict[str, Any]] = {}
        self._live_fetched_at: Optional[float] = None

    @property
    def default_executor_model(self) -> str:
        return str(self._models_raw["default_executor_model"])

    @property
    def default_orchestrator_model(self) -> str:
        return str(self._models_raw["default_orchestrator_model"])

    @property
    def default_concurrency_cap(self) -> int:
        return int(self._models_raw.get("default_concurrency_cap", 10))

    @property
    def providers(self) -> dict[str, dict[str, Any]]:
        return dict(self._models_raw["providers"])

    @property
    def model_ids(self) -> list[str]:
        return list(self._models_raw["models"].keys())

    def has_model(self, model_id: str) -> bool:
        if model_id in self._models_raw["models"]:
            return True
        if not _OPENROUTER_ID_RE.match(model_id):
            return False
        base_id = model_id.split(":")[0]
        return model_id in self._all_openrouter or base_id in self._all_openrouter

    def list_catalog_models(self) -> list[dict[str, Any]]:
        """Return curated models + full live OpenRouter catalog for the searchable picker."""
        items: dict[str, dict[str, Any]] = {}
        for mid in self.model_ids:
            prof = self.resolve_profile(mid)
            items[mid] = {
                "id": mid,
                "label": prof.label,
                "short_label": prof.short_label,
                "provider": prof.provider,
                "context_length": prof.context_length,
                "pricing": self.get_pricing(mid),
                "curated": True,
            }
        for mid, entry in self._all_openrouter.items():
            if mid not in items:
                items[mid] = {
                    "id": mid,
                    "label": entry["name"],
                    "short_label": mid.split("/")[-1][:18],
                    "provider": "openrouter",
                    "context_length": entry["context_length"],
                    "pricing": entry["pricing"],
                    "curated": False,
                }
        return list(items.values())

    def resolve_profile(self, model_id: str) -> ModelProfile:
        if model_id not in self._models_raw["models"]:
            base_id = model_id.split(":")[0]
            live_entry = self._all_openrouter.get(model_id) or self._all_openrouter.get(base_id)
            if not live_entry or not _OPENROUTER_ID_RE.match(model_id):
                raise ValueError(f"Unknown model_id (not in allowlist or OpenRouter catalog): {model_id!r}")
            p = self._models_raw["providers"]["openrouter"]
            return ModelProfile(
                model_id=model_id,
                provider="openrouter",
                label=str(live_entry.get("name") or model_id),
                short_label=model_id.split("/")[-1][:18],
                base_url=str(p["base_url"]).rstrip("/"),
                api_key_env=str(p["api_key_env"]),
                max_token_param=str(p.get("max_token_param", "max_tokens")),
                effort_style=str(p.get("effort_style", "top_level")),
                omit_sampling=bool(p.get("omit_sampling", True)),
                extra_body=dict(p.get("extra_body") or {}),
                supports_cache_ttl=bool(p.get("supports_cache_ttl", False)),
                context_length=int(live_entry.get("context_length") or 128000),
                allowed_efforts=("low", "high", "max"),
                omit_effort_if_unsupported=True,
            )
        m = self._models_raw["models"][model_id]
        prov_name = m["provider"]
        p = self._models_raw["providers"][prov_name]
        overrides = m.get("param_overrides") or {}
        extra_body = dict(p.get("extra_body") or {})
        extra_body.update(overrides.get("extra_body") or {})

        live = self._live_pricing.get(model_id) or {}
        ctx = int(live.get("context_length") or m.get("context_length") or 128000)

        return ModelProfile(
            model_id=model_id,
            provider=prov_name,
            label=str(m.get("label", model_id)),
            short_label=str(m.get("short_label", model_id)),
            base_url=str(p["base_url"]).rstrip("/"),
            api_key_env=str(p["api_key_env"]),
            max_token_param=str(overrides.get("max_token_param", p.get("max_token_param", "max_tokens"))),
            effort_style=str(overrides.get("effort_style", p.get("effort_style", "top_level"))),
            omit_sampling=bool(overrides.get("omit_sampling", p.get("omit_sampling", True))),
            extra_body=extra_body,
            supports_cache_ttl=bool(overrides.get("supports_cache_ttl", p.get("supports_cache_ttl", False))),
            context_length=ctx,
            allowed_efforts=tuple(m.get("allowed_efforts") or ("low", "high", "max")),
            omit_effort_if_unsupported=bool(overrides.get("omit_effort_if_unsupported", False)),
        )

    def get_pricing(self, model_id: str) -> dict[str, Any]:
        """Return merged pricing entry for model_id (live OpenRouter preferred, else fallback)."""
        if model_id in self._live_pricing:
            return dict(self._live_pricing[model_id])
        base_id = model_id.split(":")[0]
        if model_id in self._all_openrouter:
            return dict(self._all_openrouter[model_id]["pricing"])
        if base_id in self._all_openrouter:
            return dict(self._all_openrouter[base_id]["pricing"])
        fb_models = self._fallback_raw.get("models") or {}
        entry = fb_models.get(model_id) or fb_models.get(base_id) or {}
        return {
            "input_per_m": entry.get("input_per_m"),
            "output_per_m": entry.get("output_per_m"),
            "cache_read_per_m": entry.get("cache_read_per_m"),
            "cache_write_per_m": entry.get("cache_write_per_m"),
            "context_length": entry.get("context_length"),
            "source": "fallback_snapshot",
        }

    def pricing_snapshot(self, model_ids: Optional[list[str]] = None) -> dict[str, dict[str, Any]]:
        ids = model_ids if model_ids is not None else self.model_ids
        return {mid: self.get_pricing(mid) for mid in ids}

    async def refresh_live_pricing(self, timeout_s: float = 10.0) -> bool:
        """Fetch live OpenRouter /models catalog once (best-effort, <=10s)."""
        or_prov = self._models_raw["providers"].get("openrouter")
        if not or_prov or not or_prov.get("pricing_url"):
            return False
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.get(or_prov["pricing_url"])
                resp.raise_for_status()
                data = resp.json().get("data") or []
        except Exception:
            return False

        by_id = {m.get("id"): m for m in data if isinstance(m, dict) and m.get("id")}

        def _per_m(val: Any) -> Optional[float]:
            if val is None or val == "":
                return None
            return round(float(val) * 1_000_000, 8)

        all_or: dict[str, dict[str, Any]] = {}
        for mid, m in by_id.items():
            p = m.get("pricing") or {}
            ctx = int(m["context_length"]) if m.get("context_length") else 128000
            all_or[mid] = {
                "name": str(m.get("name") or mid),
                "context_length": ctx,
                "pricing": {
                    "input_per_m": _per_m(p.get("prompt")),
                    "output_per_m": _per_m(p.get("completion")),
                    "cache_read_per_m": _per_m(p.get("input_cache_read")),
                    "cache_write_per_m": _per_m(p.get("input_cache_write")),
                    "context_length": ctx,
                    "source": "openrouter_live",
                },
            }
        if all_or:
            self._all_openrouter = all_or

        updated: dict[str, dict[str, Any]] = {}
        for mid in self.model_ids:
            base_id = mid.split(":")[0]
            m = by_id.get(mid) or by_id.get(base_id)
            if not m:
                continue
            p = m.get("pricing") or {}
            updated[mid] = {
                "input_per_m": _per_m(p.get("prompt")),
                "output_per_m": _per_m(p.get("completion")),
                "cache_read_per_m": _per_m(p.get("input_cache_read")),
                "cache_write_per_m": _per_m(p.get("input_cache_write")),
                "context_length": int(m["context_length"]) if m.get("context_length") else None,
                "source": "openrouter_live",
            }
        if updated or all_or:
            self._live_pricing = updated
            self._live_fetched_at = time.time()
            return True
        return False

    def estimate_worst_case_call_usd(self, model_id: str, max_output_tokens: int, est_input_tokens: int = 2000) -> float:
        """Conservative worst-case USD estimate for in-flight budget reservation."""
        p = self.get_pricing(model_id)
        in_p = float(p.get("input_per_m") or 0.5)
        out_p = float(p.get("output_per_m") or 2.0)
        return round(((est_input_tokens * in_p) + (max_output_tokens * out_p)) / 1_000_000, 8)


def load_models_config(settings: Optional[Settings] = None) -> ModelRegistry:
    cfg_dir = settings.config_dir if settings is not None else (PROJECT_ROOT / "config")
    return ModelRegistry(config_dir=cfg_dir)
