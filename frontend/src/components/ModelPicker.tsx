import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { IS_STATIC_REPLAY } from "../config";
import { useHudStore } from "../state/store";
import type { CatalogModelItem } from "../transport/types";
import { formatContext } from "../utils/format";

const PINNED_MODEL_ID = "deepseek/deepseek-v4.1-flash-1214:floor";
export const FAV_STORAGE_KEY = "exitzero_favorite_models_v1";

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
      byId.set(item.id, item);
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

  const { pinnedItem, favItems, restItems, totalMatches } = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matches = q
      ? allItems.filter(
          (m) => m.id.toLowerCase().includes(q) || m.label.toLowerCase().includes(q)
        )
      : allItems;

    const pinned = matches.find((m) => m.id === PINNED_MODEL_ID) || null;
    const favs: CatalogModelItem[] = [];
    const rest: CatalogModelItem[] = [];

    for (const m of matches) {
      if (m.id === PINNED_MODEL_ID) continue;
      if (favSet.has(m.id)) favs.push(m);
      else rest.push(m);
    }

    favs.sort((a, b) => a.label.localeCompare(b.label));
    rest.sort((a, b) => {
      if (!q && a.curated !== b.curated) return a.curated ? -1 : 1;
      return a.id.localeCompare(b.id);
    });

    return {
      pinnedItem: pinned,
      favItems: favs,
      restItems: rest,
      totalMatches: matches.length,
    };
  }, [allItems, query, favSet]);

  const renderRow = (m: CatalogModelItem, isPinned = false) => {
    const isSelected = m.id === value;
    const isFav = favSet.has(m.id);
    const inP = m.pricing?.input_per_m;
    const outP = m.pricing?.output_per_m;
    const priceText =
      inP !== null && inP !== undefined && outP !== null && outP !== undefined
        ? `$${inP}/$${outP}`
        : "—";

    return (
      <div
        key={m.id}
        className={`mp-row ${isSelected ? "selected" : ""}`}
        onClick={() => {
          onChange(m.id);
          if (!IS_STATIC_REPLAY) {
            fetch("/api/user-data/preferences", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ selected_model: m.id }),
            }).catch(() => {});
          }
          setOpen(false);
        }}
      >
        <div className="mp-row-main">
          <div className="mp-row-top">
            <span className="mp-row-label">{m.label}</span>
            {isPinned && <span className="mp-pin-badge">PINNED</span>}
          </div>
          <div className="mp-row-sub">
            <span className="mp-row-id">{m.id}</span>
            <span className="mp-row-meta">
              {priceText} · {formatContext(m.context_length)}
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
        <span className="mp-trigger-text">{activeItem?.label || value}</span>
        <span className="mp-trigger-caret">▾</span>
      </button>

      {open &&
        createPortal(
          <div
            ref={popoverRef}
            className="mp-popover"
            style={{ top: popoverPos.top, left: popoverPos.left, width: popoverPos.width }}
          >
            <div className="mp-search-wrap">
              <input
                ref={searchInputRef}
                type="text"
                className="mp-search-input"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={`Search ${allItems.length} OpenRouter models…`}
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

            <div className="mp-list">
              {pinnedItem && renderRow(pinnedItem, true)}

              {favItems.length > 0 && (
                <>
                  <div className="mp-section-label">FAVORITES</div>
                  {favItems.map((m) => renderRow(m, false))}
                </>
              )}

              {(pinnedItem || favItems.length > 0) && restItems.length > 0 && (
                <div className="mp-separator" />
              )}

              {restItems.slice(0, 120).map((m) => renderRow(m, false))}

              {restItems.length > 120 && (
                <div className="mp-more-hint">
                  Showing first 120 of {restItems.length} models — type in search to narrow results
                </div>
              )}

              {totalMatches === 0 && (
                <div className="mp-empty">No OpenRouter models match "{query}"</div>
              )}
            </div>

            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "5px 10px",
                borderTop: "1px solid var(--border-hairline)",
                background: "var(--bg-inset)",
                fontSize: 9,
                color: "var(--text-dim)",
              }}
            >
              <span>Synced: localStorage + data/preferences/</span>
              {favorites.length > 0 && (
                <button
                  type="button"
                  className="pill-btn"
                  style={{ padding: "1px 6px", fontSize: 9 }}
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
