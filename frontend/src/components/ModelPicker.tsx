import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { IS_STATIC_REPLAY } from "../config";
import { useHudStore } from "../state/store";
import type { CatalogModelItem } from "../transport/types";
import { formatContext } from "../utils/format";
import { ModelLogo } from "./ModelLogo";

export const FAV_STORAGE_KEY = "exitzero_favorite_models_v1";

const PROVIDER_META: Record<string, { label: string; logoId: string }> = {
  openrouter: { label: "OpenRouter", logoId: "openrouter" },
  openai: { label: "OpenAI", logoId: "openai" },
  google: { label: "Google", logoId: "gemini" },
  anthropic: { label: "Anthropic", logoId: "anthropic" },
  vercel: { label: "Vercel", logoId: "vercel" },
  infron: { label: "Infron", logoId: "infron" },
  custom: { label: "Private", logoId: "ollama" },
};

const DIRECT_OR_SLUG_RE = /^((openai|google|anthropic|vercel|infron|custom)::[A-Za-z0-9._:/-]+|[A-Za-z0-9._-]+\/[A-Za-z0-9._:-]+)$/;

export function loadLocalFavorites(): string[] {
  try {
    const raw = window.localStorage.getItem(FAV_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

export function saveLocalFavorites(ids: string[]): void {
  try {
    window.localStorage.setItem(FAV_STORAGE_KEY, JSON.stringify(ids));
  } catch {
    // ignore storage quota errors
  }
}

function persistFavoritesDual(ids: string[]): void {
  saveLocalFavorites(ids);
  if (!IS_STATIC_REPLAY) {
    fetch("/api/user-data/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ favorite_models: ids }),
    }).catch(() => {});
  }
}

interface ModelPickerProps {
  value: string;
  disabled: boolean;
  onChange: (modelId: string) => void;
}

export const ModelPicker: React.FC<ModelPickerProps> = ({ value, disabled, onChange }) => {
  const appConfig = useHudStore((s) => s.appConfig);
  const catalogModels = useHudStore((s) => s.catalogModels);
  const favorites = useHudStore((s) => s.favoriteModels);
  const setFavoriteModels = useHudStore((s) => s.setFavoriteModels);

  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [providerFilter, setProviderFilter] = useState<string>("all");
  const [popoverPos, setPopoverPos] = useState<{ top: number; left: number; width: number }>({
    top: 0,
    left: 0,
    width: 360,
  });

  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const allItems: CatalogModelItem[] = useMemo(() => {
    const byId = new Map<string, CatalogModelItem>();
    for (const item of catalogModels) {
      if (!appConfig?.custom_only || item.id in appConfig.models) byId.set(item.id, item);
    }
    if (appConfig?.models) {
      for (const [id, m] of Object.entries(appConfig.models)) {
        if (!byId.has(id)) {
          byId.set(id, {
            id,
            label: m.label,
            short_label: m.short_label,
            provider: m.provider,
            context_length: m.context_length,
            pricing: m.pricing,
            curated: true,
            availability: m.availability,
            configured_runtime_effort: m.configured_runtime_effort,
          });
        }
      }
    }
    return Array.from(byId.values());
  }, [catalogModels, appConfig]);

  const activeItem = allItems.find((m) => m.id === value);

  const toggleFavorite = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const next = favorites.includes(id)
      ? favorites.filter((x) => x !== id)
      : [...favorites, id];
    setFavoriteModels(next);
    persistFavoritesDual(next);
  };

  const resetUserData = (e: React.MouseEvent) => {
    e.stopPropagation();
    setFavoriteModels([]);
    saveLocalFavorites([]);
    if (!IS_STATIC_REPLAY) {
      fetch("/api/user-data/reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      }).catch(() => {});
    }
  };

  const openMenu = () => {
    if (disabled) return;
    if (triggerRef.current) {
      const rect = triggerRef.current.getBoundingClientRect();
      const width = Math.max(360, rect.width + 60);
      const left = Math.min(rect.left, window.innerWidth - width - 12);
      const top = Math.min(rect.bottom + 6, window.innerHeight - 400);
      setPopoverPos({ top: Math.max(12, top), left: Math.max(12, left), width });
    }
    setOpen(true);
  };

  useEffect(() => {
    if (!open) return;
    const t = window.setTimeout(() => searchInputRef.current?.focus(), 20);
    const onDocClick = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        popoverRef.current &&
        !popoverRef.current.contains(target) &&
        triggerRef.current &&
        !triggerRef.current.contains(target)
      ) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKey);
    return () => {
      window.clearTimeout(t);
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const favSet = useMemo(() => new Set(favorites), [favorites]);

  const availableProviders = useMemo(() => {
    const present = new Set<string>();
    for (const m of allItems) present.add(m.provider);
    for (const p of appConfig?.providers || []) {
      if (p.configured) present.add(p.id);
    }
    const order = ["openrouter", "openai", "google", "anthropic", "vercel", "infron", "custom"];
    return order.filter((id) => present.has(id));
  }, [allItems, appConfig]);

  const { favItems, restItems, totalMatches } = useMemo(() => {
    const q = query.trim().toLowerCase();
    const scoped =
      providerFilter === "all"
        ? allItems
        : allItems.filter((m) => m.provider === providerFilter);
    const matches = q
      ? scoped.filter(
          (m) =>
            m.id.toLowerCase().includes(q) ||
            m.label.toLowerCase().includes(q) ||
            m.provider.toLowerCase().includes(q)
        )
      : scoped;

    const favs: CatalogModelItem[] = [];
    const rest: CatalogModelItem[] = [];

    for (const m of matches) {
      if (favSet.has(m.id)) favs.push(m);
      else rest.push(m);
    }

    favs.sort((a, b) => a.label.localeCompare(b.label));
    rest.sort((a, b) => {
      if (!q && a.curated !== b.curated) return a.curated ? -1 : 1;
      return a.id.localeCompare(b.id);
    });

    return {
      favItems: favs,
      restItems: rest,
      totalMatches: matches.length,
    };
  }, [allItems, query, favSet, providerFilter]);

  const selectModelId = (id: string) => {
    if (appConfig?.custom_only && allItems.find((m) => m.id === id)?.availability !== "available") return;
    onChange(id);
    if (!IS_STATIC_REPLAY) {
      fetch("/api/user-data/preferences", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ selected_model: id }),
      }).catch(() => {});
    }
    setOpen(false);
  };

  const renderRow = (m: CatalogModelItem) => {
    const isSelected = m.id === value;
    const isFav = favSet.has(m.id);
    const unavailable = appConfig?.custom_only && m.availability !== "available";
    const inP = m.pricing?.input_per_m;
    const outP = m.pricing?.output_per_m;
    const priceText =
      inP !== null && inP !== undefined && outP !== null && outP !== undefined
        ? `$${inP}/$${outP}`
        : "direct";
    const pmeta = PROVIDER_META[m.provider] || { label: m.provider, logoId: "ollama" };

    return (
      <div
        key={m.id}
        className={`mp-row ${isSelected ? "selected" : ""}`}
        onClick={() => !unavailable && selectModelId(m.id)}
        aria-disabled={!!unavailable}
        style={unavailable ? { opacity: 0.6, cursor: "not-allowed" } : undefined}
      >
        <div className="mp-row-main">
          <div className="mp-row-top">
            <ModelLogo modelId={m.id} label={m.label} size={15} />
            <span className="mp-row-label">{m.label}</span>
            <span className="mp-prov-logo" title={`Provider: ${pmeta.label}`}>
              <ModelLogo modelId={pmeta.logoId} size={12} />
            </span>
          </div>
          <div className="mp-row-sub">
            <span className="mp-row-id">{m.id}</span>
            <span className="mp-row-meta">
              {priceText} · {formatContext(m.context_length)}
              {m.availability && ` · ${m.availability}`}
              {m.configured_runtime_effort && ` · configured ${m.configured_runtime_effort}`}
            </span>
          </div>
        </div>
        <button
          type="button"
          className={`mp-star-btn ${isFav ? "starred" : ""}`}
          title={isFav ? "Remove from favorites" : "Add to favorites"}
          onClick={(e) => toggleFavorite(m.id, e)}
          aria-label={isFav ? "Unfavorite model" : "Favorite model"}
        >
          {isFav ? "★" : "☆"}
        </button>
      </div>
    );
  };

  const trimmedQ = query.trim();
  const canUseManualId =
    !appConfig?.custom_only && trimmedQ.length > 0 &&
    DIRECT_OR_SLUG_RE.test(trimmedQ) &&
    !allItems.some((m) => m.id === trimmedQ);

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className={`mp-trigger ${open ? "open" : ""}`}
        disabled={disabled}
        onClick={() => (open ? setOpen(false) : openMenu())}
        title={value}
      >
        <span className="mp-trigger-left">
          <ModelLogo modelId={value} label={activeItem?.label} size={15} />
          <span className="mp-trigger-text">{activeItem?.label || value}</span>
        </span>
        <span className="mp-trigger-caret">▾</span>
      </button>

      {open &&
        createPortal(
          <div
            ref={popoverRef}
            className="mp-popover mp-model-popover"
            style={{ top: popoverPos.top, left: popoverPos.left, width: popoverPos.width }}
          >
            <div className="mp-search-wrap">
              <input
                ref={searchInputRef}
                type="text"
                className="mp-search-input"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && canUseManualId) {
                    e.preventDefault();
                    selectModelId(trimmedQ);
                  }
                }}
                placeholder={`Search ${allItems.length} models across all providers…`}
              />
              {query && (
                <button
                  type="button"
                  className="mp-clear-btn"
                  onClick={() => setQuery("")}
                  title="Clear search"
                >
                  ×
                </button>
              )}
              <span className="mp-count">{totalMatches}</span>
            </div>

            {availableProviders.length > 1 && (
              <div className="mp-prov-bar">
                <button
                  type="button"
                  className={`pill-btn sm ${providerFilter === "all" ? "active" : ""}`}
                  onClick={() => setProviderFilter("all")}
                >
                  All
                </button>
                {availableProviders.map((pid) => (
                  <button
                    key={pid}
                    type="button"
                    className={`pill-btn sm ${providerFilter === pid ? "active" : ""}`}
                    onClick={() => setProviderFilter(pid)}
                  >
                    {PROVIDER_META[pid]?.label || pid}
                  </button>
                ))}
              </div>
            )}

            <div className="mp-list">
              {canUseManualId && (
                <div className="mp-row selected" onClick={() => selectModelId(trimmedQ)}>
                  <div className="mp-row-main">
                    <div className="mp-row-top">
                      <span className="mp-pin-badge">DIRECT</span>
                      <span className="mp-row-label">Use "{trimmedQ}"</span>
                    </div>
                    <div className="mp-row-sub">
                      <span className="mp-row-id">Press Enter or click to select custom model ID</span>
                    </div>
                  </div>
                </div>
              )}

              {favItems.length > 0 && (
                <>
                  <div className="mp-section-label">FAVORITES</div>
                  {favItems.map((m) => renderRow(m))}
                </>
              )}

              {favItems.length > 0 && restItems.length > 0 && (
                <div className="mp-separator" />
              )}

              {restItems.slice(0, 120).map((m) => renderRow(m))}

              {restItems.length > 120 && (
                <div className="mp-more-hint">
                  Showing first 120 of {restItems.length} models — type in search to narrow results
                </div>
              )}

              {allItems.length === 0 && (
                <div style={{ padding: "6px 8px", display: "flex", flexDirection: "column", gap: 8 }}>
                  {[78, 64, 84, 70, 58].map((pct, i) => (
                    <div key={i} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                      <div className="ez-skel" style={{ width: `${pct}%`, height: 11 }} />
                      <div className="ez-skel" style={{ width: `${pct * 0.65}%`, height: 8 }} />
                    </div>
                  ))}
                </div>
              )}

              {allItems.length > 0 && totalMatches === 0 && (
                <div className="mp-empty">No models match "{query}"</div>
              )}
            </div>

            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexShrink: 0,
                padding: "5px 10px",
                borderTop: "1px solid var(--border-hairline)",
                background: "var(--bg-inset)",
                fontSize: 10,
                color: "var(--text-secondary)",
              }}
            >
              <span>Synced: localStorage + data/preferences/</span>
              {favorites.length > 0 && (
                <button
                  type="button"
                  className="pill-btn sm"
                  onClick={resetUserData}
                  title="Clear saved favorites from browser and data/preferences/"
                >
                  Reset
                </button>
              )}
            </div>
          </div>,
          document.body
        )}
    </>
  );
};
