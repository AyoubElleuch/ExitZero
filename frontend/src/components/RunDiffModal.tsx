import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useHudStore } from "../state/store";
import type { RunListItem } from "../transport/types";
import { formatDurationMs, formatUsd } from "../utils/format";
import { ModelLogo } from "./ModelLogo";

interface RunDiffModalProps {
  onClose: () => void;
}

interface CompareRunSummary {
  run_id: string;
  model: string;
  short_label: string;
  effort: string;
  pack_id: string;
  status: string;
  checks_passed: number;
  check_count: number;
  tasks_verified: number;
  task_count: number;
  cost_usd: number;
  wall_time_ms: number;
  retries_used: number;
}

interface CompareTaskSide {
  task_id: string;
  title: string;
  tag: string;
  verified: boolean;
  passed: number;
  total: number;
  attempts: number;
  cost_usd: number;
  duration_ms: number | null;
  code: string;
}

interface CompareTaskRow {
  task_id: string;
  title: string;
  tag: string;
  outcome_diff: "both_pass" | "both_fail" | "only_a" | "only_b";
  checks_delta: number;
  a: CompareTaskSide;
  b: CompareTaskSide;
  unified_diff: string;
}

interface RunComparisonData {
  run_a: CompareRunSummary;
  run_b: CompareRunSummary;
  same_pack: boolean;
  same_pack_revision: boolean | null;
  deltas: {
    checks: number;
    tasks: number;
    cost_usd: number;
    wall_time_ms: number;
  };
  counts: {
    both_pass: number;
    both_fail: number;
    only_a: number;
    only_b: number;
  };
  tasks: CompareTaskRow[];
}

export function scoresDiffer(row: Pick<CompareTaskRow, "outcome_diff" | "checks_delta">): boolean {
  return row.outcome_diff === "only_a" || row.outcome_diff === "only_b" || row.checks_delta !== 0;
}

const PROVIDER_META: Record<string, { label: string; logoId: string }> = {
  openrouter: { label: "OpenRouter", logoId: "openrouter" },
  openai: { label: "OpenAI", logoId: "openai" },
  google: { label: "Google", logoId: "gemini" },
  anthropic: { label: "Anthropic", logoId: "anthropic" },
  vercel: { label: "Vercel", logoId: "vercel" },
  infron: { label: "Infron", logoId: "infron" },
  custom: { label: "Private", logoId: "ollama" },
};

function providerFromModelId(modelId: string): { id: string; label: string; logoId: string } {
  let id = "openrouter";
  if (modelId.startsWith("openai::")) id = "openai";
  else if (modelId.startsWith("google::")) id = "google";
  else if (modelId.startsWith("anthropic::")) id = "anthropic";
  else if (modelId.startsWith("vercel::")) id = "vercel";
  else if (modelId.startsWith("infron::")) id = "infron";
  else if (modelId.startsWith("custom::")) id = "custom";
  const meta = PROVIDER_META[id] || { label: id, logoId: "ollama" };
  return { id, ...meta };
}

function shortModelName(modelId: string): string {
  return (modelId || "").split("/").pop()?.split("::").pop() || modelId || "unknown";
}

function packBadgeLabel(packId: string): { text: string; tone: string } | null {
  if (packId === "extreme-72") return { text: "EXTRA HARD", tone: "prov-ant" };
  if (packId === "hard-72") return { text: "HARD", tone: "prov-or" };
  if (packId === "go-24") return { text: "GO", tone: "prov-goog" };
  if (packId === "typescript-24") return { text: "TYPESCRIPT", tone: "prov-goog" };
  if (packId === "custom") return { text: "CUSTOM", tone: "prov-goog" };
  return null;
}

function fmtPctDelta(a: number, b: number): string {
  if (a <= 0) return "";
  const pct = Math.round(((b - a) / a) * 100);
  if (pct === 0) return " (0%)";
  return pct > 0 ? ` (+${pct}%)` : ` (${pct}%)`;
}

