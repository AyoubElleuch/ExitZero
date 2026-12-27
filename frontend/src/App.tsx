import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AssemblePanel } from "./components/AssemblePanel";
import { BenchPanel } from "./components/BenchPanel";
import { CommandBar } from "./components/CommandBar";
import { ConcurrencySweepModal } from "./components/ConcurrencySweepModal";
import { ConfirmModal } from "./components/ConfirmModal";
import { CustomTestsModal } from "./components/CustomTestsModal";
import { Header } from "./components/Header";
import { InspectorDrawer } from "./components/InspectorDrawer";
import { MeterPanel } from "./components/MeterPanel";
import { loadLocalFavorites, saveLocalFavorites } from "./components/ModelPicker";
import { ModelPanel } from "./components/ModelPanel";
import { OrchestratorPanel } from "./components/OrchestratorPanel";
import { PricePanel } from "./components/PricePanel";
import { ReplayBar } from "./components/ReplayBar";
import { RunDiffModal } from "./components/RunDiffModal";
import { RunLocallyModal } from "./components/RunLocallyModal";
import { RunLogPanel } from "./components/RunLogPanel";
import { SplitHandle } from "./components/SplitHandle";
import { StageFrame } from "./components/StageFrame";
import { SurfacesPanel } from "./components/SurfacesPanel";
import { Ticker } from "./components/Ticker";
import { TokensPanel } from "./components/TokensPanel";
import { VerifyPanel } from "./components/VerifyPanel";
import { WireCanvas } from "./components/WireCanvas";
import { WorkerLanes } from "./components/WorkerLanes";
import { IS_STATIC_REPLAY } from "./config";
import { DebugPage } from "./pages/DebugPage";
import { findNextRetryMs, ReplayEngine, type ReplaySpeed } from "./replay/ReplayEngine";
import { useHudStore, type PackId } from "./state/store";
import {
  applyThemeToDocument,
  loadLocalCustomThemes,
  saveLocalCustomThemes,
  THEME_STORAGE_KEY,
} from "./utils/customThemes";
import { LiveApiSource } from "./transport/LiveApiSource";
import { StaticFileSource } from "./transport/StaticFileSource";
import type { DataSource } from "./transport/types";
import type { ParsedCommand } from "./utils/commands";

