import { IS_STATIC_REPLAY } from "../config";
import type { CustomThemeItem } from "../transport/types";

export type BuiltinThemeId = "obsidian" | "alabaster" | "espresso" | "fog" | "phosphor";
export type ThemeId = BuiltinThemeId | string;

export const BUILTIN_THEME_IDS: BuiltinThemeId[] = [
  "obsidian",
  "alabaster",
  "espresso",
  "fog",
  "phosphor",
];

export const CUSTOM_THEMES_STORAGE_KEY = "exitzero_custom_themes_v1";
export const THEME_STORAGE_KEY = "exitzero_theme_v1";

const MANAGED_CSS_VARS = [
  "--bg-viewport",
  "--bg-header",
  "--bg-canvas",
  "--bg-panel",
  "--bg-panel-alt",
  "--bg-inset",
  "--bg-popover",
  "--bg-replay",
  "--bg-lane",
  "--bg-lane-active",
  "--bg-hover",
  "--stage-shadow",
  "--border-hairline",
  "--border-strong",
  "--border-hover",
  "--text-primary",
  "--text-secondary",
  "--text-dim",
  "--blue",
  "--blue-soft",
  "--emerald",
  "--emerald-soft",
  "--amber",
  "--amber-soft",
  "--red",
  "--red-soft",
  "--run-bg",
  "--run-bg-hover",
  "--run-text",
  "--run-glow",
  "--dim-hex",
  "--dot-empty",
  "--skel-a",
  "--skel-b",
];

export function isBuiltinTheme(id: string): id is BuiltinThemeId {
  return (BUILTIN_THEME_IDS as string[]).includes(id);
}