type PairCandidate = Pick<RunListItem, "pack_id" | "pack_hash" | "run_id" | "is_active" | "executor_model">;

export function pickPairForPack(runs: PairCandidate[], packId: string): [string, string] {
  const inPack = runs.filter((r) => r.pack_id === packId);
  const completed = inPack.filter((r) => !r.is_active);
  const list = completed.length >= 2 ? completed : inPack;
  if (list.length < 2) return [list[0]?.run_id || "", list[0]?.run_id || ""];
  const first = list[0];
  const others = list.slice(1);
  const matching = others.filter((r) => first.pack_hash && r.pack_hash === first.pack_hash);
  const pool = matching.length ? matching : others;
  const diffModel = pool.find((r) => r.executor_model !== first.executor_model);
  return [first.run_id, (diffModel || pool[0]).run_id];
}

export function RevisionNotice({ matches }: { matches: boolean | null }) {
  if (matches === true) return null;
  return (
    <div className="rd-warn-pill rd-revision" role="status">
      {matches === false
        ? "Different pack revisions. Scores may reflect changes to the tests."
        : "Pack revision unknown. These runs may have used different tests."}
      {" "}Only shared tasks appear below.
    </div>
  );
}

interface DiffRunDropdownProps {
  side: "A" | "B";
  runs: RunListItem[];
  value: string;
  onChange: (runId: string) => void;
}

