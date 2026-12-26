"""Phase 0 live API smoke probe for ExitZero.

Checks provider catalog reachability, verifies Kimi K3.2 Flash & fallback models
with explicit reasoning_effort / max_tokens / no-temperature requests, runs a
10-way burst concurrency test, and writes a redacted report to docs/api-probe.md.

Usage:
    python scripts/smoke_api.py --live --max-total-usd 0.50
"""

from __future__ import annotations

import argparse
import ast
import asyncio
import datetime
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Optional

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Settings


PROMPT_TINY = "Reply with ONLY a single python code block defining add(a, b) that returns a+b."
FENCE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def redact_secrets(text: str, secrets: list[str]) -> str:
    out = text
    for secret in secrets:
        if secret and len(secret) >= 6:
            out = out.replace(secret, "[REDACTED_API_KEY]")
    return out


def extract_python_ok(content: str) -> bool:
    if not content or not content.strip():
        return False
    matches = FENCE_RE.findall(content)
    candidate = matches[-1].strip() if matches else content.strip()
    try:
        ast.parse(candidate)
        return "def add" in candidate
    except SyntaxError:
        return False


def compute_token_cost(usage: dict[str, Any], price: dict[str, Any]) -> Optional[float]:
    if not price:
        return None
    in_p = price.get("input_per_m")
    out_p = price.get("output_per_m")
    if in_p is None or out_p is None:
        return None
    prompt_t = int(usage.get("prompt_tokens") or 0)
    comp_t = int(usage.get("completion_tokens") or 0)
    details = usage.get("prompt_tokens_details") or {}
    cached_t = int(details.get("cached_tokens") or usage.get("prompt_cache_hit_tokens") or 0)
    uncached_t = max(0, prompt_t - cached_t)
    cache_p = price.get("cache_read_per_m")
    cache_rate = cache_p if cache_p is not None else in_p
    return round(((uncached_t * in_p) + (cached_t * cache_rate) + (comp_t * out_p)) / 1_000_000, 8)


async def probe_catalog(client: httpx.AsyncClient, provider_name: str, prov: dict[str, Any], api_key: Optional[str]) -> dict[str, Any]:
    url = f"{prov['base_url'].rstrip('/')}/models"
    headers: dict[str, str] = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    t0 = time.perf_counter()
    try:
        resp = await client.get(url, headers=headers, timeout=15.0)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        info: dict[str, Any] = {"provider": provider_name, "status": resp.status_code, "latency_ms": ms}
        if resp.status_code == 200:
            data = resp.json().get("data", [])
            ids = [m.get("id") for m in data if isinstance(m, dict)]
            info["model_count"] = len(ids)
            info["has_k32_flash"] = any("k3.2-flash" in (mid or "") for mid in ids)
        else:
            info["error"] = resp.text[:240]
        return info
    except Exception as exc:
        return {
            "provider": provider_name,
            "status": None,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "error": str(exc)[:240],
        }