export const App: React.FC = () => {
  if (!IS_STATIC_REPLAY && window.location.pathname === "/debug") {
    return <DebugPage />;
  }

  const dataSource: DataSource = useMemo(
    () => (IS_STATIC_REPLAY ? new StaticFileSource() : new LiveApiSource()),
    []
  );
  const liveApi = dataSource.mode === "live" ? (dataSource as LiveApiSource) : null;

  const unsubWsRef = useRef<(() => void) | null>(null);
  const replayRef = useRef<ReplayEngine | null>(null);
  const dragStartRef = useRef<number>(0);
  const [deleteTarget, setDeleteTarget] = useState<{
    title: string;
    detail: string;
    runIds: string[];
  } | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [loadingReplay, setLoadingReplay] = useState(false);
  const [diffOpen, setDiffOpen] = useState(false);
  const [sweepOpen, setSweepOpen] = useState(false);

  const hudMode = useHudStore((s) => s.hudMode);
  const streamConnected = useHudStore((s) => s.streamConnected);
  const runState = useHudStore((s) => s.runState);
  const customTestsOpen = useHudStore((s) => s.customTestsOpen);
  const setCustomTestsOpen = useHudStore((s) => s.setCustomTestsOpen);

  const stopSubscriptions = useCallback(() => {
    if (unsubWsRef.current) {
      unsubWsRef.current();
      unsubWsRef.current = null;
    }
    if (replayRef.current) {
      replayRef.current.destroy();
      replayRef.current = null;
    }
  }, []);

  const refreshMetadata = useCallback(async (packOverride?: PackId) => {
    const store = useHudStore.getState();
    const targetPack = packOverride || store.selectedPack || "core-72";
    try {
      const [cfg, runs, bench, prov, cat, prefs] = await Promise.all([
        dataSource.getConfig(),
        dataSource.listRuns(),
        dataSource.getBench(targetPack),
        dataSource.getProvidersStatus(false),
        dataSource.getModelsCatalog ? dataSource.getModelsCatalog(false).catch(() => []) : Promise.resolve([]),
        dataSource.getUserPreferences ? dataSource.getUserPreferences().catch(() => null) : Promise.resolve(null),
      ]);
      if (cfg.custom_only) {
        for (const item of cat) {
          if (cfg.models[item.id]) cfg.models[item.id].availability = item.availability;
        }
      }
      store.setAppConfig(cfg);
      if (cfg.custom_only || cat.length > 0) store.setCatalogModels(cat);
      // Hydrate favorites & settings from disk (data/preferences/) + localStorage dual-sync
      const localFavs = loadLocalFavorites();
      if (prefs) {
        const mergedFavs = Array.from(new Set([...(prefs.favorite_models || []), ...localFavs]));
        store.setFavoriteModels(mergedFavs);
        saveLocalFavorites(mergedFavs);
        if (mergedFavs.length !== (prefs.favorite_models || []).length && dataSource.saveUserPreferences) {
          dataSource.saveUserPreferences({ favorite_models: mergedFavs }).catch(() => {});
        }
        if (prefs.settings?.selected_model && (!cfg.custom_only || cfg.models[prefs.settings.selected_model]?.availability === "available")) store.setSelectedModel(prefs.settings.selected_model);
        if (!packOverride && prefs.settings?.selected_pack) {
          store.setSelectedPack(prefs.settings.selected_pack);
          if (prefs.settings.selected_pack !== targetPack) {
            dataSource.getBench(prefs.settings.selected_pack).then((b) => useHudStore.getState().setBenchData(b)).catch(() => {});
          }
        }
        if (prefs.settings?.selected_effort) store.setSelectedEffort(prefs.settings.selected_effort);
        if (prefs.settings?.max_output_tokens) store.setMaxOutputTokens(prefs.settings.max_output_tokens);
        if (typeof prefs.settings?.prompt_sig === "boolean") store.setPromptSig(prefs.settings.prompt_sig);
        if (typeof prefs.settings?.prompt_trace === "boolean") store.setPromptTrace(prefs.settings.prompt_trace);

        // Dual-sync custom themes (disk data/preferences/custom_themes.json + localStorage)
        const localThemes = loadLocalCustomThemes();
        const diskThemes = Array.isArray(prefs.custom_themes) ? prefs.custom_themes : [];
        const byId = new Map<string, typeof localThemes[number]>();
        for (const t of diskThemes) byId.set(t.id, t);
        for (const t of localThemes) if (!byId.has(t.id)) byId.set(t.id, t);
        const mergedThemes = Array.from(byId.values());
        store.setCustomThemes(mergedThemes);
        saveLocalCustomThemes(mergedThemes);
        if (mergedThemes.length !== diskThemes.length && dataSource.saveUserPreferences) {
          dataSource.saveUserPreferences({ custom_themes: mergedThemes }).catch(() => {});
        }
        const savedDiskTheme = prefs.settings?.active_theme;
        const localTheme = window.localStorage.getItem(THEME_STORAGE_KEY);
        if (!localTheme && savedDiskTheme) {
          applyThemeToDocument(savedDiskTheme, mergedThemes);
          useHudStore.setState({ theme: savedDiskTheme });
          try {
            window.localStorage.setItem(THEME_STORAGE_KEY, savedDiskTheme);
          } catch {
            // ignore
          }
        } else {
          applyThemeToDocument(useHudStore.getState().theme, mergedThemes);
        }
      } else {
        store.setFavoriteModels(localFavs);
      }
      store.setRunsList(runs);
      store.setBenchData(bench);
      store.setProvidersStatus(prov);
    } catch (e) {
      store.setToastError(String(e));
    }
  }, [dataSource]);

  const attachLiveRun = useCallback(
    (runId: string) => {
      if (!liveApi) return;
      stopSubscriptions();
      const store = useHudStore.getState();
      store.setHudMode("live");
      store.resetRunState();
      unsubWsRef.current = liveApi.subscribeRun(runId, 0, {
        onConnected: () => useHudStore.getState().setStreamConnected(true),
        onDisconnected: () => useHudStore.getState().setStreamConnected(false),
        onTerminal: () => {
          useHudStore.getState().setStreamConnected(false);
          refreshMetadata();
        },
        onEvent: (ev) => useHudStore.getState().applyIncomingEvent(ev),
      });
    },
    [liveApi, stopSubscriptions, refreshMetadata]
  );

  const loadReplay = useCallback(
    async (runIdOrSlug: string, autoPlay = true) => {
      stopSubscriptions();
      const store = useHudStore.getState();
      setLoadingReplay(true);
      try {
        const res = await dataSource.getRunEvents(runIdOrSlug, 0);
        const targetMeta = store.runsList.find(
          (r) => r.run_id === runIdOrSlug || r.slug === runIdOrSlug
        );
        const engine = new ReplayEngine(res.events, {
          onState: (st, clkMs, lastEv) => {
            const s = useHudStore.getState();
            s.setRunState(st);
            s.setReplayMeta({
              replayClockMs: clkMs,
              replayEffectiveRate: engine.getEffectiveRate(),
            });
            if (lastEv) {
              useHudStore.setState({
                lastEventPulse: {
                  type: lastEv.type,
                  seq: lastEv.seq,
                  workerId: lastEv.data?.worker_id ?? null,
                  taskId: lastEv.data?.task_id ?? null,
                  tMs: lastEv.t_ms,
                },
              });
            }
          },
          onPlayChange: (playing) => useHudStore.getState().setReplayMeta({ replayPlaying: playing }),
        });
        replayRef.current = engine;
        store.setHudMode(IS_STATIC_REPLAY ? "static-replay" : "replay");
        store.setReplayMeta({
          replayDurationMs: engine.durationMs,
          replayClockMs: 0,
          replaySpeed: engine.getSpeed(),
          replayEffectiveRate: engine.getEffectiveRate(),
          replaySlug: targetMeta?.slug || runIdOrSlug,
          recordedAtUtc: targetMeta?.started_at || res.events[0]?.ts || null,
          activeRunId: targetMeta?.run_id || runIdOrSlug,
        });
        engine.seek(0);
        if (autoPlay) engine.play();
      } catch (e) {
        store.setToastError(String(e));
      } finally {
        setLoadingReplay(false);
      }
    },
    [dataSource, stopSubscriptions]
  );

  // Initial bootstrap
  useEffect(() => {
    let active = true;
    (async () => {
      await refreshMetadata();
      if (!active) return;
      const store = useHudStore.getState();
      const params = new URLSearchParams(window.location.search);
      const qReplay = params.get("replay");

      if (IS_STATIC_REPLAY) {
        const initialSlug = qReplay || store.runsList[0]?.slug || store.runsList[0]?.run_id;
        if (initialSlug) {
          await loadReplay(initialSlug, true);
        }
        return;
      }

      if (liveApi) {
        try {
          const h = await liveApi.getHealth();
          store.setBackendHealth(h.ok, h.python_version);
          if (qReplay) {
            await loadReplay(qReplay, true);
          } else if (h.active_run_id) {
            attachLiveRun(h.active_run_id);
          } else if (store.runsList.length > 0) {
            // Hydrate latest recorded run into replay view? Stay in READY live mode with latest run selectable
          }
        } catch {
          store.setBackendHealth(false, "3.10");
        }
      }
    })();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") useHudStore.getState().closeInspector();
    };
    window.addEventListener("keydown", onKeyDown);

    // Liveness watchdog: if a live run appears running in UI but ended on backend, backfill & unlock automatically
    const rosterPoll = window.setInterval(async () => {
      const state = useHudStore.getState();
      if (!state.appConfig?.custom_only || !dataSource.getModelsCatalog) return;
      try {
        const [catalog, bench] = await Promise.all([dataSource.getModelsCatalog(false), dataSource.getBench(state.selectedPack)]);
        useHudStore.getState().setCatalogModels(catalog);
        if (useHudStore.getState().selectedPack === state.selectedPack) useHudStore.getState().setBenchData(bench);
        const cfg = useHudStore.getState().appConfig;
        if (cfg) {
          const models = { ...cfg.models };
          for (const item of catalog) if (models[item.id]) models[item.id] = { ...models[item.id], availability: item.availability };
          const available = catalog.find((item) => item.availability === "available");
          const default_executor_model = models[cfg.default_executor_model]?.availability === "available" ? cfg.default_executor_model : available?.id ?? cfg.default_executor_model;
          useHudStore.getState().setAppConfig({ ...cfg, models, default_executor_model });
        }
      } catch { /* retain prior snapshot if the local service is unavailable */ }
    }, 30_000);
    const watchdog = window.setInterval(async () => {
      if (!liveApi) return;
      const st = useHudStore.getState();
      if (st.hudMode !== "live" || !st.runState.run_id || st.runState.status !== "running") return;
      try {
        const h = await liveApi.getHealth();
        if (h.active_run_id !== st.runState.run_id) {
          const res = await liveApi.getRunEvents(st.runState.run_id, st.runState.last_seq);
          for (const ev of res.events) {
            useHudStore.getState().applyIncomingEvent(ev);
          }
          if (useHudStore.getState().runState.status === "running") {
            useHudStore.getState().resetRunState();
          }
          stopSubscriptions();
          useHudStore.getState().setStreamConnected(false);
          refreshMetadata();
        }
      } catch {
        // ignore transient poll errors
      }
    }, 8000);

    return () => {
      active = false;
      window.clearInterval(watchdog);
      window.clearInterval(rosterPoll);
      window.removeEventListener("keydown", onKeyDown);
      stopSubscriptions();
    };
  }, [refreshMetadata, liveApi, attachLiveRun, loadReplay, stopSubscriptions]);

  const handleCommand = useCallback(
    async (cmd: ParsedCommand) => {
      const store = useHudStore.getState();
      if (cmd.kind === "help") {
        store.setToastError("/run · /model <id> · /effort low|high|max · /replay <id> · /live · /speed 2|fit45 · /cancel");
        return;
      }
      if (cmd.kind === "model") {
        store.setSelectedModel(cmd.model);
        return;
      }
      if (cmd.kind === "effort") {
        store.setSelectedEffort(cmd.effort);
        return;
      }
      if (cmd.kind === "speed") {
        if (replayRef.current) {
          replayRef.current.setSpeed(cmd.speed);
          store.setReplayMeta({
            replaySpeed: cmd.speed,
            replayEffectiveRate: replayRef.current.getEffectiveRate(),
          });
        }
        return;
      }
      if (cmd.kind === "replay") {
        await loadReplay(cmd.target, true);
        return;
      }
      if (cmd.kind === "live") {
        if (IS_STATIC_REPLAY) {
          store.setRunLocallyOpen(true);
          return;
        }
        stopSubscriptions();
        store.setHudMode("live");
        store.setReplayMeta({
          replayPlaying: false,
          replayClockMs: 0,
          replayDurationMs: 0,
          replaySlug: null,
          recordedAtUtc: null,
          activeRunId: null,
        });
        store.resetRunState();
        return;
      }
      if (cmd.kind === "cancel") {
        if (liveApi && store.runState.run_id && store.runState.status === "running") {
          const rid = store.runState.run_id;
          try {
            await liveApi.cancelRun(rid);
          } catch (e) {
            const msg = String(e);
            // If backend says 409 (already ended/cancelled), resync instead of staying stuck!
            if (!msg.includes("409") && !msg.includes("run_not_active")) {
              store.setToastError(msg);
            }
          }
          // Always backfill final events and ensure UI unlocks cleanly
          try {
            const res = await liveApi.getRunEvents(rid, useHudStore.getState().runState.last_seq);
            for (const ev of res.events) {
              useHudStore.getState().applyIncomingEvent(ev);
            }
            if (res.terminal || useHudStore.getState().runState.status !== "running") {
              stopSubscriptions();
              useHudStore.getState().setStreamConnected(false);
              await refreshMetadata();
            }
          } catch {
            stopSubscriptions();
            useHudStore.getState().setStreamConnected(false);
            useHudStore.getState().resetRunState();
            await refreshMetadata();
          }
        }
        return;
      }
      if (cmd.kind === "run") {
        if (IS_STATIC_REPLAY || !liveApi) {
          store.setRunLocallyOpen(true);
          return;
        }
        const model = cmd.model || store.selectedModel;
        const effort = cmd.effort || store.selectedEffort;
        if (store.appConfig?.custom_only && store.appConfig.models[model]?.availability !== "available") {
          store.setToastError("Configured model is offline, unknown or not allowed");
          return;
        }
        try {
          const res = await liveApi.startRun({
            pack_id: store.selectedPack || "core-72",
            model,
            effort,
            max_output_tokens: store.maxOutputTokens,
            budget_usd: store.budgetUsd,
            concurrency_cap: store.appConfig?.defaults.concurrency_cap ?? 10,
            llm_review: false,
            cache_ttl: store.cacheTtl,
            prompt_options: { spec: true, sig: store.promptSig, trace: store.promptTrace },
          });
          attachLiveRun(res.run_id);
        } catch (e) {
          store.setToastError(String(e));
        }
      }
    },
    [liveApi, attachLiveRun, loadReplay, stopSubscriptions]
  );

  const handleRefreshProviders = useCallback(async () => {
    const st = await dataSource.getProvidersStatus(true);
    useHudStore.getState().setProvidersStatus(st);
  }, [dataSource]);

  const handleSelectPack = useCallback(
    async (packId: PackId) => {
      if (dataSource.saveUserPreferences) {
        dataSource.saveUserPreferences({ selected_pack: packId }).catch(() => {});
      }
      try {
        const b = await dataSource.getBench(packId);
        useHudStore.getState().setBenchData(b);
      } catch {
        // ignore
      }
    },
    [dataSource]
  );

  const handleConfirmDelete = useCallback(async () => {
    if (!deleteTarget || !liveApi) return;
    setDeleting(true);
    const store = useHudStore.getState();
    try {
      for (const rid of deleteTarget.runIds) {
        await liveApi.deleteRun(rid);
      }
      const deletedSet = new Set(deleteTarget.runIds);
      if (store.activeRunId && deletedSet.has(store.activeRunId)) {
        stopSubscriptions();
        store.setHudMode("live");
        store.resetRunState();
      }
      await refreshMetadata();
      setDeleteTarget(null);
    } catch (e) {
      store.setToastError(String(e));
    } finally {
      setDeleting(false);
    }
  }, [deleteTarget, liveApi, stopSubscriptions, refreshMetadata]);

  const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, Math.round(v)));

  const showDisconnectBanner = hudMode === "live" && runState.run_id !== null && runState.status === "running" && !streamConnected;

  return (
    <StageFrame>
      <Header
        onSelectPack={handleSelectPack}
        onRun={() => handleCommand({ kind: "run" })}
        onCancel={() => handleCommand({ kind: "cancel" })}
      />

      <main className="hud-main">
        <aside className="hud-col-left">
          <OrchestratorPanel />
          <SplitHandle
            direction="vertical"
            onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.leftR1; }}
            onDrag={(dy) => useHudStore.getState().setLayoutPatch({ leftR1: clamp(dragStartRef.current + dy, 96, 360) })}
          />
          <ModelPanel />
          <SplitHandle
            direction="vertical"
            onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.leftR2; }}
            onDrag={(dy) => useHudStore.getState().setLayoutPatch({ leftR2: clamp(dragStartRef.current + dy, 118, 260) })}
          />
          <PricePanel />
          <SplitHandle
            direction="vertical"
            onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.leftR3; }}
            onDrag={(dy) => useHudStore.getState().setLayoutPatch({ leftR3: clamp(dragStartRef.current + dy, 96, 260) })}
          />
          <SurfacesPanel onRefresh={liveApi ? handleRefreshProviders : undefined} />
        </aside>

        <SplitHandle
          direction="horizontal"
          onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.leftW; }}
          onDrag={(dx) => useHudStore.getState().setLayoutPatch({ leftW: clamp(dragStartRef.current + dx, 230, 520) })}
        />

        <section className="hud-col-center">
          {showDisconnectBanner && (
            <div className="disconnect-banner">
              LIVE STREAM DISCONNECTED — reconnecting &amp; backfilling from seq {runState.last_seq}…
            </div>
          )}
          <div className="center-header-strip">
            <div className="wire-label">DISPATCH</div>
            <div className="wire-label" style={{ textAlign: "right" }}>MERGE</div>
          </div>
          <WireCanvas />
          <WorkerLanes />
        </section>

        <SplitHandle
          direction="horizontal"
          onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.rightW; }}
          onDrag={(dx) => useHudStore.getState().setLayoutPatch({ rightW: clamp(dragStartRef.current - dx, 260, 540) })}
        />

        <aside className="hud-col-right">
          <AssemblePanel onLoadReplay={(id) => loadReplay(id, true)} />
          <SplitHandle
            direction="vertical"
            onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.rightR1; }}
            onDrag={(dy) => useHudStore.getState().setLayoutPatch({ rightR1: clamp(dragStartRef.current + dy, 180, 460) })}
          />
          <VerifyPanel />
          <SplitHandle
            direction="vertical"
            onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.rightR2; }}
            onDrag={(dy) => useHudStore.getState().setLayoutPatch({ rightR2: clamp(dragStartRef.current + dy, 88, 260) })}
          />
          <TokensPanel />
        </aside>
      </main>

      <SplitHandle
        direction="vertical"
        onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.bottomH; }}
        onDrag={(dy) => useHudStore.getState().setLayoutPatch({ bottomH: clamp(dragStartRef.current - dy, 110, 520) })}
        title="Drag up/down to resize Run Log, Bench & Meter"
      />

      <section className="hud-bottom">
        <RunLogPanel />
        <SplitHandle
          direction="horizontal"
          onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.benchW; }}
          onDrag={(dx) => useHudStore.getState().setLayoutPatch({ benchW: clamp(dragStartRef.current - dx, 220, 780) })}
        />
        <BenchPanel
          onLoadReplay={(id) => loadReplay(id, true)}
          onOpenDiff={liveApi ? () => setDiffOpen(true) : undefined}
          onOpenSweep={() => setSweepOpen(true)}
          onRequestDeleteModel={
            liveApi
              ? (modelLabel, runIds, packLabel) =>
                  setDeleteTarget({
                    title: `Delete ${modelLabel} (${packLabel})?`,
                    detail: `This will permanently delete ${runIds.length} recorded run${runIds.length === 1 ? "" : "s"} for ${modelLabel} from your local runs/ folder and remove it from the ${packLabel} bench.`,
                    runIds,
                  })
              : undefined
          }
        />
        <SplitHandle
          direction="horizontal"
          onDragStart={() => { dragStartRef.current = useHudStore.getState().layout.meterW; }}
          onDrag={(dx) => useHudStore.getState().setLayoutPatch({ meterW: clamp(dragStartRef.current - dx, 200, 520) })}
        />
        <MeterPanel />
      </section>

      <footer className="hud-footer-bar">
        <CommandBar onCommand={handleCommand} />
        <Ticker />
      </footer>

      <ReplayBar
        loading={loadingReplay}
        onTogglePlay={() => {
          const eng = replayRef.current;
          if (!eng) return;
          if (eng.isPlaying()) eng.pause();
          else eng.play();
        }}
        onSeek={(ms) => replayRef.current?.seekSmooth(ms)}
        onSpeed={(sp: ReplaySpeed) => {
          const eng = replayRef.current;
          if (!eng) return;
          eng.setSpeed(sp);
          useHudStore.getState().setReplayMeta({
            replaySpeed: sp,
            replayEffectiveRate: eng.getEffectiveRate(),
          });
        }}
        onNextRetry={() => {
          const eng = replayRef.current;
          if (!eng) return;
          const nxt = findNextRetryMs(eng.events, eng.getClockMs());
          if (nxt !== null) eng.seek(nxt);
        }}
        onSelectRun={(target) => loadReplay(target, true)}
        onRequestDeleteRun={
          liveApi
            ? (run) =>
                setDeleteTarget({
                  title: `Delete recorded run?`,
                  detail: `Permanently delete "${run.run_id}" (${run.executor_model.split("/").pop() || run.executor_model} · ${run.checks_passed}/72 · ${run.status}) from your local runs/ folder?`,
                  runIds: [run.run_id],
                })
            : undefined
        }
        onReturnLive={
          !IS_STATIC_REPLAY
            ? () => {
                stopSubscriptions();
                const s = useHudStore.getState();
                s.setHudMode("live");
                s.setReplayMeta({
                  replayPlaying: false,
                  replayClockMs: 0,
                  replayDurationMs: 0,
                  replaySlug: null,
                  recordedAtUtc: null,
                  activeRunId: null,
                });
                s.resetRunState();
              }
            : undefined
        }
      />

      <InspectorDrawer dataSource={dataSource} />
      <RunLocallyModal />
      {diffOpen && <RunDiffModal onClose={() => setDiffOpen(false)} />}
      {sweepOpen && (
        <ConcurrencySweepModal
          liveApi={liveApi}
          onClose={() => setSweepOpen(false)}
          onRefresh={() => refreshMetadata()}
        />
      )}
      {customTestsOpen && (
        <CustomTestsModal
          onClose={() => setCustomTestsOpen(false)}
          onPackChanged={async (selectCustom?: boolean) => {
            if (selectCustom) {
              useHudStore.getState().setSelectedPack("custom");
              await handleSelectPack("custom");
              await refreshMetadata("custom");
            } else {
              await refreshMetadata();
            }
          }}
        />
      )}
      <ConfirmModal
        open={deleteTarget !== null}
        title={deleteTarget?.title || ""}
        detail={deleteTarget?.detail || ""}
        confirmLabel="Delete permanently"
        busy={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
      />
    </StageFrame>
  );
};
