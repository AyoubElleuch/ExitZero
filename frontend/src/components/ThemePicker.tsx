import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { DEFAULT_LAYOUT, useHudStore, type ThemeId } from "../state/store";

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
  const setTheme = useHudStore((s) => s.setTheme);
  const layout = useHudStore((s) => s.layout);
  const resetLayout = useHudStore((s) => s.resetLayout);
  const lowFx = useHudStore((s) => s.lowFx);
  const toggleLowFx = useHudStore((s) => s.toggleLowFx);

  const [open, setOpen] = useState(false);
  const [appearanceOpen, setAppearanceOpen] = useState(false);
  const [pos, setPos] = useState<{ top: number; right: number }>({ top: 52, right: 16 });

  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  const active = THEMES.find((t) => t.id === theme) || THEMES[0];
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
            style={{ top: pos.top, right: pos.right, width: 264 }}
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
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <span className="theme-swatch-mini" aria-hidden="true">
                  <span style={{ background: active.swatches[0] }} />
                  <span style={{ background: active.swatches[2] }} />
                  <span style={{ background: active.swatches[3] }} />
                </span>
                <span style={{ fontSize: 10, color: "var(--text-primary)", fontWeight: 600 }}>
                  {active.name}
                </span>
                <span style={{ fontSize: 10, color: "var(--text-secondary)" }}>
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
              </div>
            )}

            {/* 2. Panel Layout */}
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
    </>
  );
};
