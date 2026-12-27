import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { DEFAULT_LAYOUT, useHudStore, type ThemeId } from "../state/store";
import type { CustomThemeItem } from "../transport/types";
import { applyThemeToDocument } from "../utils/customThemes";
import { ApiKeysModal } from "./ApiKeysModal";
import { CustomThemeModal } from "./CustomThemeModal";

interface ThemeDef {
  id: ThemeId;
  name: string;
  desc: string;
  swatches: [string, string, string, string];
}

export const THEMES: ThemeDef[] = [
  {
    id: "obsidian",
    name: "Obsidian",
    desc: "Deep carbon dark (default)",
    swatches: ["#0a0c10", "#1e2430", "#2e7cf6", "#26d07c"],
  },
  {
    id: "alabaster",
    name: "Alabaster",
    desc: "Crisp architectural light",
    swatches: ["#f5f6f8", "#d8dee8", "#2563eb", "#059669"],
  },
  {
    id: "espresso",
    name: "Espresso",
    desc: "Warm dark chocolate & gold",
    swatches: ["#120e0c", "#332620", "#e59a4b", "#4ade80"],
  },
  {
    id: "fog",
    name: "Fog",
    desc: "Cool Nordic slate mist",
    swatches: ["#1b222c", "#344152", "#5ea1ff", "#34d399"],
  },
  {
    id: "phosphor",
    name: "Phosphor",
    desc: "Deep pine & terminal mint",
    swatches: ["#070d0a", "#1a2e23", "#22c55e", "#2dd4bf"],
  },
];