export function normalizeHex(hex: string, fallback = "#1e2430"): string {
  const clean = hex.trim().replace(/^#/, "");
  if (/^[0-9a-fA-F]{3}$/.test(clean)) {
    return `#${clean[0]}${clean[0]}${clean[1]}${clean[1]}${clean[2]}${clean[2]}`.toLowerCase();
  }
  if (/^[0-9a-fA-F]{6}$/.test(clean)) {
    return `#${clean}`.toLowerCase();
  }
  return fallback;
}

export function hexToRgb(hex: string): [number, number, number] {
  const h = normalizeHex(hex).slice(1);
  return [
    parseInt(h.slice(0, 2), 16),
    parseInt(h.slice(2, 4), 16),
    parseInt(h.slice(4, 6), 16),
  ];
}

export function rgbToHex(r: number, g: number, b: number): string {
  const clamp = (n: number) => Math.max(0, Math.min(255, Math.round(n)));
  return (
    "#" +
    [clamp(r), clamp(g), clamp(b)]
      .map((n) => n.toString(16).padStart(2, "0"))
      .join("")
  );
}

export function rgbToHsv(r: number, g: number, b: number): [number, number, number] {
  const rn = r / 255;
  const gn = g / 255;
  const bn = b / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const d = max - min;
  let h = 0;
  if (d !== 0) {
    if (max === rn) h = ((gn - bn) / d) % 6;
    else if (max === gn) h = (bn - rn) / d + 2;
    else h = (rn - gn) / d + 4;
    h *= 60;
    if (h < 0) h += 360;
  }
  const s = max === 0 ? 0 : d / max;
  const v = max;
  return [h, s, v];
}

export function hsvToRgb(h: number, s: number, v: number): [number, number, number] {
  const hh = ((h % 360) + 360) % 360;
  const c = v * s;
  const x = c * (1 - Math.abs(((hh / 60) % 2) - 1));
  const m = v - c;
  let r1 = 0;
  let g1 = 0;
  let b1 = 0;
  if (hh < 60) [r1, g1, b1] = [c, x, 0];
  else if (hh < 120) [r1, g1, b1] = [x, c, 0];
  else if (hh < 180) [r1, g1, b1] = [0, c, x];
  else if (hh < 240) [r1, g1, b1] = [0, x, c];
  else if (hh < 300) [r1, g1, b1] = [x, 0, c];
  else [r1, g1, b1] = [c, 0, x];
  return [
    Math.round((r1 + m) * 255),
    Math.round((g1 + m) * 255),
    Math.round((b1 + m) * 255),
  ];
}

export function hexToHsv(hex: string): [number, number, number] {
  const [r, g, b] = hexToRgb(hex);
  return rgbToHsv(r, g, b);
}

export function hsvToHex(h: number, s: number, v: number): string {
  const [r, g, b] = hsvToRgb(h, s, v);
  return rgbToHex(r, g, b);
}

function relativeLuminance(hex: string): number {
  const [r, g, b] = hexToRgb(hex).map((c) => {
    const v = c / 255;
    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function mixHex(a: string, b: string, weightB: number): string {
  const [r1, g1, b1] = hexToRgb(a);
  const [r2, g2, b2] = hexToRgb(b);
  const w = Math.max(0, Math.min(1, weightB));
  return rgbToHex(
    r1 * (1 - w) + r2 * w,
    g1 * (1 - w) + g2 * w,
    b1 * (1 - w) + b2 * w
  );
}

function rgba(hex: string, alpha: number): string {
  const [r, g, b] = hexToRgb(hex);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/**
 * Derive a complete, high-contrast ExitZero CSS variable palette from 4 user-picked swatches:
 * [0] Canvas / Background
 * [1] Panel / Surface
 * [2] Primary Accent (blue/active/wire)
 * [3] Signal / Success (emerald/checks)
 */
export function isLightTheme(themeId: string, customThemes: CustomThemeItem[]): boolean {
  if (themeId === "alabaster") return true;
  if (isBuiltinTheme(themeId)) return false;
  const ct = customThemes.find((t) => t.id === themeId);
  if (!ct) return false;
  return relativeLuminance(normalizeHex(ct.swatches[0], "#0a0c10")) > 0.38;
}

export function deriveThemeVars(swatches: [string, string, string, string]): Record<string, string> {
  const c0 = normalizeHex(swatches[0], "#0a0c10");
  const c1 = normalizeHex(swatches[1], "#121722");
  const c2 = normalizeHex(swatches[2], "#2e7cf6");
  const c3 = normalizeHex(swatches[3], "#26d07c");

  const isLight = relativeLuminance(c0) > 0.38;
  const liftTarget = isLight ? "#000000" : "#ffffff";
  const sinkTarget = isLight ? "#0f172a" : "#000000";

  const panelAlt = mixHex(c1, liftTarget, isLight ? 0.04 : 0.06);
  const inset = isLight ? mixHex(c0, sinkTarget, 0.04) : mixHex(c0, "#000000", 0.28);
  const hover = mixHex(c1, liftTarget, isLight ? 0.08 : 0.1);
  const headerTop = mixHex(c1, liftTarget, isLight ? 0.02 : 0.05);
  const viewportGlow = mixHex(c0, c2, isLight ? 0.06 : 0.14);

  const borderHairline = mixHex(c1, liftTarget, isLight ? 0.14 : 0.15);
  const borderStrong = mixHex(c1, liftTarget, isLight ? 0.24 : 0.26);
  const borderHover = mixHex(c1, liftTarget, isLight ? 0.36 : 0.4);

  const textPrimary = isLight ? "#0f172a" : "#f3f7fc";
  const textSecondary = isLight ? mixHex("#0f172a", c0, 0.22) : mixHex("#f3f7fc", c0, 0.21);
  const textDim = isLight ? mixHex("#0f172a", c0, 0.38) : mixHex("#f3f7fc", c0, 0.38);

  const amber = isLight ? "#d97706" : "#f5a623";
  const red = isLight ? "#dc2626" : "#ff5768";
  const runText = relativeLuminance(c3) > 0.34 ? "#05140c" : "#ffffff";
  const runHover = mixHex(c3, relativeLuminance(c3) > 0.34 ? "#ffffff" : "#000000", 0.12);

  return {
    "--bg-viewport": `radial-gradient(circle at 50% 0%, ${viewportGlow} 0%, ${c0} 68%)`,
    "--bg-header": `linear-gradient(180deg, ${headerTop} 0%, ${c0} 100%)`,
    "--bg-canvas": c0,
    "--bg-panel": c1,
    "--bg-panel-alt": panelAlt,
    "--bg-inset": inset,
    "--bg-popover": mixHex(c1, c0, 0.25),
    "--bg-replay": rgba(c1, 0.96),
    "--bg-lane": rgba(c1, 0.94),
    "--bg-lane-active": rgba(mixHex(c1, c2, 0.12), 0.96),
    "--bg-hover": hover,
    "--stage-shadow": isLight
      ? "0 20px 60px rgba(15, 23, 42, 0.14)"
      : "0 24px 80px rgba(0, 0, 0, 0.72)",

    "--border-hairline": borderHairline,
    "--border-strong": borderStrong,
    "--border-hover": borderHover,

    "--text-primary": textPrimary,
    "--text-secondary": textSecondary,
    "--text-dim": textDim,

    "--blue": c2,
    "--blue-soft": rgba(c2, isLight ? 0.13 : 0.18),
    "--emerald": c3,
    "--emerald-soft": rgba(c3, isLight ? 0.13 : 0.16),
    "--amber": amber,
    "--amber-soft": rgba(amber, isLight ? 0.13 : 0.17),
    "--red": red,
    "--red-soft": rgba(red, isLight ? 0.13 : 0.17),
    "--run-bg": c3,
    "--run-bg-hover": runHover,
    "--run-text": runText,
    "--run-glow": rgba(c3, isLight ? 0.28 : 0.34),
    "--dim-hex": mixHex(c1, liftTarget, isLight ? 0.12 : 0.14),
    "--dot-empty": mixHex(c0, liftTarget, isLight ? 0.1 : 0.08),
    "--skel-a": mixHex(c1, liftTarget, 0.05),
    "--skel-b": mixHex(c1, liftTarget, 0.13),
  };
}

export function clearCustomThemeVars(): void {
  const root = document.documentElement;
  for (const k of MANAGED_CSS_VARS) {
    root.style.removeProperty(k);
  }
}

export function applyCustomThemePreview(swatches: [string, string, string, string]): void {
  const root = document.documentElement;
  root.setAttribute("data-theme", "custom");
  const vars = deriveThemeVars(swatches);
  for (const [k, v] of Object.entries(vars)) {
    root.style.setProperty(k, v);
  }
}

export function applyThemeToDocument(themeId: ThemeId, customThemes: CustomThemeItem[]): void {
  const root = document.documentElement;
  if (isBuiltinTheme(themeId)) {
    clearCustomThemeVars();
    root.setAttribute("data-theme", themeId);
    return;
  }
  const found = customThemes.find((t) => t.id === themeId);
  if (found) {
    applyCustomThemePreview(found.swatches);
  } else {
    clearCustomThemeVars();
    root.setAttribute("data-theme", "obsidian");
  }
}

export function loadLocalCustomThemes(): CustomThemeItem[] {
  try {
    const raw = window.localStorage.getItem(CUSTOM_THEMES_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (x): x is CustomThemeItem =>
        x &&
        typeof x === "object" &&
        typeof x.id === "string" &&
        typeof x.name === "string" &&
        Array.isArray(x.swatches) &&
        x.swatches.length === 4 &&
        x.swatches.every((c: unknown) => typeof c === "string")
    );
  } catch {
    return [];
  }
}

export function saveLocalCustomThemes(themes: CustomThemeItem[]): void {
  try {
    window.localStorage.setItem(CUSTOM_THEMES_STORAGE_KEY, JSON.stringify(themes));
  } catch {
    // ignore
  }
}

export function persistCustomThemesDual(themes: CustomThemeItem[]): void {
  saveLocalCustomThemes(themes);
  if (!IS_STATIC_REPLAY) {
    fetch("/api/user-data/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ custom_themes: themes }),
    }).catch(() => {});
  }
}

export function persistActiveThemeDual(themeId: ThemeId): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, themeId);
  } catch {
    // ignore
  }
  if (!IS_STATIC_REPLAY) {
    fetch("/api/user-data/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ active_theme: themeId }),
    }).catch(() => {});
  }
}