const DiffRunDropdown: React.FC<DiffRunDropdownProps> = ({ side, runs, value, onChange }) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [pos, setPos] = useState<{ top: number; left: number; width: number }>({
    top: 80,
    left: 40,
    width: 420,
  });

  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);

  const selected = runs.find((r) => r.run_id === value) || runs[0] || null;
  const selectedProv = selected ? providerFromModelId(selected.executor_model) : null;
  const selectedName = selected ? `${shortModelName(selected.executor_model)} (${selected.effort})` : "Select run";

  const filteredRuns = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return runs;
    return runs.filter(
      (r) =>
        r.executor_model.toLowerCase().includes(q) ||
        r.run_id.toLowerCase().includes(q) ||
        r.pack_id.toLowerCase().includes(q) ||
        (r.effort || "").toLowerCase().includes(q)
    );
  }, [runs, query]);

  const openMenu = () => {
    if (triggerRef.current) {
      const rect = triggerRef.current.getBoundingClientRect();
      const width = Math.max(360, rect.width);
      const left = Math.max(12, Math.min(rect.left, window.innerWidth - width - 12));
      setPos({ top: rect.bottom + 6, left, width });
    }
    setQuery("");
    setOpen(true);
    window.setTimeout(() => searchRef.current?.focus(), 20);
  };

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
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
      if (e.key === "Escape") {
        e.stopPropagation();
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocDown);
    window.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("mousedown", onDocDown);
      window.removeEventListener("keydown", onKey, true);
    };
  }, [open]);

  return (
    <div className="rd-picker">
      <button
        ref={triggerRef}
        type="button"
        className={`mp-trigger rd-trigger side-${side === "A" ? "a" : "b"} ${open ? "open" : ""}`}
        onClick={() => (open ? setOpen(false) : openMenu())}
        title={selected ? `${selected.executor_model} · ${selected.run_id}` : `Select Run ${side}`}
      >
        <span className="mp-trigger-left">
          {selected && <ModelLogo modelId={selected.executor_model} size={16} />}
          <span className="mp-trigger-text">{selectedName}</span>
          {selectedProv && (
            <span className="mp-prov-logo" title={`API: ${selectedProv.label}`}>
              <ModelLogo modelId={selectedProv.logoId} size={12} />
            </span>
          )}
        </span>
        <span className="rd-trigger-right">
          {selected && (
            <span className={`rd-trigger-score ${selected.checks_passed >= (selected.check_count || 72) ? "perfect" : ""}`}>
              {selected.checks_passed}/{selected.check_count || 72}
            </span>
          )}
          <span className="mp-trigger-caret">{open ? "▴" : "▾"}</span>
        </span>
      </button>

      {open &&
        createPortal(
          <div
            ref={popoverRef}
            className="mp-popover rd-popover"
            style={{ top: pos.top, left: pos.left, width: pos.width, zIndex: 520 }}
            onClick={(e) => e.stopPropagation()}
          >
            {runs.length > 5 && (
              <div className="mp-search-wrap">
                <input
                  ref={searchRef}
                  type="text"
                  className="mp-search-input"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={`Search ${runs.length} recorded runs…`}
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
                <span className="mp-count">{filteredRuns.length}</span>
              </div>
            )}

            <div className="mp-list" style={{ maxHeight: 340 }}>
              {filteredRuns.map((r) => {
                const isSelected = r.run_id === value;
                const prov = providerFromModelId(r.executor_model);
                const total = r.check_count || 72;
                const perfect = r.checks_passed >= total;
                const tier = packBadgeLabel(r.pack_id);
                return (
                  <div
                    key={r.run_id}
                    className={`mp-row ${isSelected ? "selected" : ""}`}
                    onClick={() => {
                      onChange(r.run_id);
                      setOpen(false);
                    }}
                  >
                    <div className="mp-row-main">
                      <div className="mp-row-top">
                        <ModelLogo modelId={r.executor_model} size={15} />
                        <span className="mp-row-label">
                          {shortModelName(r.executor_model)} ({r.effort})
                        </span>
                        <span className="mp-prov-logo" title={`API: ${prov.label}`}>
                          <ModelLogo modelId={prov.logoId} size={12} />
                        </span>
                        {tier && (
                          <span className={`mp-prov-badge ${tier.tone}`}>{tier.text}</span>
                        )}
                      </div>
                      <div className="mp-row-sub">
                        <span className="mp-row-id">{r.run_id}</span>
                        <span className="mp-row-meta">
                          {r.wall_time_ms ? formatDurationMs(r.wall_time_ms) : ""}
                          {r.cost_usd !== undefined ? ` · ${formatUsd(r.cost_usd)}` : ""}
                        </span>
                      </div>
                    </div>
                    <span className={`rp-score ${perfect ? "perfect" : ""}`}>
                      {r.checks_passed}/{total}
                    </span>
                  </div>
                );
              })}
              {filteredRuns.length === 0 && (
                <div className="rd-empty-note">No runs match &ldquo;{query}&rdquo;</div>
              )}
            </div>
          </div>,
          document.body
        )}
    </div>
  );
};

