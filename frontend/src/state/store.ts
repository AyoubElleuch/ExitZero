import { create } from "zustand";
import { IS_STATIC_REPLAY } from "../config";
import type {
  AppConfig,
  BenchData,
  CatalogModelItem,
  CustomThemeItem,
  EffortLevel,
  ProvidersStatus,
  RunListItem,
} from "../transport/types";
import {
  applyThemeToDocument,
  loadLocalCustomThemes,
  persistActiveThemeDual,
  persistCustomThemesDual,
  THEME_STORAGE_KEY,
  type ThemeId,
} from "../utils/customThemes";
import { applyEvent, initialState } from "./reducer";
import type { RunEnvelope, RunState } from "./types";

export type { ThemeId };
export type HudMode = "live" | "replay" | "static-replay";
export type MeterTab = "COST" | "CHECKS" | "WALL" | "TOKENS";

const INITIAL_CUSTOM_THEMES: CustomThemeItem[] = loadLocalCustomThemes();

function loadSavedTheme(): ThemeId {
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (raw) {
      applyThemeToDocument(raw, INITIAL_CUSTOM_THEMES);
      return raw;
    }
  } catch {
    // ignore
  }
  applyThemeToDocument("obsidian", INITIAL_CUSTOM_THEMES);
  return "obsidian";
}

export interface HudLayoutSizes {
  bottomH: number;
  leftW: number;
  rightW: number;
  leftR1: number;
  leftR2: number;
  leftR3: number;
  rightR1: number;
  rightR2: number;
  benchW: number;
  meterW: number;
}

export const DEFAULT_LAYOUT: HudLayoutSizes = {
  bottomH: 194,
  leftW: 318,
  rightW: 378,
  leftR1: 172,
  leftR2: 140,
  leftR3: 140,
  rightR1: 292,
  rightR2: 116,
  benchW: 460,
  meterW: 300,
};

const LAYOUT_STORAGE_KEY = "exitzero_layout_v1";

function loadSavedLayout(): HudLayoutSizes {
  try {
    const raw = window.localStorage.getItem(LAYOUT_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_LAYOUT };
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return { ...DEFAULT_LAYOUT };
    return {
      bottomH: Number(parsed.bottomH) || DEFAULT_LAYOUT.bottomH,
      leftW: Number(parsed.leftW) || DEFAULT_LAYOUT.leftW,
      rightW: Number(parsed.rightW) || DEFAULT_LAYOUT.rightW,
      leftR1: Number(parsed.leftR1) || DEFAULT_LAYOUT.leftR1,
      leftR2: Number(parsed.leftR2) || DEFAULT_LAYOUT.leftR2,
      leftR3: Number(parsed.leftR3) || DEFAULT_LAYOUT.leftR3,
      rightR1: Number(parsed.rightR1) || DEFAULT_LAYOUT.rightR1,
      rightR2: Number(parsed.rightR2) || DEFAULT_LAYOUT.rightR2,
      benchW: Number(parsed.benchW) || DEFAULT_LAYOUT.benchW,
      meterW: Number(parsed.meterW) || DEFAULT_LAYOUT.meterW,
    };
  } catch {
    return { ...DEFAULT_LAYOUT };
  }
}

function saveLayout(l: HudLayoutSizes): void {
  try {
    window.localStorage.setItem(LAYOUT_STORAGE_KEY, JSON.stringify(l));
  } catch {
    // ignore
  }
}

export interface SelectedInspector {
  kind: "task" | "overview";
  taskId?: string;
  attempt?: number;
  checkIndex?: number;
}

export type PackId = "core-72" | "hard-72" | "extreme-72" | "go-24" | "typescript-24" | "custom";

export interface HudStore {
  // Transport & mode
  hudMode: HudMode;
  streamConnected: boolean;
  backendHealthy: boolean;
  pythonVersion: string;
  activeRunId: string | null;
  recordedAtUtc: string | null;

  // Replay clock state
  replayPlaying: boolean;
  replayClockMs: number;
  replayDurationMs: number;
  replaySpeed: "0.5" | "1" | "2" | "4" | "fit45";
  replayEffectiveRate: number;
  replaySlug: string | null;

  // Authoritative RunState
  runState: RunState;
  lastEventPulse: { type: string; seq: number; workerId: string | null; taskId: string | null; tMs: number } | null;

  // Config & catalog
  appConfig: AppConfig | null;
  catalogModels: CatalogModelItem[];
  providersStatus: ProvidersStatus | null;
  runsList: RunListItem[];
  benchData: BenchData | null;