async def probe_completion(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    api_key: str,
    model_id: str,
    max_token_param: str,
    max_tokens: int,
    effort: str,
    effort_style: str,
    extra_body: dict[str, Any],
    price: dict[str, Any],
    stream: bool = True,
) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": model_id,
        "messages": [{"role": "user", "content": PROMPT_TINY}],
        max_token_param: max_tokens,
        "stream": stream,
    }
    if effort_style == "top_level":
        body["reasoning_effort"] = effort
    elif effort_style == "reasoning_obj":
        body["reasoning"] = {"effort": effort}
    for k, v in (extra_body or {}).items():
        if k not in body:
            body[k] = v
    if stream and "stream_options" not in body:
        body["stream_options"] = {"include_usage": True}

    t0 = time.perf_counter()
    ttft_ms: Optional[float] = None
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    usage: dict[str, Any] = {}
    req_id: Optional[str] = None
    echoed_model: Optional[str] = None
    provider_field: Optional[str] = None
    finish_reason: Optional[str] = None

    try:
        if stream:
            async with client.stream("POST", url, headers=headers, json=body, timeout=120.0) as resp:
                status = resp.status_code
                if status != 200:
                    err_body = (await resp.aread()).decode("utf-8", errors="replace")[:500]
                    return {
                        "model": model_id,
                        "effort": effort,
                        "effort_style": effort_style,
                        "stream": stream,
                        "status": status,
                        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                        "error": err_body,
                    }
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if not payload or payload == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(payload)
                    except json.JSONDecodeError:
                        continue
                    req_id = req_id or chunk.get("id")
                    echoed_model = echoed_model or chunk.get("model")
                    provider_field = provider_field or chunk.get("provider")
                    if chunk.get("usage"):
                        usage = chunk["usage"]
                    for choice in chunk.get("choices") or []:
                        if choice.get("finish_reason"):
                            finish_reason = choice["finish_reason"]
                        delta = choice.get("delta") or {}
                        c = delta.get("content")
                        r = delta.get("reasoning_content") or delta.get("reasoning")
                        if (c or r) and ttft_ms is None:
                            ttft_ms = round((time.perf_counter() - t0) * 1000, 1)
                        if c:
                            content_parts.append(c)
                        if r:
                            reasoning_parts.append(r)
        else:
            resp = await client.post(url, headers=headers, json=body, timeout=120.0)
            status = resp.status_code
            if status != 200:
                return {
                    "model": model_id,
                    "effort": effort,
                    "effort_style": effort_style,
                    "stream": stream,
                    "status": status,
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "error": resp.text[:500],
                }
            data = resp.json()
            req_id = data.get("id")
            echoed_model = data.get("model")
            provider_field = data.get("provider")
            usage = data.get("usage") or {}
            choices = data.get("choices") or []
            if choices:
                finish_reason = choices[0].get("finish_reason")
                msg = choices[0].get("message") or {}
                if msg.get("content"):
                    content_parts.append(msg["content"])
                rc = msg.get("reasoning_content") or msg.get("reasoning")
                if rc:
                    reasoning_parts.append(rc)
    except Exception as exc:
        return {
            "model": model_id,
            "effort": effort,
            "effort_style": effort_style,
            "stream": stream,
            "status": None,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "error": str(exc)[:400],
        }

    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    content = "".join(content_parts)
    comp_details = usage.get("completion_tokens_details") or {}
    prompt_details = usage.get("prompt_tokens_details") or {}
    reported_cost = usage.get("cost")
    est_cost = compute_token_cost(usage, price)
    billed_cost = float(reported_cost) if isinstance(reported_cost, (int, float)) else (est_cost or 0.0)

    return {
        "model": model_id,
        "effort": effort,
        "effort_style": effort_style,
        "stream": stream,
        "status": 200,
        "provider_request_id": req_id,
        "echoed_model": echoed_model,
        "provider_routed": provider_field,
        "ttft_ms": ttft_ms,
        "latency_ms": latency_ms,
        "finish_reason": finish_reason,
        "ast_ok": extract_python_ok(content),
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "cached_tokens": prompt_details.get("cached_tokens") or usage.get("prompt_cache_hit_tokens"),
            "reasoning_tokens": comp_details.get("reasoning_tokens"),
            "provider_cost": reported_cost,
            "estimated_cost": est_cost,
        },
        "billed_cost_usd": round(billed_cost, 8),
        "content_chars": len(content),
        "reasoning_chars": len("".join(reasoning_parts)),
    }


