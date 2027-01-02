"""Universal multi-provider model catalog, profile resolution, and live discovery."""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import httpx

from backend.config import PROJECT_ROOT, Settings

_OPENROUTER_ID_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._:-]+$")
_DIRECT_ID_RE = re.compile(r"^(openai|google|anthropic|vercel|custom)::[A-Za-z0-9._:/-]+$")

_OPENAI_EXCLUDE_TOKENS = (
    "embedding",
    "whisper",
    "tts",
    "dall-e",
    "moderation",
    "transcribe",
    "realtime",
    "audio",
    "image",
    "babbage",
    "davinci",
    "sora",
)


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
    api_protocol: str = "openai"  # "openai" | "anthropic"
    upstream_model: str = ""
    requires_api_key: bool = True

    def effective_upstream_model(self) -> str:
        return self.upstream_model or self.model_id


class ConcurrencyCapError(ValueError):
    """Requested concurrency exceeds the configured custom-only cap."""


class ModelRegistry:
    """Loads config/models.json and merges live model discovery across all configured providers."""

    def __init__(self, config_dir: Optional[Path] = None, settings: Optional[Settings] = None) -> None:
        self._config_dir = config_dir or (PROJECT_ROOT / "config")
        self._settings = settings or Settings()
        self._local_profiles = self._settings.local_profiles()
        self._custom_discovery_ok = False
        self._models_raw: dict[str, Any] = json.loads(
            (self._config_dir / "models.json").read_text(encoding="utf-8")
        )
        self._fallback_raw: dict[str, Any] = json.loads(
            (self._config_dir / "pricing_fallback.json").read_text(encoding="utf-8")
        )
        self._live_pricing: dict[str, dict[str, Any]] = {}
        self._all_openrouter: dict[str, dict[str, Any]] = {}
        self._direct_catalog: dict[str, dict[str, Any]] = {}
        self._live_fetched_at: Optional[float] = None

    @property
    def default_executor_model(self) -> str:
        if self._local_profiles:
            return next((mid for mid in self._local_profiles if mid in self._direct_catalog), next(iter(self._local_profiles)))
        return str(self._models_raw["default_executor_model"])

    @property
    def default_orchestrator_model(self) -> str:
        if self._local_profiles:
            return self.default_executor_model
        return str(self._models_raw["default_orchestrator_model"])

    @property
    def default_concurrency_cap(self) -> int:
        if self._local_profiles and self._settings.custom_concurrency_cap is not None:
            return self._settings.custom_concurrency_cap
        return int(self._models_raw.get("default_concurrency_cap", 10))

    def validate_concurrency_cap(self, requested: int) -> None:
        """Reject over-cap local requests without clamping benchmark labels."""
        if self._settings.custom_only and requested > self.default_concurrency_cap:
            raise ConcurrencyCapError("Concurrency exceeds configured custom-only cap")

    @property
    def providers(self) -> dict[str, dict[str, Any]]:
        out = dict(self._models_raw["providers"])
        out.setdefault(
            "openai",
            {
                "label": "OpenAI",
                "base_url": self._settings.openai_base_url.rstrip("/"),
                "api_key_env": "OPENAI_API_KEY",
                "api_protocol": "openai",
            },
        )
        out.setdefault(
            "google",
            {
                "label": "Google Gemini",
                "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
                "api_key_env": "GEMINI_API_KEY",
                "api_protocol": "openai",
            },
        )
        out.setdefault(
            "anthropic",
            {
                "label": "Anthropic",
                "base_url": "https://api.anthropic.com/v1",
                "api_key_env": "ANTHROPIC_API_KEY",
                "api_protocol": "anthropic",
            },
        )
        out.setdefault(
            "vercel",
            {
                "label": "Vercel",
                "base_url": "https://ai-gateway.vercel.sh/v1",
                "api_key_env": "AI_GATEWAY_API_KEY",
                "api_protocol": "openai",
            },
        )
        if self._settings.custom_api_base_url:
            out["custom"] = {
                "label": self._settings.custom_provider_name or "Private",
                "base_url": self._settings.custom_api_base_url.rstrip("/"),
                "api_key_env": "CUSTOM_API_KEY",
                "api_protocol": "openai",
            }
        return out

    @property
    def model_ids(self) -> list[str]:
        if self._local_profiles:
            return list(self._local_profiles)
        return [
            mid for mid, profile in self._models_raw["models"].items()
            if profile["provider"] != "infron" or self._settings.is_provider_configured("infron")
        ]

    def configured_providers(self) -> list[dict[str, Any]]:
        """Return metadata for all supported providers and whether each is configured."""
        provs = self.providers
        result: list[dict[str, Any]] = []
        for pid in (("custom",) if self._local_profiles else ("openrouter", "openai", "google", "anthropic", "vercel", "infron", "custom")):
            if pid == "custom" and not self._settings.custom_api_base_url:
                continue
            p = provs.get(pid) or {}
            result.append(
                {
                    "id": pid,
                    "label": str(p.get("label") or pid.title()),
                    "configured": self._settings.is_provider_configured(pid),
                }
            )
        return result

    def has_model(self, model_id: str) -> bool:
        if self._local_profiles:
            return model_id in self._local_profiles and self._custom_discovery_ok and model_id in self._direct_catalog
        if model_id in self._models_raw["models"]:
            return True
        if _DIRECT_ID_RE.match(model_id):
            prov = model_id.split("::", 1)[0]
            return self._settings.is_provider_configured(prov) or model_id in self._direct_catalog
        if _OPENROUTER_ID_RE.match(model_id):
            base_id = model_id.split(":")[0]
            return model_id in self._all_openrouter or base_id in self._all_openrouter
        return False

    def _infer_direct_efforts(self, provider: str, raw_id: str, meta: Optional[dict[str, Any]] = None) -> list[str]:
        """Resolve reasoning effort levels for direct-provider models using live metadata + OpenRouter cross-ref."""
        # 1. If the provider endpoint itself returned supported_parameters (e.g. LiteLLM / OpenRouter-compatible)
        if meta and isinstance(meta.get("supported_parameters"), list):
            sp = set(meta["supported_parameters"])
            if "reasoning_effort" in sp:
                return ["low", "medium", "high", "max"]
            if "reasoning" in sp or "include_reasoning" in sp:
                return ["low", "high", "max"]
            return []

        # 2. Cross-reference against OpenRouter's public live catalog (no API key needed)
        or_prefix = {"openai": "openai", "google": "google", "anthropic": "anthropic"}.get(provider)
        if or_prefix and self._all_openrouter:
            candidates = [f"{or_prefix}/{raw_id}", f"{or_prefix}/{raw_id.replace('-', '.')}"]
            for cand in candidates:
                hit = self._all_openrouter.get(cand)
                if hit and "efforts" in hit:
                    return list(hit["efforts"])

        # 3. Clean provider-aware fallback for brand-new or private models
        low = raw_id.lower()
        if provider == "openai":
            if low.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6")) or "codex" in low:
                return ["low", "medium", "high", "max"]
            return []
        if provider == "google":
            if any(k in low for k in ("gemini-2.5", "gemini-3", "gemini-4", "thinking")):
                return ["low", "medium", "high", "max"]
            return []
        if provider == "anthropic":
            if any(k in low for k in ("3-7", "3.7", "-4", ".4", "-5", ".5", "opus-4", "sonnet-4")):
                return ["low", "medium", "high", "max"]
            return []
        return ["low", "medium", "high", "max"]

    def _openrouter_entry(self, model_id: str) -> Optional[dict[str, Any]]:
        if model_id.startswith("infron::"):
            return None
        return self._all_openrouter.get(model_id) or self._all_openrouter.get(model_id.split(":")[0])

    def list_catalog_models(self) -> list[dict[str, Any]]:
        """Return curated models + live discovered models from ALL configured providers."""
        items: dict[str, dict[str, Any]] = {}
        if self._local_profiles:
            for mid, profile in self._local_profiles.items():
                entry = self._direct_catalog.get(mid) or {}
                items[mid] = {
                    "id": mid, "label": profile["label"], "short_label": profile["label"][:18],
                    "provider": "custom", "context_length": entry.get("context_length"),
                    "pricing": entry.get("pricing"), "efforts": ["low"], "curated": True,
                    "availability": ("available" if self.has_model(mid) else "offline" if self._custom_discovery_ok else "unknown"),
                    "configured_runtime_effort": profile.get("runtime_effort"),
                }
            return list(items.values())

        # 1. Direct provider discovered models (OpenAI, Google, Anthropic, Vercel, Custom)
        for mid, entry in self._direct_catalog.items():
            raw_id = mid.split("::", 1)[1] if "::" in mid else mid
            efforts = entry.get("efforts")
            if efforts is None:
                efforts = self._infer_direct_efforts(entry["provider"], raw_id, entry.get("raw_meta"))
            items[mid] = {
                "id": mid,
                "label": entry["name"],
                "short_label": entry["short_label"],
                "provider": entry["provider"],
                "context_length": entry["context_length"],
                "pricing": entry["pricing"],
                "efforts": efforts,
                "curated": entry["provider"] != "vercel",
            }

        # 2. Curated models from config/models.json
        for mid in self.model_ids:
            prof = self.resolve_profile(mid)
            live_entry = self._openrouter_entry(mid)
            efforts = (
                live_entry["efforts"]
                if live_entry and "efforts" in live_entry
                else list(prof.allowed_efforts)
            )
            items[mid] = {
                "id": mid,
                "label": prof.label,
                "short_label": prof.short_label,
                "provider": prof.provider,
                "context_length": prof.context_length,
                "pricing": self.get_pricing(mid),
                "efforts": efforts,
                "curated": True,
            }

        # 3. Full live OpenRouter catalog (490+ models)
        for mid, entry in self._all_openrouter.items():
            if mid not in items:
                items[mid] = {
                    "id": mid,
                    "label": entry["name"],
                    "short_label": mid.split("/")[-1][:18],
                    "provider": "openrouter",
                    "context_length": entry["context_length"],
                    "pricing": entry["pricing"],
                    "efforts": entry.get("efforts", ["low", "high", "max"]),
                    "curated": False,
                }
        return list(items.values())

    def _resolve_direct_profile(self, model_id: str) -> ModelProfile:
        prov, raw_model = model_id.split("::", 1)
        entry = self._direct_catalog.get(model_id) or {}
        if self._local_profiles and model_id in self._local_profiles:
            entry = {**entry, "name": self._local_profiles[model_id]["label"]}
        short = raw_model.split("/")[-1][:18]
        label = str(entry.get("name") or raw_model)
        ctx = int(entry.get("context_length") or 128000)

        if prov == "openai":
            is_reasoning = raw_model.startswith(("o1", "o3", "o4", "gpt-5"))
            return ModelProfile(
                model_id=model_id,
                provider="openai",
                label=label,
                short_label=short,
                base_url=self._settings.openai_base_url.rstrip("/"),
                api_key_env="OPENAI_API_KEY",
                max_token_param="max_completion_tokens" if is_reasoning else "max_tokens",
                effort_style="top_level",
                omit_sampling=is_reasoning,
                extra_body={},
                supports_cache_ttl=False,
                context_length=ctx,
                allowed_efforts=("low", "medium", "high", "max"),
                omit_effort_if_unsupported=not is_reasoning,
                api_protocol="openai",
                upstream_model=raw_model,
                requires_api_key=True,
            )

        if prov == "google":
            return ModelProfile(
                model_id=model_id,
                provider="google",
                label=label,
                short_label=short,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                api_key_env="GEMINI_API_KEY",
                max_token_param="max_tokens",
                effort_style="top_level",
                omit_sampling=False,
                extra_body={},
                supports_cache_ttl=False,
                context_length=int(entry.get("context_length") or 1_048_576),
                allowed_efforts=("low", "medium", "high", "max"),
                omit_effort_if_unsupported=True,
                api_protocol="openai",
                upstream_model=raw_model,
                requires_api_key=True,
            )

        if prov == "anthropic":
            return ModelProfile(
                model_id=model_id,
                provider="anthropic",
                label=label,
                short_label=short,
                base_url="https://api.anthropic.com/v1",
                api_key_env="ANTHROPIC_API_KEY",
                max_token_param="max_tokens",
                effort_style="anthropic_thinking",
                omit_sampling=False,
                extra_body={},
                supports_cache_ttl=False,
                context_length=int(entry.get("context_length") or 200_000),
                allowed_efforts=("low", "medium", "high", "max"),
                omit_effort_if_unsupported=True,
                api_protocol="anthropic",
                upstream_model=raw_model,
                requires_api_key=True,
            )

        if prov == "vercel":
            efforts = tuple(entry.get("efforts") or ("low", "medium", "high", "max"))
            return ModelProfile(
                model_id=model_id,
                provider="vercel",
                label=label,
                short_label=short,
                base_url="https://ai-gateway.vercel.sh/v1",
                api_key_env="AI_GATEWAY_API_KEY",
                max_token_param="max_tokens",
                effort_style="top_level",
                omit_sampling=True,
                extra_body={},
                supports_cache_ttl=False,
                context_length=ctx,
                allowed_efforts=efforts,
                omit_effort_if_unsupported=True,
                api_protocol="openai",
                upstream_model=raw_model,
                requires_api_key=True,
            )

        if prov == "custom":
            base = (self._settings.custom_api_base_url or "http://localhost:11434/v1").rstrip("/")
            return ModelProfile(
                model_id=model_id,
                provider="custom",
                label=label,
                short_label=short,
                base_url=base,
                api_key_env="CUSTOM_API_KEY",
                max_token_param="max_tokens",
                effort_style="top_level",
                omit_sampling=False,
                extra_body={},
                supports_cache_ttl=False,
                context_length=ctx,
                allowed_efforts=("low",) if self._local_profiles else ("low", "high", "max"),
                omit_effort_if_unsupported=True,
                api_protocol="openai",
                upstream_model=raw_model,
                requires_api_key=False,
            )

        raise ValueError(f"Unsupported direct provider: {prov}")

    def resolve_profile(self, model_id: str) -> ModelProfile:
        if self._local_profiles and model_id not in self._local_profiles:
            raise ValueError("model is outside the configured custom-only roster")
        if _DIRECT_ID_RE.match(model_id):
            return self._resolve_direct_profile(model_id)

        if model_id not in self._models_raw["models"]:
            base_id = model_id.split(":")[0]
            live_entry = self._all_openrouter.get(model_id) or self._all_openrouter.get(base_id)
            if not live_entry or not _OPENROUTER_ID_RE.match(model_id):
                raise ValueError(f"Unknown model_id (not in allowlist or provider catalogs): {model_id!r}")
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
                allowed_efforts=tuple(live_entry.get("efforts") or ("low", "medium", "high", "max")),
                omit_effort_if_unsupported=True,
                api_protocol="openai",
                upstream_model=model_id,
                requires_api_key=True,
            )

        m = self._models_raw["models"][model_id]
        prov_name = m["provider"]
        p = self._models_raw["providers"][prov_name]
        overrides = m.get("param_overrides") or {}
        extra_body = dict(p.get("extra_body") or {})
        extra_body.update(overrides.get("extra_body") or {})

        live = self._live_pricing.get(model_id) or {}
        ctx = int(live.get("context_length") or m.get("context_length") or 128000)

        live_or = self._openrouter_entry(model_id)
        if live_or and "efforts" in live_or:
            resolved_efforts = tuple(live_or["efforts"])
        else:
            resolved_efforts = tuple(m.get("allowed_efforts", ("low", "medium", "high", "max")))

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
            allowed_efforts=resolved_efforts,
            omit_effort_if_unsupported=bool(overrides.get("omit_effort_if_unsupported", False)),
            api_protocol="openai",
            upstream_model=m.get("upstream_model", model_id),
            requires_api_key=True,
        )

    def get_pricing(self, model_id: str) -> dict[str, Any]:
        """Return merged pricing entry for model_id (live preferred, else fallback)."""
        if model_id in self._live_pricing:
            return dict(self._live_pricing[model_id])
        if model_id in self._direct_catalog:
            return dict(self._direct_catalog[model_id]["pricing"])
        base_id = model_id.split(":")[0]
        live_or = self._openrouter_entry(model_id)
        if live_or:
            return dict(live_or["pricing"])
        fb_models = self._fallback_raw.get("models") or {}
        entry = fb_models.get(model_id) or fb_models.get(base_id) or {}
        return {
            "input_per_m": entry.get("input_per_m"),
            "output_per_m": entry.get("output_per_m"),
            "cache_read_per_m": entry.get("cache_read_per_m"),
            "cache_write_per_m": entry.get("cache_write_per_m"),
            "context_length": entry.get("context_length"),
            "source": "fallback_snapshot" if entry else "unavailable",
        }

    def pricing_snapshot(self, model_ids: Optional[list[str]] = None) -> dict[str, dict[str, Any]]:
        ids = model_ids if model_ids is not None else self.model_ids
        return {mid: self.get_pricing(mid) for mid in ids}

    async def _fetch_openrouter(self, timeout_s: float) -> bool:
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
            sp = set(m.get("supported_parameters") or [])
            if "reasoning_effort" in sp:
                efforts = ["low", "medium", "high", "max"]
            elif "reasoning" in sp or "include_reasoning" in sp:
                efforts = ["low", "high", "max"]
            else:
                efforts = []
            all_or[mid] = {
                "name": str(m.get("name") or mid),
                "context_length": ctx,
                "efforts": efforts,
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
            if self._models_raw["models"][mid]["provider"] != "openrouter":
                continue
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
            return True
        return False

    async def _fetch_openai(self, timeout_s: float) -> dict[str, dict[str, Any]]:
        key = self._settings.api_key_for_env("OPENAI_API_KEY")
        if not key:
            return {}
        base = self._settings.openai_base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"})
                resp.raise_for_status()
                data = resp.json().get("data") or []
        except Exception:
            return {}
        out: dict[str, dict[str, Any]] = {}
        for m in data:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            raw_id = str(m["id"])
            low = raw_id.lower()
            if any(tok in low for tok in _OPENAI_EXCLUDE_TOKENS):
                continue
            if not low.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-")):
                continue
            cid = f"openai::{raw_id}"
            out[cid] = {
                "name": f"OpenAI: {raw_id}",
                "short_label": raw_id[:18],
                "provider": "openai",
                "context_length": 128000,
                "pricing": {
                    "input_per_m": None,
                    "output_per_m": None,
                    "cache_read_per_m": None,
                    "cache_write_per_m": None,
                    "context_length": 128000,
                    "source": "openai_live",
                },
            }
        return out

    async def _fetch_google(self, timeout_s: float) -> dict[str, dict[str, Any]]:
        key = self._settings.api_key_for_env("GEMINI_API_KEY")
        if not key:
            return {}
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.get(
                    "https://generativelanguage.googleapis.com/v1beta/openai/models",
                    headers={"Authorization": f"Bearer {key}"},
                )
                resp.raise_for_status()
                data = resp.json().get("data") or []
        except Exception:
            return {}
        out: dict[str, dict[str, Any]] = {}
        for m in data:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            raw_id = str(m["id"])
            if raw_id.startswith("models/"):
                raw_id = raw_id[len("models/") :]
            low = raw_id.lower()
            if not low.startswith(("gemini-", "gemma-")):
                continue
            if any(tok in low for tok in ("embedding", "imagen", "veo", "tts")):
                continue
            cid = f"google::{raw_id}"
            out[cid] = {
                "name": f"Google: {raw_id}",
                "short_label": raw_id[:18],
                "provider": "google",
                "context_length": 1_048_576,
                "pricing": {
                    "input_per_m": None,
                    "output_per_m": None,
                    "cache_read_per_m": None,
                    "cache_write_per_m": None,
                    "context_length": 1_048_576,
                    "source": "google_live",
                },
            }
        return out

    async def _fetch_anthropic(self, timeout_s: float) -> dict[str, dict[str, Any]]:
        key = self._settings.api_key_for_env("ANTHROPIC_API_KEY")
        if not key:
            return {}
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.get(
                    "https://api.anthropic.com/v1/models",
                    headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                )
                resp.raise_for_status()
                data = resp.json().get("data") or []
        except Exception:
            return {}
        out: dict[str, dict[str, Any]] = {}
        for m in data:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            raw_id = str(m["id"])
            disp = str(m.get("display_name") or raw_id)
            cid = f"anthropic::{raw_id}"
            out[cid] = {
                "name": f"Anthropic: {disp}",
                "short_label": raw_id[:18],
                "provider": "anthropic",
                "context_length": 200_000,
                "pricing": {
                    "input_per_m": None,
                    "output_per_m": None,
                    "cache_read_per_m": None,
                    "cache_write_per_m": None,
                    "context_length": 200_000,
                    "source": "anthropic_live",
                },
            }
        return out

    async def _fetch_vercel(self, timeout_s: float) -> dict[str, dict[str, Any]]:
        key = self._settings.api_key_for_env("AI_GATEWAY_API_KEY")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.get("https://ai-gateway.vercel.sh/v1/models", headers=headers)
                resp.raise_for_status()
                data = resp.json().get("data") or []
        except Exception:
            return {}

        def _per_m(val: Any) -> Optional[float]:
            if val is None or val == "":
                return None
            try:
                return round(float(val) * 1_000_000, 8)
            except (TypeError, ValueError):
                return None

        allowed_effort_vals = ("low", "medium", "high", "max")
        out: dict[str, dict[str, Any]] = {}
        for m in data:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            if m.get("type") and m.get("type") != "language":
                continue
            raw_id = str(m["id"])
            ctx = int(m["context_window"]) if m.get("context_window") else 128000
            p = m.get("pricing") or {}

            efforts: list[str] = []
            ropts = m.get("reasoning_options")
            if isinstance(ropts, list):
                for opt in ropts:
                    if isinstance(opt, dict) and opt.get("type") == "effort" and isinstance(opt.get("values"), list):
                        efforts = [v for v in opt["values"] if v in allowed_effort_vals]
                        break
            if not efforts:
                sp = set(m.get("supported_parameters") or [])
                if "reasoning_effort" in sp:
                    efforts = ["low", "medium", "high", "max"]
                elif "reasoning" in sp or "include_reasoning" in sp:
                    efforts = ["low", "high", "max"]

            cid = f"vercel::{raw_id}"
            out[cid] = {
                "name": str(m.get("name") or raw_id),
                "short_label": raw_id.split("/")[-1][:18],
                "provider": "vercel",
                "context_length": ctx,
                "efforts": efforts,
                "pricing": {
                    "input_per_m": _per_m(p.get("input")),
                    "output_per_m": _per_m(p.get("output")),
                    "cache_read_per_m": _per_m(p.get("input_cache_read")),
                    "cache_write_per_m": _per_m(p.get("input_cache_write")),
                    "context_length": ctx,
                    "source": "vercel_live",
                },
            }
        return out

    async def _fetch_custom(self, timeout_s: float) -> dict[str, dict[str, Any]]:
        base = self._settings.custom_api_base_url
        if not base:
            return {}
        key = self._settings.api_key_for_env("CUSTOM_API_KEY")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.get(f"{base.rstrip('/')}/models", headers=headers)
                resp.raise_for_status()
                payload = resp.json()
                data = payload.get("data") if isinstance(payload, dict) else payload
                if not isinstance(data, list):
                    self._custom_discovery_ok = False
                    return {}
                self._custom_discovery_ok = True
        except Exception:
            self._custom_discovery_ok = False
            return {}
        pname = self._settings.custom_provider_name or "Private"
        out: dict[str, dict[str, Any]] = {}
        for m in data:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            raw_id = str(m["id"])
            cid = f"custom::{raw_id}"
            if self._local_profiles and cid not in self._local_profiles:
                continue
            raw_ctx = m.get("context_length") or m.get("max_model_len") or m.get("context_window") or m.get("max_input_tokens")
            ctx = raw_ctx if type(raw_ctx) is int and raw_ctx > 0 else None
            if not self._local_profiles and ctx is None:
                ctx = 128000
            out[cid] = {
                "name": f"{pname}: {raw_id}",
                "short_label": raw_id.split("/")[-1][:18],
                "provider": "custom",
                "context_length": ctx,
                "raw_meta": m,
                "pricing": {
                    "input_per_m": None,
                    "output_per_m": None,
                    "cache_read_per_m": None,
                    "cache_write_per_m": None,
                    "context_length": ctx,
                    "source": "custom_live",
                },
            }
        return out

    async def refresh_live_pricing(self, timeout_s: float = 10.0) -> bool:
        """Fetch live models & pricing across OpenRouter and all configured direct/private providers."""
        if self._local_profiles:
            # Never request public provider catalogs in explicit custom-only mode;
            # fresh absence/failure must invalidate availability instead of leaving
            # stale discovered models usable.
            self._direct_catalog = await self._fetch_custom(timeout_s)
            if self._custom_discovery_ok:
                self._live_fetched_at = time.time()
            return self._custom_discovery_ok
        or_ok, oai, goo, ant, ver, cust = await asyncio.gather(
            self._fetch_openrouter(timeout_s),
            self._fetch_openai(timeout_s),
            self._fetch_google(timeout_s),
            self._fetch_anthropic(timeout_s),
            self._fetch_vercel(timeout_s),
            self._fetch_custom(timeout_s),
        )
        merged: dict[str, dict[str, Any]] = {}
        merged.update(oai)
        merged.update(goo)
        merged.update(ant)
        merged.update(ver)
        merged.update(cust)
        if merged:
            self._direct_catalog = merged
        if or_ok or merged:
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
    cfg = settings or Settings()
    return ModelRegistry(config_dir=cfg.config_dir, settings=cfg)