  // User-selected run settings (for next /run)
  favoriteModels: string[];
  selectedPack: PackId;
  selectedModel: string;
  selectedEffort: EffortLevel;
  maxOutputTokens: number;
  budgetUsd: number;
  promptSig: boolean;
  promptTrace: boolean;
  cacheTtl: "5m" | "1h";

  // UI state
  theme: ThemeId;
  customThemes: CustomThemeItem[];
  layout: HudLayoutSizes;
  hoveredTaskId: string | null;
  selectedInspector: SelectedInspector | null;
  meterTab: MeterTab;
  lowFx: boolean;
  squareMode: boolean;
  runLocallyOpen: boolean;
  customTestsOpen: boolean;
  toastError: string | null;

  // Actions
  setAppConfig: (cfg: AppConfig) => void;
  setCatalogModels: (models: CatalogModelItem[]) => void;
  setProvidersStatus: (st: ProvidersStatus) => void;
  setRunsList: (runs: RunListItem[]) => void;
  setBenchData: (bench: BenchData) => void;
  setBackendHealth: (ok: boolean, pyVer: string) => void;
  setHudMode: (mode: HudMode) => void;
  setStreamConnected: (connected: boolean) => void;
  setRunState: (state: RunState) => void;
  applyIncomingEvent: (ev: RunEnvelope) => void;
  resetRunState: () => void;
  setReplayMeta: (patch: Partial<Pick<HudStore, "replayPlaying" | "replayClockMs" | "replayDurationMs" | "replaySpeed" | "replayEffectiveRate" | "replaySlug" | "recordedAtUtc" | "activeRunId">>) => void;
  setFavoriteModels: (ids: string[]) => void;
  setSelectedPack: (pack: PackId) => void;
  setSelectedModel: (model: string) => void;
  setSelectedEffort: (effort: EffortLevel) => void;
  setMaxOutputTokens: (n: number) => void;
  setPromptSig: (v: boolean) => void;
  setPromptTrace: (v: boolean) => void;
  setTheme: (theme: ThemeId) => void;
  setCustomThemes: (themes: CustomThemeItem[]) => void;
  upsertCustomTheme: (theme: CustomThemeItem, activate?: boolean) => void;
  deleteCustomTheme: (id: string) => void;
  setLayoutPatch: (patch: Partial<HudLayoutSizes>) => void;
  resetLayout: () => void;
  setHoveredTaskId: (taskId: string | null) => void;
  openTaskInspector: (taskId: string, attempt?: number, checkIndex?: number) => void;
  openOverviewInspector: () => void;
  closeInspector: () => void;
  setMeterTab: (tab: MeterTab) => void;
  toggleLowFx: () => void;
  toggleSquareMode: () => void;
  setRunLocallyOpen: (open: boolean) => void;
  setCustomTestsOpen: (open: boolean) => void;
  setToastError: (msg: string | null) => void;
}