const CodeWithLineNumbers: React.FC<{ code: string }> = ({ code }) => {
  const lines = (code || "# No code artifact saved").split("\n");
  return (
    <div className="rd-code-scroll">
      <table className="rd-code-table">
        <tbody>
          {lines.map((line, idx) => (
            <tr key={idx}>
              <td className="rd-ln">{idx + 1}</td>
              <td className="rd-lc">{line || " "}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export const RunDiffModal: React.FC<RunDiffModalProps> = ({ onClose }) => {
  const runsList = useHudStore((s) => s.runsList);
  const selectedPack = useHudStore((s) => s.selectedPack);
  const appConfig = useHudStore((s) => s.appConfig);

  const packCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const r of runsList) {
      counts[r.pack_id] = (counts[r.pack_id] || 0) + 1;
    }
    return counts;
  }, [runsList]);

  const packTiers = useMemo(() => {
    const customTitle =
      appConfig?.packs?.find((p) => p.pack_id === "custom")?.title?.trim() || "Custom";
    const base = [
      { id: "core-72", label: "Default", tone: "tier-default" },
      { id: "hard-72", label: "Hard", tone: "tier-hard" },
      { id: "extreme-72", label: "Extra Hard", tone: "tier-extreme" },
      { id: "go-24", label: "Go", tone: "tier-default" },
      { id: "typescript-24", label: "TypeScript", tone: "tier-default" },
      { id: "custom", label: customTitle, tone: "tier-custom" },
    ];
    return base.filter((t) => (packCounts[t.id] || 0) > 0 || !["custom", "go-24", "typescript-24"].includes(t.id));
  }, [appConfig, packCounts]);

  const initialPack = useMemo(() => {
    if ((packCounts[selectedPack] || 0) >= 2) return selectedPack;
    const firstComparable = packTiers.find((t) => (packCounts[t.id] || 0) >= 2);
    return firstComparable?.id || selectedPack;
  }, [selectedPack, packCounts, packTiers]);

  const [diffPack, setDiffPack] = useState<string>(initialPack);
  const packRuns = useMemo(
    () => runsList.filter((r) => r.pack_id === diffPack),
    [runsList, diffPack]
  );

  const [initA, initB] = useMemo(() => pickPairForPack(runsList, initialPack), [runsList, initialPack]);
  const [runA, setRunA] = useState<string>(initA);
  const [runB, setRunB] = useState<string>(initB);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<RunComparisonData | null>(null);

  const handleSelectPack = (nextPack: string) => {
    if (nextPack === diffPack) return;
    setDiffPack(nextPack);
    const [a, b] = pickPairForPack(runsList, nextPack);
    setRunA(a);
    setRunB(b);
    setSelectedTaskId(null);
  };

  const [filterMode, setFilterMode] = useState<"all" | "diffs">("all");
  const [viewMode, setViewMode] = useState<"split" | "unified">("split");
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  useEffect(() => {
    if (!runA || !runB) {
      setLoading(false);
      return;
    }
    let active = true;
    setData(null);
    setLoading(true);
    setError(null);
    fetch(`/api/runs/compare?run_a=${encodeURIComponent(runA)}&run_b=${encodeURIComponent(runB)}`)
      .then(async (r) => {
        if (!r.ok) {
          const txt = await r.text();
          throw new Error(txt || `HTTP ${r.status}`);
        }
        return r.json();
      })
      .then((res: RunComparisonData) => {
        if (!active) return;
        setData(res);
        const firstDiff = res.tasks.find(scoresDiffer);
        setSelectedTaskId((prev) =>
          prev && res.tasks.some((t) => t.task_id === prev)
            ? prev
            : (firstDiff || res.tasks[0])?.task_id || null
        );
        setLoading(false);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [runA, runB]);

  const differences = useMemo(() => data?.tasks.filter(scoresDiffer) ?? [], [data]);
  const visibleTasks = filterMode === "diffs" ? differences : data?.tasks ?? [];

  const activeTask = useMemo(() => {
    if (!data) return null;
    return (
      visibleTasks.find((t) => t.task_id === selectedTaskId) ||
      visibleTasks[0] ||
      null
    );
  }, [data, visibleTasks, selectedTaskId]);

  const provA = data ? providerFromModelId(data.run_a.model) : null;
  const provB = data ? providerFromModelId(data.run_b.model) : null;

  return createPortal(
    <div
      className="ak-backdrop"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Side-by-Side Model Diff"
    >
      <div className="ak-modal rd-modal" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="ak-header ct-header">
          <div className="ct-header-left">
            <div className="ak-title">Model Diff</div>
            <div className="tier-group" role="group" aria-label="Filter diff by benchmark difficulty">
              {packTiers.map((tier) => {
                const count = packCounts[tier.id] || 0;
                const active = diffPack === tier.id;
                const disabled = count < 2;
                return (
                  <button
                    key={tier.id}
                    type="button"
                    className={`tier-btn ${tier.tone} ${active ? "active" : ""}`}
                    disabled={disabled}
                    title={
                      disabled
                        ? `Need at least 2 recorded runs in ${tier.label} to compare (currently ${count})`
                        : `Compare runs in ${tier.label} (${count} recorded)`
                    }
                    onClick={() => handleSelectPack(tier.id)}
                  >
                    {tier.label}
                  </button>
                );
              })}
            </div>
          </div>
          <button type="button" className="ak-close-btn" onClick={onClose} aria-label="Close">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {/* Custom Run A vs Run B Picker Bar (scoped strictly to selected pack) */}
        <div className="rd-pick-bar">
          <DiffRunDropdown side="A" runs={packRuns} value={runA} onChange={setRunA} />

          <button
            type="button"
            className="rd-swap-btn"
            title="Swap Run A and Run B"
            aria-label="Swap Run A and Run B"
            onClick={() => {
              setRunA(runB);
              setRunB(runA);
            }}
          >
            ⇄
          </button>

          <DiffRunDropdown side="B" runs={packRuns} value={runB} onChange={setRunB} />
        </div>

        {data && <RevisionNotice matches={data.same_pack_revision} />}

        {/* KPI Delta Strip (or accurate KPI skeleton while loading) */}
        {loading ? (
          <div className="rd-kpi-strip">
            {[1, 2, 3, 4].map((n) => (
              <div key={n} className="rd-kpi-card">
                <div className="ez-skel" style={{ height: 9, width: 58 }} />
                <div className="ez-skel" style={{ height: 15, width: 132, marginTop: 6 }} />
              </div>
            ))}
          </div>
        ) : data ? (
          <div className="rd-kpi-strip">
            <div className="rd-kpi-card">
              <span className="rd-kpi-lbl">CHECKS</span>
              <div className="rd-kpi-val">
                <span>
                  {data.run_a.checks_passed}/{data.run_a.check_count} → {data.run_b.checks_passed}/{data.run_b.check_count}
                </span>
                <span className={`rd-delta ${data.deltas.checks > 0 ? "good" : data.deltas.checks < 0 ? "bad" : ""}`}>
                  {data.deltas.checks > 0 ? `+${data.deltas.checks}` : data.deltas.checks}
                </span>
              </div>
            </div>

            <div className="rd-kpi-card">
              <span className="rd-kpi-lbl">COST</span>
              <div className="rd-kpi-val">
                <span>
                  {formatUsd(data.run_a.cost_usd)} → {formatUsd(data.run_b.cost_usd)}
                </span>
                <span className={`rd-delta ${data.deltas.cost_usd < 0 ? "good" : data.deltas.cost_usd > 0 ? "bad" : ""}`}>
                  {data.deltas.cost_usd > 0
                    ? `+${formatUsd(data.deltas.cost_usd)}${fmtPctDelta(data.run_a.cost_usd, data.run_b.cost_usd)}`
                    : data.deltas.cost_usd < 0
                      ? `-${formatUsd(Math.abs(data.deltas.cost_usd))}${fmtPctDelta(data.run_a.cost_usd, data.run_b.cost_usd)}`
                      : "$0.00 (0%)"}
                </span>
              </div>
            </div>

            <div className="rd-kpi-card">
              <span className="rd-kpi-lbl">WALL TIME</span>
              <div className="rd-kpi-val">
                <span>
                  {formatDurationMs(data.run_a.wall_time_ms)} → {formatDurationMs(data.run_b.wall_time_ms)}
                </span>
                <span className={`rd-delta ${data.deltas.wall_time_ms < 0 ? "good" : data.deltas.wall_time_ms > 0 ? "bad" : ""}`}>
                  {data.deltas.wall_time_ms > 0
                    ? `+${formatDurationMs(data.deltas.wall_time_ms)}${fmtPctDelta(data.run_a.wall_time_ms, data.run_b.wall_time_ms)}`
                    : data.deltas.wall_time_ms < 0
                      ? `-${formatDurationMs(Math.abs(data.deltas.wall_time_ms))}${fmtPctDelta(data.run_a.wall_time_ms, data.run_b.wall_time_ms)}`
                      : "0ms (0%)"}
                </span>
              </div>
            </div>

            <div className="rd-kpi-card">
              <span className="rd-kpi-lbl">DISAGREEMENTS</span>
              <div className="rd-kpi-val">
                <span className="rd-split-a" title={data.run_a.short_label}>
                  Left only: {data.counts.only_a}
                </span>
                <span className="rd-split-sep">·</span>
                <span className="rd-split-b" title={data.run_b.short_label}>
                  Right only: {data.counts.only_b}
                </span>
              </div>
            </div>
          </div>
        ) : null}

        {/* Main 2-column body */}
        <div className="rd-body">
          {loading ? (
            /* Accurate Structural Loading Skeleton */
            <>
              <aside className="rd-task-sidebar">
                <div className="rd-filter-bar">
                  <div className="ez-skel" style={{ height: 22, width: 64 }} />
                  <div className="ez-skel" style={{ height: 22, width: 68 }} />
                </div>
                <div className="rd-task-list">
                  {Array.from({ length: 11 }).map((_, idx) => (
                    <div key={idx} className="rd-skel-task-row">
                      <div className="ez-skel" style={{ height: 11, width: `${55 + ((idx * 17) % 35)}%` }} />
                      <div className="ez-skel" style={{ height: 11, width: 52 }} />
                    </div>
                  ))}
                </div>
              </aside>

              <section className="rd-code-panel">
                <div className="rd-code-head">
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <div className="ez-skel" style={{ height: 14, width: 170 }} />
                    <div className="ez-skel" style={{ height: 14, width: 72 }} />
                  </div>
                  <div className="ez-skel" style={{ height: 28, width: 178 }} />
                </div>
                <div className="rd-split-grid">
                  {[0, 1].map((col) => (
                    <div key={col} className="rd-code-col">
                      <div className="rd-col-bar">
                        <div className="ez-skel" style={{ height: 14, width: 140 }} />
                        <div className="ez-skel" style={{ height: 12, width: 96 }} />
                      </div>
                      <div className="rd-skel-code">
                        {[72, 48, 86, 62, 34, 78, 54, 88, 42, 66, 58, 74, 38, 82].map((w, i) => (
                          <div key={i} className="ez-skel" style={{ height: 11, width: `${w}%` }} />
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </>
          ) : error ? (
            <div style={{ padding: 20, gridColumn: "1 / -1" }}>
              <div className="ak-error">{error}</div>
            </div>
          ) : data ? (
            <>
              {/* Left Task List */}
              <aside className="rd-task-sidebar">
                <div className="rd-filter-bar">
                  <button
                    type="button"
                    className={`pill-btn sm ${filterMode === "all" ? "active" : ""}`}
                    onClick={() => setFilterMode("all")}
                  >
                    All ({data.tasks.length})
                  </button>
                  <button
                    type="button"
                    className={`pill-btn sm ${filterMode === "diffs" ? "active" : ""}`}
                    onClick={() => setFilterMode("diffs")}
                  >
                    Diffs ({differences.length})
                  </button>
                </div>

                <div className="rd-task-list">
                  {visibleTasks.length === 0 ? (
                    <div className="rd-empty-note">
                      {data.tasks.length ? "No score differences on shared tasks." : "No shared tasks in these runs."}
                    </div>
                  ) : (
                    visibleTasks.map((t) => {
                      const active = activeTask?.task_id === t.task_id;
                      const isDiff = scoresDiffer(t);
                      return (
                        <button
                          key={t.task_id}
                          type="button"
                          className={`rd-task-item ${active ? "active" : ""} ${isDiff ? "diff" : ""}`}
                          onClick={() => setSelectedTaskId(t.task_id)}
                        >
                          <span className="rd-task-name" title={t.title}>{t.task_id}</span>
                          <span className="rd-task-scores">
                            <span className={`rd-sc ${t.a.verified ? "ok" : "fail"}`}>{t.a.passed}/4</span>
                            <span className="rd-sc-arrow">→</span>
                            <span className={`rd-sc ${t.b.verified ? "ok" : "fail"}`}>{t.b.passed}/4</span>
                          </span>
                        </button>
                      );
                    })
                  )}
                </div>
              </aside>

              {/* Right Code Comparison Pane */}
              <section className="rd-code-panel">
                {activeTask ? (
                  <>
                    <div className="rd-code-head">
                      <div className="rd-code-title">
                        <strong>{activeTask.title}</strong>
                        <code>{activeTask.task_id}</code>
                      </div>
                      <div className="ct-steps">
                        <button
                          type="button"
                          className={`ct-step ${viewMode === "split" ? "active" : ""}`}
                          onClick={() => setViewMode("split")}
                        >
                          Side-by-Side
                        </button>
                        <button
                          type="button"
                          className={`ct-step ${viewMode === "unified" ? "active" : ""}`}
                          onClick={() => setViewMode("unified")}
                        >
                          Unified Diff
                        </button>
                      </div>
                    </div>

                    {viewMode === "split" ? (
                      <div className="rd-split-grid">
                        <div className="rd-code-col">
                          <div className="rd-col-bar side-a">
                            <span className="rd-col-model">
                              <ModelLogo modelId={data.run_a.model} size={15} />
                              <span>{data.run_a.short_label}</span>
                              {provA && (
                                <span className="mp-prov-logo" title={`API: ${provA.label}`}>
                                  <ModelLogo modelId={provA.logoId} size={11} />
                                </span>
                              )}
                            </span>
                            <span className={`rd-col-stat ${activeTask.a.verified ? "ok" : "fail"}`}>
                              {activeTask.a.passed}/4 · {activeTask.a.attempts} att · {formatUsd(activeTask.a.cost_usd)}
                            </span>
                          </div>
                          <CodeWithLineNumbers code={activeTask.a.code} />
                        </div>

                        <div className="rd-code-col">
                          <div className="rd-col-bar side-b">
                            <span className="rd-col-model">
                              <ModelLogo modelId={data.run_b.model} size={15} />
                              <span>{data.run_b.short_label}</span>
                              {provB && (
                                <span className="mp-prov-logo" title={`API: ${provB.label}`}>
                                  <ModelLogo modelId={provB.logoId} size={11} />
                                </span>
                              )}
                            </span>
                            <span className={`rd-col-stat ${activeTask.b.verified ? "ok" : "fail"}`}>
                              {activeTask.b.passed}/4 · {activeTask.b.attempts} att · {formatUsd(activeTask.b.cost_usd)}
                            </span>
                          </div>
                          <CodeWithLineNumbers code={activeTask.b.code} />
                        </div>
                      </div>
                    ) : (
                      <div className="rd-unified-wrap">
                        {activeTask.unified_diff ? (
                          <pre className="rd-code-pre rd-unified-pre">
                            {activeTask.unified_diff.split("\n").map((line, idx) => {
                              const cls =
                                line.startsWith("+") && !line.startsWith("+++")
                                  ? "diff-add"
                                  : line.startsWith("-") && !line.startsWith("---")
                                    ? "diff-del"
                                    : line.startsWith("@@")
                                      ? "diff-hunk"
                                      : "";
                              return (
                                <div key={idx} className={cls}>
                                  {line || " "}
                                </div>
                              );
                            })}
                          </pre>
                        ) : (
                          <div className="rd-empty-note" style={{ padding: 24 }}>
                            Identical solution code in both runs.
                          </div>
                        )}
                      </div>
                    )}
                  </>
                ) : null}
              </section>
            </>
          ) : null}
        </div>
      </div>
    </div>,
    document.body
  );
};