async def run_smoke(live: bool, max_total_usd: float) -> int:
    settings = Settings()
    models_cfg = json.loads((settings.config_dir / "models.json").read_text(encoding="utf-8"))
    pricing_cfg = json.loads((settings.config_dir / "pricing_fallback.json").read_text(encoding="utf-8"))
    prices = pricing_cfg.get("models", {})

    secrets = [s for s in [settings.openrouter_api_key, settings.moonshot_api_key] if s]
    if not live:
        print("Dry-run mode: pass --live to execute real paid API probes.")
        print(f"Configured keys: OPENROUTER={'SET' if settings.openrouter_api_key else 'UNSET'}, "
              f"MOONSHOT={'SET' if settings.moonshot_api_key else 'UNSET'}")
        return 0

    if not secrets:
        print("ERROR: Both OPENROUTER_API_KEY and MOONSHOT_API_KEY are unset. Add key(s) to .env first.")
        return 2

    results: dict[str, Any] = {
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "catalogs": [],
        "probes": [],
        "burst": None,
        "total_usd": 0.0,
    }
    spent_usd = 0.0

    async with httpx.AsyncClient() as client:
        for pname, pcfg in models_cfg["providers"].items():
            key = settings.api_key_for_env(pcfg["api_key_env"])
            if key or pname == "openrouter":
                cat = await probe_catalog(client, pname, pcfg, key)
                results["catalogs"].append(cat)

        or_key = settings.openrouter_api_key
        or_prov = models_cfg["providers"]["openrouter"]
        chosen_executor = models_cfg["default_executor_model"]

        if or_key:
            # 1. Probe Kimi K3.2 Flash across effort levels
            for eff in ("low", "high", "max"):
                if spent_usd >= max_total_usd:
                    break
                r = await probe_completion(
                    client,
                    base_url=or_prov["base_url"],
                    api_key=or_key,
                    model_id="moonshotai/kimi-k3.2-flash",
                    max_token_param=or_prov["max_token_param"],
                    max_tokens=4096,
                    effort=eff,
                    effort_style=or_prov["effort_style"],
                    extra_body=or_prov.get("extra_body", {}),
                    price=prices.get("moonshotai/kimi-k3.2-flash", {}),
                    stream=True,
                )
                spent_usd += float(r.get("billed_cost_usd") or 0.0)
                results["probes"].append(r)
                if r.get("status") != 200 and eff == "low":
                    # Try reasoning_obj style if top_level rejected
                    r2 = await probe_completion(
                        client,
                        base_url=or_prov["base_url"],
                        api_key=or_key,
                        model_id="moonshotai/kimi-k3.2-flash",
                        max_token_param=or_prov["max_token_param"],
                        max_tokens=4096,
                        effort="low",
                        effort_style="reasoning_obj",
                        extra_body=or_prov.get("extra_body", {}),
                        price=prices.get("moonshotai/kimi-k3.2-flash", {}),
                        stream=True,
                    )
                    spent_usd += float(r2.get("billed_cost_usd") or 0.0)
                    results["probes"].append(r2)
                    break

            # 2. Fallback candidates
            for fallback_id in ("deepseek/deepseek-v4.1-flash-1214", "minimax/minimax-m3.1-flash"):
                if spent_usd >= max_total_usd:
                    break
                r = await probe_completion(
                    client,
                    base_url=or_prov["base_url"],
                    api_key=or_key,
                    model_id=fallback_id,
                    max_token_param=or_prov["max_token_param"],
                    max_tokens=1024,
                    effort="low",
                    effort_style=or_prov["effort_style"],
                    extra_body=or_prov.get("extra_body", {}),
                    price=prices.get(fallback_id, {}),
                    stream=True,
                )
                spent_usd += float(r.get("billed_cost_usd") or 0.0)
                results["probes"].append(r)

            k32_ok = any(
                p["model"] == "moonshotai/kimi-k3.2-flash" and p.get("status") == 200
                for p in results["probes"]
            )
            if not k32_ok:
                chosen_executor = "deepseek/deepseek-v4.1-flash-1214"

            # 3. 10-way burst concurrency test
            if spent_usd < max_total_usd:
                coros = [
                    probe_completion(
                        client,
                        base_url=or_prov["base_url"],
                        api_key=or_key,
                        model_id=chosen_executor,
                        max_token_param=or_prov["max_token_param"],
                        max_tokens=1024,
                        effort="low",
                        effort_style=or_prov["effort_style"],
                        extra_body=or_prov.get("extra_body", {}),
                        price=prices.get(chosen_executor, {}),
                        stream=True,
                    )
                    for _ in range(10)
                ]
                burst_res = await asyncio.gather(*coros)
                ok_200 = sum(1 for b in burst_res if b.get("status") == 200)
                err_429 = sum(1 for b in burst_res if b.get("status") == 429)
                latencies = [b["latency_ms"] for b in burst_res if b.get("latency_ms") is not None]
                burst_cost = sum(float(b.get("billed_cost_usd") or 0.0) for b in burst_res)
                spent_usd += burst_cost
                rec_cap = 10 if ok_200 == 10 else (8 if ok_200 >= 8 else 6)
                results["burst"] = {
                    "model": chosen_executor,
                    "ok_200": ok_200,
                    "err_429": err_429,
                    "max_latency_ms": max(latencies) if latencies else None,
                    "mean_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
                    "recommended_concurrency_cap": rec_cap,
                    "cost_usd": round(burst_cost, 8),
                }

    results["total_usd"] = round(spent_usd, 8)
    results["chosen_default_executor"] = chosen_executor

    # Save raw redacted JSON under runs/smoke/
    smoke_dir = settings.runs_dir / "smoke"
    smoke_dir.mkdir(parents=True, exist_ok=True)
    ts_slug = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    raw_json = redact_secrets(json.dumps(results, indent=2), secrets)
    raw_path = smoke_dir / f"probe_{ts_slug}.json"
    raw_path.write_text(raw_json + "\n", encoding="utf-8")

    # Write human-readable docs/api-probe.md
    lines = [
        "# ExitZero — API Smoke Probe Report",
        "",
        f"- **Timestamp (UTC):** `{results['timestamp_utc']}`",
        f"- **Total probe spend:** `${results['total_usd']:.6f}` (cap `${max_total_usd:.2f}`)",
        f"- **Chosen default executor:** `{chosen_executor}`",
        "",
        "## Catalog Reachability",
        "",
        "| Provider | Status | Latency (ms) | Models | K3.2 Flash Listed |",
        "| --- | --- | --- | --- | --- |",
    ]
    for c in results["catalogs"]:
        lines.append(
            f"| {c['provider']} | {c.get('status')} | {c.get('latency_ms')} | "
            f"{c.get('model_count', '-')} | {c.get('has_k32_flash', '-')} |"
        )

    lines += [
        "",
        "## Completion Probes",
        "",
        "| Model | Effort | Style | Status | Request ID | TTFT (ms) | Latency (ms) | Reasoning Tok | AST OK | Cost ($) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for p in results["probes"]:
        u = p.get("usage") or {}
        lines.append(
            f"| `{p['model']}` | {p['effort']} | {p['effort_style']} | {p.get('status')} | "
            f"`{p.get('provider_request_id') or '-'}` | {p.get('ttft_ms') or '-'} | {p.get('latency_ms') or '-'} | "
            f"{u.get('reasoning_tokens') if u.get('reasoning_tokens') is not None else '-'} | "
            f"{p.get('ast_ok', False)} | {p.get('billed_cost_usd', 0.0):.6f} |"
        )

    if results["burst"]:
        b = results["burst"]
        lines += [
            "",
            "## 10-Way Burst Concurrency Probe",
            "",
            f"- **Model:** `{b['model']}`",
            f"- **HTTP 200:** `{b['ok_200']}/10` · **HTTP 429:** `{b['err_429']}/10`",
            f"- **Mean / Max latency:** `{b['mean_latency_ms']} ms` / `{b['max_latency_ms']} ms`",
            f"- **Recommended `concurrency_cap`:** `{b['recommended_concurrency_cap']}`",
        ]

    md_text = redact_secrets("\n".join(lines) + "\n", secrets)
    for secret in secrets:
        assert secret not in md_text, "Secret leaked into api-probe.md!"
        assert secret not in raw_json, "Secret leaked into raw smoke JSON!"

    doc_path = PROJECT_ROOT / "docs" / "api-probe.md"
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    doc_path.write_text(md_text, encoding="utf-8")
    print(f"Wrote {doc_path} and {raw_path} (total spend ${results['total_usd']:.6f})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="ExitZero Phase 0 live API smoke probe")
    parser.add_argument("--live", action="store_true", help="Execute real paid API probes")
    parser.add_argument("--max-total-usd", type=float, default=0.50, help="Cumulative USD spend cap")
    args = parser.parse_args()
    return asyncio.run(run_smoke(live=args.live, max_total_usd=args.max_total_usd))


if __name__ == "__main__":
    raise SystemExit(main())
