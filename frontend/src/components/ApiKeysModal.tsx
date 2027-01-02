import React, { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useHudStore } from "../state/store";
import { ModelLogo } from "./ModelLogo";

interface ProviderUsage {
  spent_usd: number;
  limit_usd: number | null;
  remaining_usd: number | null;
  percent: number;
  runs_counted: number;
}

interface ApiKeysSnapshot {
  env_file: string;
  providers: {
    openrouter: { configured: boolean; masked: string | null; usage: ProviderUsage };
    openai: { configured: boolean; masked: string | null; base_url: string; usage: ProviderUsage };
    google: { configured: boolean; masked: string | null; usage: ProviderUsage };
    anthropic: { configured: boolean; masked: string | null; usage: ProviderUsage };
    vercel: { configured: boolean; masked: string | null; usage: ProviderUsage };
    infron: { configured: boolean; masked: string | null; usage: ProviderUsage };
    custom: {
      configured: boolean;
      base_url: string;
      provider_name: string;
      has_key: boolean;
      masked: string | null;
      usage: ProviderUsage;
    };
  };
}

interface ApiKeysModalProps {
  onClose: () => void;
}

type ProviderKey = "openrouter" | "openai" | "google" | "anthropic" | "vercel" | "infron" | "custom";

function fmtUsdSmart(v: number): string {
  if (v === 0) return "$0.00";
  if (v < 0.01) return `$${v.toFixed(4)}`;
  return `$${v.toFixed(2)}`;
}