export const useHudStore = create<HudStore>((set) => ({
  hudMode: IS_STATIC_REPLAY ? "static-replay" : "live",
  streamConnected: false,
  backendHealthy: false,
  pythonVersion: "3.10",
  activeRunId: null,
  recordedAtUtc: null,

  replayPlaying: false,
  replayClockMs: 0,
  replayDurationMs: 0,
  replaySpeed: "1",
  replayEffectiveRate: 1,
  replaySlug: null,

  runState: initialState(),
  lastEventPulse: null,

  appConfig: null,
  catalogModels: [],
  providersStatus: null,
  runsList: [],
  benchData: null,

  favoriteModels: [],
  selectedPack: "core-72",
  selectedModel: "deepseek/deepseek-v4.1-flash-1214:floor",
  selectedEffort: "low",
  maxOutputTokens: 4096,
  budgetUsd: 1.0,
  promptSig: true,
  promptTrace: true,
  cacheTtl: "5m",

  theme: loadSavedTheme(),
  customThemes: INITIAL_CUSTOM_THEMES,
  layout: loadSavedLayout(),
  hoveredTaskId: null,
  selectedInspector: null,
  meterTab: "COST",
  lowFx: false,
  squareMode: false,
  runLocallyOpen: false,
  customTestsOpen: false,
  toastError: null,

  setAppConfig: (cfg) =>
    set((s) => ({
      appConfig: cfg,
      selectedModel: s.appConfig && (!cfg.custom_only || cfg.models[s.selectedModel]?.availability === "available") ? s.selectedModel : cfg.default_executor_model,
      maxOutputTokens: s.appConfig ? s.maxOutputTokens : cfg.defaults.max_output_tokens,
      budgetUsd: s.appConfig ? s.budgetUsd : cfg.defaults.budget_usd,
    })),
  setCatalogModels: (catalogModels) => set({ catalogModels }),
  setProvidersStatus: (providersStatus) => set({ providersStatus }),
  setRunsList: (runsList) => set({ runsList }),
  setBenchData: (benchData) => set({ benchData }),
  setBackendHealth: (backendHealthy, pythonVersion) => set({ backendHealthy, pythonVersion }),
  setHudMode: (hudMode) => set({ hudMode }),
  setStreamConnected: (streamConnected) => set({ streamConnected }),
  setRunState: (runState) => set({ runState, activeRunId: runState.run_id }),
  applyIncomingEvent: (ev) =>
    set((s) => {
      try {
        const next = applyEvent(s.runState, ev);
        return {
          runState: next,
          activeRunId: next.run_id,
          lastEventPulse: {
            type: ev.type,
            seq: ev.seq,
            workerId: ev.data?.worker_id ?? null,
            taskId: ev.data?.task_id ?? null,
            tMs: ev.t_ms,
          },
        };
      } catch {
        return s;
      }
    }),
  resetRunState: () => set({ runState: initialState(), lastEventPulse: null }),
  setReplayMeta: (patch) => set((s) => ({ ...s, ...patch })),
  setFavoriteModels: (favoriteModels) => set({ favoriteModels }),
  setSelectedPack: (selectedPack) => set({ selectedPack }),
  setSelectedModel: (selectedModel) => set({ selectedModel }),
  setSelectedEffort: (selectedEffort) => set({ selectedEffort }),
  setMaxOutputTokens: (maxOutputTokens) => set({ maxOutputTokens }),
  setPromptSig: (promptSig) => set({ promptSig }),
  setPromptTrace: (promptTrace) => set({ promptTrace }),
  setTheme: (theme) =>
    set((s) => {
      applyThemeToDocument(theme, s.customThemes);
      persistActiveThemeDual(theme);
      return { theme };
    }),
  setCustomThemes: (customThemes) =>
    set((s) => {
      applyThemeToDocument(s.theme, customThemes);
      return { customThemes };
    }),
  upsertCustomTheme: (item, activate = true) =>
    set((s) => {
      const idx = s.customThemes.findIndex((t) => t.id === item.id);
      const nextList =
        idx >= 0
          ? s.customThemes.map((t, i) => (i === idx ? item : t))
          : [...s.customThemes, item];
      persistCustomThemesDual(nextList);
      const nextTheme = activate ? item.id : s.theme;
      applyThemeToDocument(nextTheme, nextList);
      if (activate) persistActiveThemeDual(nextTheme);
      return { customThemes: nextList, theme: nextTheme };
    }),
  deleteCustomTheme: (id) =>
    set((s) => {
      const nextList = s.customThemes.filter((t) => t.id !== id);
      persistCustomThemesDual(nextList);
      const nextTheme = s.theme === id ? "obsidian" : s.theme;
      applyThemeToDocument(nextTheme, nextList);
      if (s.theme === id) persistActiveThemeDual(nextTheme);
      return { customThemes: nextList, theme: nextTheme };
    }),
  setLayoutPatch: (patch) =>
    set((s) => {
      const next = { ...s.layout, ...patch };
      saveLayout(next);
      return { layout: next };
    }),
  resetLayout: () =>
    set(() => {
      const next = { ...DEFAULT_LAYOUT };
      saveLayout(next);
      return { layout: next };
    }),
  setHoveredTaskId: (hoveredTaskId) => set({ hoveredTaskId }),
  openTaskInspector: (taskId, attempt, checkIndex) =>
    set({ selectedInspector: { kind: "task", taskId, attempt, checkIndex } }),
  openOverviewInspector: () => set({ selectedInspector: { kind: "overview" } }),
  closeInspector: () => set({ selectedInspector: null }),
  setMeterTab: (meterTab) => set({ meterTab }),
  toggleLowFx: () => set((s) => ({ lowFx: !s.lowFx })),
  toggleSquareMode: () => set((s) => ({ squareMode: !s.squareMode })),
  setRunLocallyOpen: (runLocallyOpen) => set({ runLocallyOpen }),
  setCustomTestsOpen: (customTestsOpen) => set({ customTestsOpen }),
  setToastError: (toastError) => set({ toastError }),
}));
