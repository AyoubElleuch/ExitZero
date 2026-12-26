import { create } from "zustand";
import { IS_STATIC_REPLAY } from "../config";
import type {
  AppConfig,
  BenchData,
  CatalogModelItem,
  ProvidersStatus,
  RunListItem,
} from "../transport/types";
import { applyEvent, initialState } from "./reducer";
import type { RunEnvelope, RunState } from "./types";

export type HudMode = "live" | "replay" | "static-replay";
export type MeterTab = "COST" | "CHECKS" | "WALL" | "TOKENS";

export interface SelectedInspector {
  kind: "task" | "overview";
  taskId?: string;
  attempt?: number;
  checkIndex?: number;
}

export type PackId = "core-72" | "hard-72" | "extreme-72";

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
  selectedEffort: "low" | "high" | "max";
  maxOutputTokens: number;
  budgetUsd: number;
  promptSig: boolean;
  promptTrace: boolean;
  cacheTtl: "5m" | "1h";

  // UI state
  hoveredTaskId: string | null;
  selectedInspector: SelectedInspector | null;
  meterTab: MeterTab;
  lowFx: boolean;
  squareMode: boolean;
  runLocallyOpen: boolean;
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
  setSelectedEffort: (effort: "low" | "high" | "max") => void;
  setMaxOutputTokens: (n: number) => void;
  setPromptSig: (v: boolean) => void;
  setPromptTrace: (v: boolean) => void;
  setHoveredTaskId: (taskId: string | null) => void;
  openTaskInspector: (taskId: string, attempt?: number, checkIndex?: number) => void;
  openOverviewInspector: () => void;
  closeInspector: () => void;
  setMeterTab: (tab: MeterTab) => void;
  toggleLowFx: () => void;
  toggleSquareMode: () => void;
  setRunLocallyOpen: (open: boolean) => void;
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

  hoveredTaskId: null,
  selectedInspector: null,
  meterTab: "COST",
  lowFx: false,
  squareMode: false,
  runLocallyOpen: false,
  toastError: null,

  setAppConfig: (cfg) =>
    set((s) => ({
      appConfig: cfg,
      selectedModel: s.appConfig ? s.selectedModel : cfg.default_executor_model,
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
  setHoveredTaskId: (hoveredTaskId) => set({ hoveredTaskId }),
  openTaskInspector: (taskId, attempt, checkIndex) =>
    set({ selectedInspector: { kind: "task", taskId, attempt, checkIndex } }),
  openOverviewInspector: () => set({ selectedInspector: { kind: "overview" } }),
  closeInspector: () => set({ selectedInspector: null }),
  setMeterTab: (meterTab) => set({ meterTab }),
  toggleLowFx: () => set((s) => ({ lowFx: !s.lowFx })),
  toggleSquareMode: () => set((s) => ({ squareMode: !s.squareMode })),
  setRunLocallyOpen: (runLocallyOpen) => set({ runLocallyOpen }),
  setToastError: (toastError) => set({ toastError }),
}));