export const ThemePicker: React.FC = () => {
  const theme = useHudStore((s) => s.theme);
  const customThemes = useHudStore((s) => s.customThemes);
  const appConfig = useHudStore((s) => s.appConfig);
  const setTheme = useHudStore((s) => s.setTheme);
  const upsertCustomTheme = useHudStore((s) => s.upsertCustomTheme);
  const deleteCustomTheme = useHudStore((s) => s.deleteCustomTheme);
  const layout = useHudStore((s) => s.layout);
  const resetLayout = useHudStore((s) => s.resetLayout);
  const lowFx = useHudStore((s) => s.lowFx);
  const toggleLowFx = useHudStore((s) => s.toggleLowFx);

  const [open, setOpen] = useState(false);
  const [appearanceOpen, setAppearanceOpen] = useState(false);
  const [apiKeysOpen, setApiKeysOpen] = useState(false);
  const [editorState, setEditorState] = useState<{
    open: boolean;
    editing: CustomThemeItem | null;
  }>({ open: false, editing: null });
  const [pos, setPos] = useState<{ top: number; right: number }>({ top: 52, right: 16 });

  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  const activeBuiltin = THEMES.find((t) => t.id === theme);
  const activeCustom = customThemes.find((t) => t.id === theme);
  const activeName = activeBuiltin?.name || activeCustom?.name || "Obsidian";
  const activeSwatches = activeBuiltin?.swatches || activeCustom?.swatches || THEMES[0].swatches;

  const isCustomLayout = (Object.keys(DEFAULT_LAYOUT) as Array<keyof typeof DEFAULT_LAYOUT>).some(
    (k) => layout[k] !== DEFAULT_LAYOUT[k]
  );

  const openMenu = () => {
    if (triggerRef.current) {
      const rect = triggerRef.current.getBoundingClientRect();
      setPos({
        top: rect.bottom + 6,
        right: Math.max(12, window.innerWidth - rect.right),
      });
    }
    setAppearanceOpen(false);
    setOpen(true);
  };

  useEffect(() => {
    if (!open) return;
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
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const openCustomBuilder = (editing: CustomThemeItem | null) => {
    setOpen(false);
    setEditorState({ open: true, editing });
  };

  const handleCancelEditor = () => {
    // Revert live preview back to the active theme
    applyThemeToDocument(theme, customThemes);
    setEditorState({ open: false, editing: null });
  };

  const handleSaveCustom = (saved: CustomThemeItem) => {
    upsertCustomTheme(saved, true);
    setEditorState({ open: false, editing: null });
  };

  const handleDeleteCustom = (id: string) => {
    deleteCustomTheme(id);
    setEditorState({ open: false, editing: null });
  };

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className={`pill-btn ${open ? "active" : ""}`}
        style={{ padding: "0 8px" }}
        onClick={() => (open ? setOpen(false) : openMenu())}
        title="Settings — appearance, layout & FX"
        aria-label="Settings"
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </svg>
      </button>

      {open &&
        createPortal(
          <div
            ref={popoverRef}
            className="mp-popover settings-popover"
            style={{ top: pos.top, right: pos.right, width: 274 }}
          >
            <div className="rp-header">
              <span>SETTINGS</span>
            </div>

            {/* 1. Appearance (collapsed by default) */}
            <button
              type="button"
              className={`settings-row settings-accordion ${appearanceOpen ? "open" : ""}`}
              onClick={() => setAppearanceOpen((v) => !v)}
            >
              <span className="settings-label">Appearance</span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6, minWidth: 0 }}>
                <span className="theme-swatch-mini" aria-hidden="true">
                  <span style={{ background: activeSwatches[0] }} />
                  <span style={{ background: activeSwatches[2] }} />
                  <span style={{ background: activeSwatches[3] }} />
                </span>
                <span
                  style={{
                    fontSize: 11,
                    color: "var(--text-primary)",
                    fontWeight: 600,
                    maxWidth: 96,
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                >
                  {activeName}
                </span>
                <span style={{ fontSize: 11, color: "var(--text-secondary)" }}>
                  {appearanceOpen ? "▾" : "▸"}
                </span>
              </span>
            </button>

            {appearanceOpen && (
              <div className="mp-list settings-theme-list">
                {THEMES.map((t) => {
                  const isSelected = t.id === theme;
                  return (
                    <div
                      key={t.id}
                      className={`mp-row ${isSelected ? "selected" : ""}`}
                      onClick={() => setTheme(t.id)}
                    >
                      <div className="mp-row-main">
                        <div className="mp-row-top">
                          <span className="mp-row-label">{t.name}</span>
                        </div>
                        <div className="mp-row-sub">
                          <span className="mp-row-id">{t.desc}</span>
                        </div>
                      </div>
                      <div className="theme-swatches" aria-hidden="true">
                        {t.swatches.map((hex, i) => (
                          <span key={i} style={{ background: hex }} />
                        ))}
                      </div>
                    </div>
                  );
                })}

                {customThemes.length > 0 && <div className="mp-separator" />}

                {customThemes.map((ct) => {
                  const isSelected = ct.id === theme;
                  return (
                    <div
                      key={ct.id}
                      className={`mp-row ${isSelected ? "selected" : ""}`}
                      onClick={() => setTheme(ct.id)}
                    >
                      <div className="mp-row-main">
                        <div className="mp-row-top">
                          <span className="mp-row-label">{ct.name}</span>
                        </div>
                        <div className="mp-row-sub">
                          <span className="mp-row-id">Custom palette</span>
                        </div>
                      </div>
                      <div className="ct-row-right">
                        <div className="theme-swatches" aria-hidden="true">
                          {ct.swatches.map((hex, i) => (
                            <span key={i} style={{ background: hex }} />
                          ))}
                        </div>
                        <button
                          type="button"
                          className="ct-icon-btn"
                          title={`Edit ${ct.name}`}
                          aria-label={`Edit ${ct.name}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            openCustomBuilder(ct);
                          }}
                        >
                          ✎
                        </button>
                        <button
                          type="button"
                          className="row-del-btn compact"
                          title={`Delete ${ct.name}`}
                          aria-label={`Delete ${ct.name}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            deleteCustomTheme(ct.id);
                          }}
                        >
                          ×
                        </button>
                      </div>
                    </div>
                  );
                })}

                <div className="mp-separator" />

                <div
                  className="mp-row ct-add-row"
                  onClick={() => openCustomBuilder(null)}
                >
                  <div className="mp-row-main">
                    <div className="mp-row-top">
                      <span className="mp-row-label">+ Custom</span>
                    </div>
                    <div className="mp-row-sub">
                      <span className="mp-row-id">Create your own 4-color theme</span>
                    </div>
                  </div>
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    style={{ color: "var(--blue)", flexShrink: 0 }}
                    aria-hidden="true"
                  >
                    <circle cx="13.5" cy="6.5" r=".5" fill="currentColor" />
                    <circle cx="17.5" cy="10.5" r=".5" fill="currentColor" />
                    <circle cx="8.5" cy="7.5" r=".5" fill="currentColor" />
                    <circle cx="6.5" cy="12.5" r=".5" fill="currentColor" />
                    <path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.93 0 1.5-.67 1.5-1.5 0-.39-.15-.74-.39-1.01-.23-.26-.38-.61-.38-.99 0-.83.67-1.5 1.5-1.5H16c3.31 0 6-2.69 6-6 0-4.96-4.49-9-10-9z" />
                  </svg>
                </div>
              </div>
            )}

            {/* 2. API Keys */}
            {appConfig?.custom_only ? <div className="settings-row"><span className="settings-label">Private provider</span><span className="ak-count-badge">operator managed</span></div> : <button
              type="button"
              className="settings-row settings-accordion"
              onClick={() => {
                setOpen(false);
                setApiKeysOpen(true);
              }}
            >
              <span className="settings-label">API Keys</span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <span className="ak-count-badge">
                  {(appConfig?.providers || []).filter((p) => p.configured).length} active
                </span>
                <span style={{ fontSize: 11, color: "var(--text-secondary)" }}>▸</span>
              </span>
            </button>}

            {/* 3. Panel Layout */}
            <div className="settings-row">
              <span className="settings-label">Panel Layout</span>
              <button
                type="button"
                className={`pill-btn sm ${isCustomLayout ? "active" : ""}`}
                disabled={!isCustomLayout}
                onClick={() => {
                  resetLayout();
                  setOpen(false);
                }}
              >
                ↺ Reset View
              </button>
            </div>

            {/* 3. FX */}
            <div className="settings-row">
              <span className="settings-label">Wire FX</span>
              <div className="pill-row">
                <button
                  type="button"
                  className={`pill-btn sm ${!lowFx ? "active" : ""}`}
                  onClick={() => lowFx && toggleLowFx()}
                >
                  Full
                </button>
                <button
                  type="button"
                  className={`pill-btn sm ${lowFx ? "active" : ""}`}
                  onClick={() => !lowFx && toggleLowFx()}
                >
                  Low
                </button>
              </div>
            </div>
          </div>,
          document.body
        )}

      {editorState.open && (
        <CustomThemeModal
          initial={editorState.editing}
          existingCount={customThemes.length}
          anchorPos={pos}
          onSave={handleSaveCustom}
          onDelete={editorState.editing ? handleDeleteCustom : undefined}
          onCancel={handleCancelEditor}
        />
      )}

      {apiKeysOpen && !appConfig?.custom_only && <ApiKeysModal onClose={() => setApiKeysOpen(false)} />}
    </>
  );
};