export const ApiKeysModal: React.FC<ApiKeysModalProps> = ({ onClose }) => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [snap, setSnap] = useState<ApiKeysSnapshot | null>(null);

  const [drafts, setDrafts] = useState<Record<ProviderKey, string>>({
    openrouter: "",
    openai: "",
    google: "",
    anthropic: "",
    vercel: "",
    infron: "",
    custom: "",
  });
  const [cleared, setCleared] = useState<Record<ProviderKey, boolean>>({
    openrouter: false,
    openai: false,
    google: false,
    anthropic: false,
    vercel: false,
    infron: false,
    custom: false,
  });
  const [revealed, setRevealed] = useState<Record<ProviderKey, boolean>>({
    openrouter: false,
    openai: false,
    google: false,
    anthropic: false,
    vercel: false,
    infron: false,
    custom: false,
  });
  const [budgets, setBudgets] = useState<Record<ProviderKey, string>>({
    openrouter: "",
    openai: "",
    google: "",
    anthropic: "",
    vercel: "",
    infron: "",
    custom: "",
  });
  const [budgetDirty, setBudgetDirty] = useState<Record<ProviderKey, boolean>>({
    openrouter: false,
    openai: false,
    google: false,
    anthropic: false,
    vercel: false,
    infron: false,
    custom: false,
  });
  const [resetSpend, setResetSpend] = useState<Record<ProviderKey, boolean>>({
    openrouter: false,
    openai: false,
    google: false,
    anthropic: false,
    vercel: false,
    infron: false,
    custom: false,
  });

  const [customOpen, setCustomOpen] = useState(false);
  const [customUrl, setCustomUrl] = useState("");
  const [customName, setCustomName] = useState("Private");
  const [customUrlDirty, setCustomUrlDirty] = useState(false);
  const [customNameDirty, setCustomNameDirty] = useState(false);

  useEffect(() => {
    let active = true;
    fetch("/api/user-data/api-keys")
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((data: ApiKeysSnapshot) => {
        if (!active) return;
        setSnap(data);
        setCustomUrl(data.providers.custom.base_url || "");
        setCustomName(data.providers.custom.provider_name || "Private");
        if (data.providers.custom.configured) setCustomOpen(true);

        const initBudgets: Record<ProviderKey, string> = {
          openrouter: "",
          openai: "",
          google: "",
          anthropic: "",
          vercel: "",
          infron: "",
          custom: "",
        };
        (["openrouter", "openai", "google", "anthropic", "vercel", "infron", "custom"] as ProviderKey[]).forEach((k) => {
          const lim = data.providers[k]?.usage?.limit_usd;
          initBudgets[k] = lim !== null && lim !== undefined && lim > 0 ? String(lim) : "";
        });
        setBudgets(initBudgets);
        setLoading(false);
      })
      .catch((e) => {
        if (!active) return;
        setError(String(e));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !saving) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, saving]);

  const setDraft = (field: ProviderKey, val: string) => {
    setDrafts((p) => ({ ...p, [field]: val }));
    if (val.trim()) setCleared((p) => ({ ...p, [field]: false }));
  };

  const toggleClear = (field: ProviderKey) => {
    setCleared((p) => {
      const next = !p[field];
      if (next) setDrafts((d) => ({ ...d, [field]: "" }));
      return { ...p, [field]: next };
    });
  };

  const toggleReveal = (field: ProviderKey) => {
    setRevealed((p) => ({ ...p, [field]: !p[field] }));
  };

  const setBudget = (field: ProviderKey, val: string) => {
    setBudgets((p) => ({ ...p, [field]: val }));
    setBudgetDirty((p) => ({ ...p, [field]: true }));
  };

  const handleApply = async () => {
    setSaving(true);
    setError(null);
    const body: Record<string, unknown> = {};

    if (cleared.openrouter) body.openrouter_api_key = "";
    else if (drafts.openrouter.trim()) body.openrouter_api_key = drafts.openrouter.trim();

    if (cleared.openai) body.openai_api_key = "";
    else if (drafts.openai.trim()) body.openai_api_key = drafts.openai.trim();

    if (cleared.google) body.gemini_api_key = "";
    else if (drafts.google.trim()) body.gemini_api_key = drafts.google.trim();

    if (cleared.anthropic) body.anthropic_api_key = "";
    else if (drafts.anthropic.trim()) body.anthropic_api_key = drafts.anthropic.trim();

    if (cleared.infron) body.infron_api_key = "";
    else if (drafts.infron.trim()) body.infron_api_key = drafts.infron.trim();
    if (cleared.vercel) body.vercel_api_key = "";
    else if (drafts.vercel.trim()) body.vercel_api_key = drafts.vercel.trim();

    if (cleared.custom) body.custom_api_key = "";
    else if (drafts.custom.trim()) body.custom_api_key = drafts.custom.trim();

    if (customUrlDirty) body.custom_api_base_url = customUrl.trim();
    if (customNameDirty) body.custom_provider_name = customName.trim();

    const provBudgets: Record<string, number | null> = {};
    for (const k of ["openrouter", "openai", "google", "anthropic", "vercel", "infron", "custom"] as ProviderKey[]) {
      if (!budgetDirty[k]) continue;
      const raw = budgets[k].trim();
      if (!raw) {
        provBudgets[k] = 0;
      } else {
        const parsed = Number(raw);
        if (!Number.isFinite(parsed) || parsed < 0) {
          setError(`Invalid dollar limit for ${k}`);
          setSaving(false);
          return;
        }
        provBudgets[k] = parsed;
      }
    }
    if (Object.keys(provBudgets).length > 0) {
      body.provider_budgets = provBudgets;
    }

    const resets = (["openrouter", "openai", "google", "anthropic", "vercel", "infron", "custom"] as ProviderKey[]).filter(
      (k) => resetSpend[k]
    );
    if (resets.length > 0) {
      body.reset_spend_providers = resets;
    }

    try {
      const res = await fetch("/api/user-data/api-keys", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const txt = await res.text();
        throw new Error(txt || `HTTP ${res.status}`);
      }

      const store = useHudStore.getState();
      const [cfgRes, catRes, provRes] = await Promise.all([
        fetch("/api/config").then((r) => (r.ok ? r.json() : null)).catch(() => null),
        fetch("/api/models/catalog?refresh=true").then((r) => (r.ok ? r.json() : null)).catch(() => null),
        fetch("/api/providers/status").then((r) => (r.ok ? r.json() : null)).catch(() => null),
      ]);
      if (cfgRes) store.setAppConfig(cfgRes);
      if (catRes?.models) store.setCatalogModels(catRes.models);
      if (provRes) store.setProvidersStatus(provRes);

      onClose();
    } catch (e) {
      setError(String(e));
      setSaving(false);
    }
  };

  const renderProviderMeter = (prov: ProviderKey, showAlways: boolean) => {
    const usage = snap?.providers[prov]?.usage;
    const spentUsd = resetSpend[prov] ? 0 : (usage?.spent_usd ?? 0);
    const parsedLim = budgets[prov].trim() ? Number(budgets[prov].trim()) : null;
    const activeLimit =
      parsedLim !== null && Number.isFinite(parsedLim) && parsedLim > 0 ? parsedLim : null;
    const pct = activeLimit ? Math.min(100, (spentUsd / activeLimit) * 100) : 0;
    const tone = !activeLimit ? "idle" : pct >= 90 ? "crit" : pct >= 70 ? "warn" : "ok";

    if (!showAlways && spentUsd === 0 && !activeLimit) return null;

    return (
      <div className="ak-prov-meter">
        <div className="ak-prov-meter-left">
          <div className="ak-prov-meter-labels">
            <span className="ak-prov-spent">{fmtUsdSmart(spentUsd)}</span>
            <span className="ak-prov-of">
              {activeLimit ? `/ $${activeLimit.toFixed(2)}` : "spent · no limit"}
            </span>
            {activeLimit && (
              <span className={`ak-usage-pct tone-${tone}`}>{pct.toFixed(0)}%</span>
            )}
            {(usage?.spent_usd ?? 0) > 0 && (
              <button
                type="button"
                className="ak-text-btn"
                disabled={saving}
                onClick={() => setResetSpend((p) => ({ ...p, [prov]: !p[prov] }))}
              >
                {resetSpend[prov] ? "undo" : "reset"}
              </button>
            )}
          </div>
          <div className="ak-meter-track">
            <div
              className={`ak-meter-fill tone-${tone}`}
              style={{ width: `${activeLimit ? Math.max(spentUsd > 0 ? 2 : 0, pct) : 0}%` }}
            />
          </div>
        </div>

        <div className="ak-dollar-box compact" title={`Dollar usage limit for ${prov}`}>
          <span className="ak-dollar-prefix">$</span>
          <input
            type="number"
            className="ak-dollar-input compact"
            min={0}
            max={10000}
            step={0.5}
            value={budgets[prov]}
            onChange={(e) => setBudget(prov, e.target.value)}
            placeholder="limit"
            disabled={saving}
            aria-label={`${prov} usage limit in USD`}
          />
        </div>
      </div>
    );
  };

  const providerRows: Array<{
    key: Exclude<ProviderKey, "custom">;
    title: string;
    tag: string;
    logoId: string;
    placeholder: string;
  }> = [
    {
      key: "openrouter",
      title: "OpenRouter",
      tag: "490+ models",
      logoId: "openrouter",
      placeholder: "sk-or-v1-…",
    },
    {
      key: "openai",
      title: "OpenAI",
      tag: "GPT · o3 · Codex",
      logoId: "openai",
      placeholder: "sk-proj-…",
    },
    {
      key: "google",
      title: "Google Gemini",
      tag: "Gemini · Gemma",
      logoId: "gemini",
      placeholder: "AIza…",
    },
    {
      key: "anthropic",
      title: "Anthropic",
      tag: "Claude",
      logoId: "claude",
      placeholder: "sk-ant-…",
    },
    {
      key: "vercel",
      title: "Vercel",
      tag: "AI Gateway · 300+ models",
      logoId: "vercel",
      placeholder: "vck_…",
    },
    {
      key: "infron",
      title: "Infron",
      tag: "DeepSeek · GPT",
      logoId: "infron",
      placeholder: "Infron API key",
    },
  ];

  return createPortal(
    <div
      className="ak-backdrop"
      onClick={() => !saving && onClose()}
      role="dialog"
      aria-modal="true"
      aria-label="API Keys and Usage Limits"
    >
      <div className="ak-modal" onClick={(e) => e.stopPropagation()}>
        <div className="ak-header">
          <div>
            <div className="ak-title">API Keys &amp; Usage Limits</div>
            <div className="ak-sub">
              Each provider has its own key and dollar cap · synced locally to <code>.env</code>
            </div>
          </div>
          <button
            type="button"
            className="ak-close-btn"
            onClick={onClose}
            disabled={saving}
            aria-label="Close"
            title="Close"
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div className="ak-body">
          {loading ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: "4px 0" }}>
              {[1, 2, 3, 4].map((n) => (
                <div key={n} className="ez-skel" style={{ height: 64, width: "100%" }} />
              ))}
            </div>
          ) : (
            <div className="ak-list-card">
              {providerRows.map((row) => {
                const info = snap?.providers[row.key];
                const isSet = Boolean(info?.configured) && !cleared[row.key];
                const isMarkedClear = cleared[row.key];
                const hasTyped = Boolean(drafts[row.key].trim());
                return (
                  <div key={row.key} className="ak-item-block">
                    <div className="ak-item-top">
                      <div className="ak-item-left">
                        <div className="ak-logo-well">
                          <ModelLogo modelId={row.logoId} size={16} />
                        </div>
                        <div className="ak-item-meta">
                          <div className="ak-item-title-row">
                            <span className="ak-item-title">{row.title}</span>
                            <span
                              className={`ak-dot ${isSet ? "ok" : isMarkedClear ? "warn" : ""}`}
                              title={isMarkedClear ? "Will remove on Apply" : isSet ? "Connected" : "Not configured"}
                            />
                          </div>
                          <span className="ak-item-tag">{row.tag}</span>
                        </div>
                      </div>

                      <div className="ak-item-right">
                        <div className={`ak-field-wrap ${isSet ? "connected" : ""}`}>
                          <input
                            type={revealed[row.key] ? "text" : "password"}
                            className="ak-field-input"
                            value={drafts[row.key]}
                            onChange={(e) => setDraft(row.key, e.target.value)}
                            placeholder={
                              isMarkedClear
                                ? "Will remove on Apply"
                                : info?.masked
                                  ? `${info.masked}`
                                  : row.placeholder
                            }
                            autoComplete="off"
                            spellCheck={false}
                            disabled={saving}
                          />
                          {drafts[row.key] && (
                            <button
                              type="button"
                              className="ak-inline-btn"
                              onClick={() => toggleReveal(row.key)}
                              tabIndex={-1}
                            >
                              {revealed[row.key] ? "hide" : "show"}
                            </button>
                          )}
                        </div>
                        {info?.configured && (
                          <button
                            type="button"
                            className={`ak-clear-btn ${isMarkedClear ? "undo" : ""}`}
                            onClick={() => toggleClear(row.key)}
                            disabled={saving}
                            title={isMarkedClear ? "Undo remove" : `Remove ${row.title} key`}
                          >
                            {isMarkedClear ? "Undo" : "×"}
                          </button>
                        )}
                      </div>
                    </div>

                    {renderProviderMeter(row.key, isSet || hasTyped)}
                  </div>
                );
              })}

              {/* Private / Local collapsible row */}
              <div className="ak-item-block ak-item-custom">
                <button
                  type="button"
                  className="ak-custom-toggle"
                  onClick={() => setCustomOpen((v) => !v)}
                >
                  <div className="ak-item-left">
                    <div className="ak-logo-well">
                      <ModelLogo modelId="ollama" size={16} />
                    </div>
                    <div className="ak-item-meta">
                      <div className="ak-item-title-row">
                        <span className="ak-item-title">Private / Local Endpoint</span>
                        <span className={`ak-dot ${customUrl.trim() ? "ok" : ""}`} />
                      </div>
                      <span className="ak-item-tag">Ollama · LM Studio · vLLM · OpenAI-compatible</span>
                    </div>
                  </div>
                  <span className="ak-caret">{customOpen ? "▾" : "▸"}</span>
                </button>

                {customOpen && (
                  <div className="ak-custom-body">
                    <div className="ak-custom-grid">
                      <input
                        type="text"
                        className="ak-input"
                        value={customUrl}
                        onChange={(e) => {
                          setCustomUrl(e.target.value);
                          setCustomUrlDirty(true);
                        }}
                        placeholder="http://localhost:11434/v1"
                        autoComplete="off"
                        spellCheck={false}
                        disabled={saving}
                        aria-label="Private API Base URL"
                      />
                      <input
                        type="text"
                        className="ak-input"
                        value={customName}
                        onChange={(e) => {
                          setCustomName(e.target.value);
                          setCustomNameDirty(true);
                        }}
                        placeholder="Label (Ollama)"
                        maxLength={40}
                        disabled={saving}
                        aria-label="Provider label"
                      />
                    </div>
                    <div className="ak-input-row" style={{ marginTop: 6 }}>
                      <input
                        type={revealed.custom ? "text" : "password"}
                        className="ak-input"
                        value={drafts.custom}
                        onChange={(e) => setDraft("custom", e.target.value)}
                        placeholder={
                          cleared.custom
                            ? "Key cleared — click Apply"
                            : snap?.providers.custom.masked
                              ? `Saved (${snap.providers.custom.masked})`
                              : "Optional API key (leave blank for local Ollama)"
                        }
                        autoComplete="off"
                        spellCheck={false}
                        disabled={saving}
                      />
                      {snap?.providers.custom.has_key && (
                        <button
                          type="button"
                          className={`ak-clear-btn ${cleared.custom ? "undo" : ""}`}
                          onClick={() => toggleClear("custom")}
                          disabled={saving}
                        >
                          {cleared.custom ? "Undo" : "×"}
                        </button>
                      )}
                    </div>
                    {renderProviderMeter("custom", Boolean(customUrl.trim()))}
                  </div>
                )}
              </div>
            </div>
          )}

          {error && <div className="ak-error">{error}</div>}
        </div>

        <div className="ak-footer">
          <span className="ak-hint">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
              <path d="M7 11V7a5 5 0 0 1 10 0v4" />
            </svg>
            <span>Local .env only · gitignored</span>
          </span>
          <div className="pill-row">
            <button type="button" className="pill-btn" onClick={onClose} disabled={saving}>
              Cancel
            </button>
            <button
              type="button"
              className="pill-btn active"
              onClick={handleApply}
              disabled={loading || saving}
            >
              {saving ? "Applying…" : "Apply"}
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
};
