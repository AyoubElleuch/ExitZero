import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type {
  CustomPackSnapshot,
  CustomTaskItem,
  CustomVerifyResponse,
} from "../transport/types";

interface CustomTestsModalProps {
  onClose: () => void;
  onPackChanged: (selectCustom?: boolean) => Promise<void>;
}

interface DraftTask {
  originalTaskId: string | null;
  title: string;
  tag: string;
  difficulty: number;
  signature: string;
  prompt: string;
  testCode: string;
  refCode: string;
  pytestTimeoutS: number;
}

type ModalView = "list" | "editor";
type EditorTab = "details" | "tests" | "verify";

const EXAMPLE_TASK: Omit<DraftTask, "originalTaskId"> = {
  title: "Run-Length Encoder",
  tag: "RLE-CODEC",
  difficulty: 1,
  signature: "def rle_encode(s: str) -> str: ...",
  prompt:
    "Implement rle_encode(s: str) -> str in solution.py.\n" +
    "- Compress consecutive identical characters into `<char><count>` (e.g. 'aaabbc' -> 'a3b2c1').\n" +
    "- Return '' for an empty string.\n" +
    "- Preserve case sensitivity and whitespace.",
  testCode: `from solution import rle_encode


def test_basic_runs():
    assert rle_encode("aaabbc") == "a3b2c1"
    assert rle_encode("zzzz") == "z4"


def test_empty_and_single():
    assert rle_encode("") == ""
    assert rle_encode("x") == "x1"


def test_case_and_spaces():
    assert rle_encode("AAaa  !") == "A2a2 2!1"


def test_alternating_chars():
    assert rle_encode("ababab") == "a1b1a1b1a1b1"
`,
  refCode: `def rle_encode(s: str) -> str:
    if not s:
        return ""
    out: list[str] = []
    cur = s[0]
    count = 1
    for ch in s[1:]:
        if ch == cur:
            count += 1
        else:
            out.append(f"{cur}{count}")
            cur = ch
            count = 1
    out.append(f"{cur}{count}")
    return "".join(out)
`,
  pytestTimeoutS: 15,
};

const BLANK_TASK: Omit<DraftTask, "originalTaskId"> = {
  title: "",
  tag: "",
  difficulty: 2,
  signature: "def solve(x): ...",
  prompt: "Implement solve(x) in solution.py.\n- Describe the expected behavior and edge cases.",
  testCode: `import pytest
from solution import solve


def test_basic_case():
    assert solve(1) == 1


def test_edge_case():
    assert solve(0) == 0


def test_multiple_inputs():
    assert solve(2) == 2


def test_invalid_input():
    with pytest.raises(ValueError):
        solve(-1)
`,
  refCode: "",
  pytestTimeoutS: 15,
};

function taskToDraft(t: CustomTaskItem): DraftTask {
  return {
    originalTaskId: t.task_id,
    title: t.title,
    tag: t.tag,
    difficulty: t.difficulty,
    signature: t.signature,
    prompt: t.prompt,
    testCode: t.test_code,
    refCode: t.ref_code || "",
    pytestTimeoutS: t.pytest_timeout_s || 15,
  };
}

function detectTestFunctions(code: string): string[] {
  const names: string[] = [];
  const re = /^def\s+(test_[A-Za-z0-9_]+)\s*\(/gm;
  let m: RegExpExecArray | null;
  while ((m = re.exec(code)) !== null) {
    names.push(m[1]);
  }
  return names;
}

function inferTagFromTitle(title: string): string {
  const words = title
    .trim()
    .toUpperCase()
    .replace(/[^A-Z0-9\s-]/g, "")
    .split(/\s+/)
    .filter(Boolean);
  if (words.length === 0) return "CUSTOM";
  if (words.length === 1) return words[0].slice(0, 14);
  return `${words[0].slice(0, 6)}-${words[1].slice(0, 7)}`.slice(0, 14);
}

function inferSignatureFromTestCode(code: string): string | null {
  const m = code.match(/from\s+solution\s+import\s+([A-Za-z_][A-Za-z0-9_]*)/);
  return m ? `def ${m[1]}(...): ...` : null;
}

function diffLabel(d: number): string {
  return d === 1 ? "Easy" : d === 3 ? "Hard" : "Medium";
}

export const CustomTestsModal: React.FC<CustomTestsModalProps> = ({
  onClose,
  onPackChanged,
}) => {
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [verifyingAll, setVerifyingAll] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [pack, setPack] = useState<CustomPackSnapshot | null>(null);
  const [packNameDraft, setPackNameDraft] = useState("Custom");
  const [editingPackName, setEditingPackName] = useState(false);
  const [savingName, setSavingName] = useState(false);

  const [view, setView] = useState<ModalView>("list");
  const [editorTab, setEditorTab] = useState<EditorTab>("details");
  const [draft, setDraft] = useState<DraftTask>({ originalTaskId: null, ...BLANK_TASK });
  const [dragOver, setDragOver] = useState(false);

  const [verifyResult, setVerifyResult] = useState<CustomVerifyResponse | null>(null);
  const [verifiedMap, setVerifiedMap] = useState<Record<string, boolean>>({});
  const [pendingBundle, setPendingBundle] = useState<{
    bundle: Record<string, unknown>;
    title: string;
    count: number;
  } | null>(null);

  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const codeUploadRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/custom-pack")
      .then(async (r) => {
        if (r.status === 404) {
          throw new Error("Backend needs a restart to enable Custom Tests (run start.bat / start.ps1).");
        }
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((data: CustomPackSnapshot) => {
        if (!active) return;
        setPack(data);
        setPackNameDraft(data.title || "Custom");
        setView("list");
        setLoading(false);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : String(e));
        setPack({
          exists: false,
          pack_id: "custom",
          version: "1.0.0",
          title: "Custom",
          task_count: 0,
          check_count: 0,
          tasks: [],
        });
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy && !verifying) {
        if (editingPackName) {
          setEditingPackName(false);
          setPackNameDraft(pack?.title || "Custom");
        } else {
          onClose();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, busy, verifying, editingPackName, pack?.title]);

  const detectedTests = useMemo(() => detectTestFunctions(draft.testCode), [draft.testCode]);
  const testCountOk = detectedTests.length === 4 && new Set(detectedTests).size === 4;
  const tasks = pack?.tasks ?? [];
  const hasTasks = tasks.length > 0;

  const openEditorForNew = (preset: Omit<DraftTask, "originalTaskId">, tab: EditorTab = "details") => {
    setDraft({ originalTaskId: null, ...preset });
    setVerifyResult(null);
    setError(null);
    setEditorTab(tab);
    setView("editor");
  };

  const openEditorForTask = (t: CustomTaskItem) => {
    setDraft(taskToDraft(t));
    setVerifyResult(null);
    setError(null);
    setEditorTab("details");
    setView("editor");
  };

  const handleSavePackName = async () => {
    const trimmed = packNameDraft.trim() || "Custom";
    setEditingPackName(false);
    if (trimmed === (pack?.title || "Custom")) return;
    setSavingName(true);
    setError(null);
    try {
      const res = await fetch("/api/custom-pack/meta", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: trimmed }),
      });
      if (!res.ok) throw new Error(await res.text());
      const updated: CustomPackSnapshot = await res.json();
      setPack(updated);
      setPackNameDraft(updated.title);
      await onPackChanged(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSavingName(false);
    }
  };

  const handleVerify = async () => {
    setVerifying(true);
    setError(null);
    setEditorTab("verify");
    try {
      const res = await fetch("/api/custom-pack/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          test_code: draft.testCode,
          ref_code: draft.refCode,
          pytest_timeout_s: draft.pytestTimeoutS,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(typeof data?.detail === "string" ? data.detail : `HTTP ${res.status}`);
      }
      setVerifyResult(data as CustomVerifyResponse);
      if (draft.originalTaskId) {
        setVerifiedMap((m) => ({ ...m, [draft.originalTaskId!]: Boolean(data.ok) }));
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setVerifying(false);
    }
  };

  const handleVerifyAll = async () => {
    if (!hasTasks) return;
    setVerifyingAll(true);
    setError(null);
    try {
      const res = await fetch("/api/custom-pack/verify-all", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
      const nextMap: Record<string, boolean> = {};
      for (const item of data.results || []) {
        nextMap[item.task_id] = Boolean(item.ok);
      }
      setVerifiedMap(nextMap);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setVerifyingAll(false);
    }
  };

  const handleSaveTask = async () => {
    if (!draft.title.trim()) {
      setError("Please enter a test name.");
      setEditorTab("details");
      return;
    }
    if (!testCountOk) {
      setError(`Your test file needs exactly 4 'def test_*' functions (currently ${detectedTests.length}).`);
      setEditorTab("tests");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/custom-pack/tasks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          task_id: draft.originalTaskId || undefined,
          original_task_id: draft.originalTaskId || undefined,
          title: draft.title.trim(),
          tag: (draft.tag || inferTagFromTitle(draft.title)).trim(),
          difficulty: draft.difficulty,
          signature: draft.signature.trim() || "def solve(...): ...",
          prompt: draft.prompt.trim() || `Implement ${draft.title.trim()} in solution.py.`,
          test_code: draft.testCode,
          ref_code: draft.refCode,
          pytest_timeout_s: draft.pytestTimeoutS,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(typeof data?.detail === "string" ? data.detail : JSON.stringify(data?.detail ?? data));
      }
      const savedPack: CustomPackSnapshot = data.pack;
      const savedId: string = data.task_id;
      setPack(savedPack);
      setPackNameDraft(savedPack.title);
      if (verifyResult?.ok) {
        setVerifiedMap((m) => ({ ...m, [savedId]: true }));
      }
      await onPackChanged(false);
      setView("list");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteTask = async (taskId: string) => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`/api/custom-pack/tasks/${encodeURIComponent(taskId)}`, {
        method: "DELETE",
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
      setPack(data as CustomPackSnapshot);
      await onPackChanged(false);
      if (view === "editor" && draft.originalTaskId === taskId) {
        setView("list");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleImportBundle = async (bundle: Record<string, unknown>, mode: "merge" | "replace") => {
    setBusy(true);
    setError(null);
    setPendingBundle(null);
    try {
      const res = await fetch("/api/custom-pack/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bundle, mode }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(typeof data?.detail === "string" ? data.detail : `HTTP ${res.status}`);
      }
      const updated: CustomPackSnapshot = data.pack;
      setPack(updated);
      setPackNameDraft(updated.title);
      setView("list");
      await onPackChanged(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleExportPack = () => {
    const a = document.createElement("a");
    a.href = "/api/custom-pack/export";
    const slug = (pack?.title || "custom").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "custom";
    a.download = `${slug}.exitzero-pack.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  const handleFileUpload = async (file: File, target: "new" | "tests" | "ref") => {
    setError(null);
    const text = await file.text();
    const fname = file.name.toLowerCase();

    if (fname.endsWith(".json")) {
      try {
        const obj = JSON.parse(text);
        if (obj && typeof obj === "object" && Array.isArray(obj.tasks)) {
          const count = obj.tasks.length;
          const title = String(obj.title || file.name.replace(/\.json$/i, ""));
          if (hasTasks) {
            setPendingBundle({ bundle: obj, title, count });
          } else {
            await handleImportBundle(obj, "replace");
          }
          return;
        }
        openEditorForNew(
          {
            title: String(obj.title || file.name.replace(/\.json$/i, "")),
            tag: String(obj.tag || ""),
            difficulty: Number(obj.difficulty) || 2,
            signature: String(obj.signature || "def solve(...): ..."),
            prompt: String(obj.prompt || ""),
            testCode: String(obj.test_code || obj.testCode || ""),
            refCode: String(obj.ref_code || obj.refCode || ""),
            pytestTimeoutS: Number(obj.pytest_timeout_s) || 15,
          },
          "details"
        );
      } catch (e) {
        setError(`Invalid JSON file: ${e instanceof Error ? e.message : String(e)}`);
      }
      return;
    }

    if (target === "ref") {
      setDraft((p) => ({ ...p, refCode: text }));
      setVerifyResult(null);
      return;
    }

    const inferredTitle = file.name
      .replace(/^test_/, "")
      .replace(/\.py$/i, "")
      .replace(/[_-]+/g, " ")
      .replace(/\b\w/g, (c) => c.toUpperCase());
    const inferredSig = inferSignatureFromTestCode(text);

    if (target === "new") {
      openEditorForNew(
        {
          title: inferredTitle || "Custom Test",
          tag: inferTagFromTitle(inferredTitle),
          difficulty: 2,
          signature: inferredSig || "def solve(...): ...",
          prompt: `Implement ${inferredSig || "the required function"} in solution.py so all 4 tests pass.`,
          testCode: text,
          refCode: "",
          pytestTimeoutS: 15,
        },
        "tests"
      );
    } else {
      setDraft((p) => ({
        ...p,
        title: p.title || inferredTitle,
        signature: p.signature === "def solve(x): ..." && inferredSig ? inferredSig : p.signature,
        testCode: text,
      }));
      setVerifyResult(null);
    }
  };

  return createPortal(
    <div
      className="ak-backdrop"
      onClick={() => !busy && !verifying && onClose()}
      role="dialog"
      aria-modal="true"
      aria-label="Custom Tests"
    >
      <div className="ak-modal ct-modal" onClick={(e) => e.stopPropagation()}>
        {/* Clean Header */}
        <div className="ak-header ct-header">
          <div className="ct-header-left">
            {view === "editor" && (
              <button
                type="button"
                className="ct-back-btn"
                disabled={busy || verifying}
                onClick={() => {
                  setError(null);
                  setView("list");
                }}
                title="Back to tests"
              >
                ←
              </button>
            )}
            <div>
              <div className="ak-title">
                {view === "editor"
                  ? draft.originalTaskId
                    ? "Edit Test"
                    : "New Custom Test"
                  : "Custom Tests"}
              </div>
            </div>
          </div>

          <div className="ct-header-right">
            {hasTasks ? (
              editingPackName ? (
                <input
                  type="text"
                  className="ct-pack-name-input"
                  value={packNameDraft}
                  maxLength={48}
                  autoFocus
                  disabled={savingName}
                  onChange={(e) => setPackNameDraft(e.target.value)}
                  onBlur={handleSavePackName}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleSavePackName();
                    if (e.key === "Escape") {
                      e.stopPropagation();
                      setEditingPackName(false);
                      setPackNameDraft(pack?.title || "Custom");
                    }
                  }}
                  aria-label="Rename custom pack"
                />
              ) : (
                <button
                  type="button"
                  className="ct-pack-badge editable"
                  onClick={() => setEditingPackName(true)}
                  title="Click to rename pack"
                >
                  <span>{pack?.title || "Custom"}</span>
                  <span className="ct-pack-badge-icon" aria-hidden="true">✎</span>
                </button>
              )
            ) : (
              <span className="ct-pack-badge" title="Add a test first, then click to rename">
                Custom
              </span>
            )}

            <button
              type="button"
              className="ak-close-btn"
              onClick={onClose}
              disabled={busy || verifying}
              aria-label="Close"
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>
        </div>

        {/* Hidden file inputs */}
        <input
          ref={uploadInputRef}
          type="file"
          accept=".py,.json"
          style={{ display: "none" }}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) handleFileUpload(f, "new");
            e.target.value = "";
          }}
        />
        <input
          ref={codeUploadRef}
          type="file"
          accept=".py,.txt"
          style={{ display: "none" }}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) handleFileUpload(f, editorTab === "verify" ? "ref" : "tests");
            e.target.value = "";
          }}
        />

        {/* Body */}
        <div className="ct-main">
          {loading ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {[1, 2, 3].map((n) => (
                <div key={n} className="ez-skel" style={{ height: 54, width: "100%" }} />
              ))}
            </div>
          ) : view === "list" ? (
            !hasTasks ? (
              /* Calm Empty State */
              <div
                className={`ct-empty ${dragOver ? "drag-over" : ""}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  const f = e.dataTransfer.files?.[0];
                  if (f) handleFileUpload(f, "new");
                }}
              >
                <div className="ct-empty-icon" aria-hidden="true">
                  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                    <polyline points="14 2 14 8 20 8" />
                    <line x1="12" y1="18" x2="12" y2="12" />
                    <line x1="9" y1="15" x2="15" y2="15" />
                  </svg>
                </div>
                <div className="ct-empty-title">Create your custom benchmark</div>
                <div className="ct-empty-sub">
                  Drop a Python test file here, or pick an option below.
                </div>

                <div className="ct-start-cards">
                  <button
                    type="button"
                    className="ct-start-card"
                    onClick={() => uploadInputRef.current?.click()}
                  >
                    <span className="ct-start-card-title">↑ Import / Upload</span>
                    <span className="ct-start-card-desc">Load a .py test or shared pack .json</span>
                  </button>

                  <button
                    type="button"
                    className="ct-start-card primary"
                    onClick={() => openEditorForNew(BLANK_TASK, "details")}
                  >
                    <span className="ct-start-card-title">+ Write a test</span>
                    <span className="ct-start-card-desc">Start with a clean 4-check template</span>
                  </button>

                  <button
                    type="button"
                    className="ct-start-card"
                    onClick={() => openEditorForNew(EXAMPLE_TASK, "details")}
                  >
                    <span className="ct-start-card-title">★ Load example</span>
                    <span className="ct-start-card-desc">See a complete test + reference solution</span>
                  </button>
                </div>

                <div className="ct-empty-foot">
                  Each test has 4 <code>def test_*</code> checks · Add a reference solution to verify in the sandbox
                </div>
              </div>
            ) : (
              /* Clean Pack List View */
              <div className="ct-list-view">
                <div className="ct-list-bar">
                  <span className="ct-list-count">
                    <strong>{tasks.length}</strong> {tasks.length === 1 ? "test" : "tests"} · {tasks.length * 4} checks
                  </span>
                  <div className="pill-row">
                    <button
                      type="button"
                      className="pill-btn sm"
                      disabled={verifyingAll || busy}
                      onClick={handleVerifyAll}
                    >
                      {verifyingAll ? "Verifying…" : "✓ Verify All"}
                    </button>
                    <button
                      type="button"
                      className="pill-btn sm"
                      disabled={busy}
                      onClick={handleExportPack}
                      title="Export this custom pack as a shareable .exitzero-pack.json file"
                    >
                      ↓ Export
                    </button>
                    <button
                      type="button"
                      className="pill-btn sm"
                      disabled={busy}
                      onClick={() => uploadInputRef.current?.click()}
                      title="Import a .py test file or a shared .exitzero-pack.json bundle"
                    >
                      ↑ Import
                    </button>
                    <button
                      type="button"
                      className="pill-btn sm active"
                      disabled={busy}
                      onClick={() => openEditorForNew(BLANK_TASK, "details")}
                    >
                      + Add Test
                    </button>
                  </div>
                </div>

                {pendingBundle && (
                  <div className="ct-import-banner">
                    <span>
                      Import <strong>{pendingBundle.title}</strong> ({pendingBundle.count}{" "}
                      {pendingBundle.count === 1 ? "test" : "tests"})?
                    </span>
                    <div className="pill-row">
                      <button
                        type="button"
                        className="pill-btn sm active"
                        disabled={busy}
                        onClick={() => handleImportBundle(pendingBundle.bundle, "merge")}
                      >
                        Merge
                      </button>
                      <button
                        type="button"
                        className="pill-btn sm danger"
                        disabled={busy}
                        onClick={() => handleImportBundle(pendingBundle.bundle, "replace")}
                      >
                        Replace
                      </button>
                      <button
                        type="button"
                        className="pill-btn sm"
                        disabled={busy}
                        onClick={() => setPendingBundle(null)}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}

                <div className="ak-list-card ct-rows">
                  {tasks.map((t) => {
                    const vState = verifiedMap[t.task_id];
                    return (
                      <div
                        key={t.task_id}
                        className="ct-row"
                        onClick={() => openEditorForTask(t)}
                      >
                        <div className="ct-row-left">
                          <div className="ct-row-title-line">
                            <span className="ct-row-title">{t.title}</span>
                            <span className={`ct-diff-chip d${t.difficulty}`}>
                              {diffLabel(t.difficulty)}
                            </span>
                            {vState === true && <span className="ct-status-pill ok">✓ Verified</span>}
                            {vState === false && <span className="ct-status-pill fail">✗ Failed</span>}
                          </div>
                          <div className="ct-row-sub">
                            <code>{t.signature}</code>
                          </div>
                        </div>

                        <div className="ct-row-actions">
                          <button
                            type="button"
                            className="pill-btn sm"
                            onClick={(e) => {
                              e.stopPropagation();
                              openEditorForTask(t);
                            }}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="row-del-btn compact"
                            title={`Delete ${t.title}`}
                            aria-label={`Delete ${t.title}`}
                            disabled={busy}
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteTask(t.task_id);
                            }}
                          >
                            ×
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )
          ) : (
            /* Clean 3-Step Editor View */
            <div className="ct-editor-view">
              <div className="ct-step-bar">
                <div className="ct-steps" role="tablist">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={editorTab === "details"}
                    className={`ct-step ${editorTab === "details" ? "active" : ""}`}
                    onClick={() => setEditorTab("details")}
                  >
                    1. Details
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={editorTab === "tests"}
                    className={`ct-step ${editorTab === "tests" ? "active" : ""}`}
                    onClick={() => setEditorTab("tests")}
                  >
                    <span>2. Tests</span>
                    <span className={`ct-check-pill ${testCountOk ? "ok" : "warn"}`}>
                      {detectedTests.length}/4
                    </span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={editorTab === "verify"}
                    className={`ct-step ${editorTab === "verify" ? "active" : ""}`}
                    onClick={() => setEditorTab("verify")}
                  >
                    <span>3. Verify</span>
                    {verifyResult && (
                      <span className={`ct-check-pill ${verifyResult.ok ? "ok" : "fail"}`}>
                        {verifyResult.ok ? "✓" : "!"}
                      </span>
                    )}
                  </button>
                </div>

                {editorTab === "details" && !draft.originalTaskId && (
                  <button
                    type="button"
                    className="ak-text-btn"
                    onClick={() => {
                      setDraft({ originalTaskId: null, ...EXAMPLE_TASK });
                      setVerifyResult(null);
                      setError(null);
                    }}
                  >
                    Fill with example
                  </button>
                )}
                {(editorTab === "tests" || editorTab === "verify") && (
                  <button
                    type="button"
                    className="pill-btn sm"
                    disabled={busy}
                    onClick={() => codeUploadRef.current?.click()}
                  >
                    ↑ Upload .py
                  </button>
                )}
              </div>

              {editorTab === "details" && (
                <div className="ct-pane">
                  <div className="ct-row-2col">
                    <div className="ct-field">
                      <label className="ct-label">Name</label>
                      <input
                        type="text"
                        className="ct-input"
                        value={draft.title}
                        maxLength={80}
                        placeholder="e.g. Run-Length Encoder"
                        disabled={busy}
                        onChange={(e) => setDraft((p) => ({ ...p, title: e.target.value }))}
                      />
                    </div>

                    <div className="ct-field">
                      <label className="ct-label">Difficulty</label>
                      <div className="ct-seg">
                        {[
                          { v: 1, l: "Easy" },
                          { v: 2, l: "Medium" },
                          { v: 3, l: "Hard" },
                        ].map((d) => (
                          <button
                            key={d.v}
                            type="button"
                            className={`ct-seg-btn ${draft.difficulty === d.v ? "active" : ""}`}
                            disabled={busy}
                            onClick={() => setDraft((p) => ({ ...p, difficulty: d.v }))}
                          >
                            {d.l}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div className="ct-field">
                    <label className="ct-label">Function signature</label>
                    <input
                      type="text"
                      className="ct-input ct-mono"
                      value={draft.signature}
                      placeholder="def solve(x): ..."
                      spellCheck={false}
                      disabled={busy}
                      onChange={(e) => setDraft((p) => ({ ...p, signature: e.target.value }))}
                    />
                  </div>

                  <div className="ct-field ct-field-grow">
                    <label className="ct-label">Prompt</label>
                    <textarea
                      className="ct-textarea ct-prompt-lg"
                      value={draft.prompt}
                      placeholder="Describe what the model should implement in solution.py..."
                      disabled={busy}
                      onChange={(e) => setDraft((p) => ({ ...p, prompt: e.target.value }))}
                    />
                  </div>
                </div>
              )}

              {editorTab === "tests" && (
                <div
                  className={`ct-pane ct-code-pane ${dragOver ? "drag-over" : ""}`}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragOver(true);
                  }}
                  onDragLeave={() => setDragOver(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDragOver(false);
                    const f = e.dataTransfer.files?.[0];
                    if (f) handleFileUpload(f, "tests");
                  }}
                >
                  <div className="ct-code-caption">
                    <span><code>test_solution.py</code> · Must define exactly 4 <code>def test_*</code> functions</span>
                    <span className={testCountOk ? "ct-cap-ok" : "ct-cap-warn"}>
                      {testCountOk
                        ? "4/4 ready"
                        : `${detectedTests.length}/4 detected`}
                    </span>
                  </div>
                  <textarea
                    className="ct-textarea ct-code-lg"
                    value={draft.testCode}
                    onChange={(e) => {
                      setVerifyResult(null);
                      setDraft((p) => ({ ...p, testCode: e.target.value }));
                    }}
                    placeholder="Write or drop test_solution.py with 4 pytest functions..."
                    spellCheck={false}
                    disabled={busy}
                  />
                </div>
              )}

              {editorTab === "verify" && (
                <div className="ct-pane ct-verify-pane">
                  <div className="ct-code-caption">
                    <span>
                      <code>solution_ref.py</code> <span className="ct-dim">(optional — runs your 4 tests in the sandbox)</span>
                    </span>
                    <span className="ct-dim">Click Verify below to run</span>
                  </div>

                  <textarea
                    className="ct-textarea ct-code-ref"
                    value={draft.refCode}
                    onChange={(e) => {
                      setVerifyResult(null);
                      setDraft((p) => ({ ...p, refCode: e.target.value }));
                    }}
                    placeholder="Optional: paste a reference solution.py here to test your pytest suite live..."
                    spellCheck={false}
                    disabled={busy}
                  />

                  {verifyResult && (
                    <div className={`ct-verify-box ${verifyResult.ok ? "ok" : "fail"}`}>
                      <div className="ct-verify-head">
                        <strong>
                          {verifyResult.ok
                            ? verifyResult.ref_tested
                              ? `✓ ${verifyResult.passed}/${verifyResult.total} checks passed in sandbox`
                              : "✓ Test syntax & 4 checks valid"
                            : !verifyResult.ast_ok
                              ? "✗ Test validation failed"
                              : verifyResult.guard_errors.length > 0
                                ? "✗ Reference solution blocked by sandbox guard"
                                : `✗ ${verifyResult.passed}/${verifyResult.total} checks passed`}
                        </strong>
                      </div>

                      {verifyResult.ast_errors.length > 0 && (
                        <div className="ct-verify-msg">{verifyResult.ast_errors.join(" ")}</div>
                      )}

                      {verifyResult.results.length > 0 && (
                        <div className="ct-verify-pills">
                          {verifyResult.results.map((r) => (
                            <span
                              key={r.test_name}
                              className={`ct-vp ${r.status === "passed" ? "ok" : r.status === "ready" ? "ready" : "fail"}`}
                            >
                              {r.status === "passed" ? "✓" : r.status === "ready" ? "○" : "✗"} {r.test_name}
                            </span>
                          ))}
                        </div>
                      )}

                      {!verifyResult.ok && verifyResult.output && (
                        <pre className="ct-verify-out">{verifyResult.output.slice(0, 900)}</pre>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {error && <div className="ak-error">{error}</div>}
        </div>

        {/* Clean Footer */}
        <div className="ak-footer">
          {view === "editor" ? (
            <>
              <div>
                {draft.originalTaskId ? (
                  <button
                    type="button"
                    className="pill-btn danger"
                    disabled={busy || verifying}
                    onClick={() => handleDeleteTask(draft.originalTaskId!)}
                  >
                    Delete
                  </button>
                ) : (
                  <span className="ak-hint">Saved locally to tasks/custom/</span>
                )}
              </div>
              <div className="pill-row">
                <button
                  type="button"
                  className="pill-btn"
                  disabled={busy || verifying || !draft.testCode.trim()}
                  onClick={handleVerify}
                >
                  {verifying ? "Verifying…" : "▶ Verify"}
                </button>
                <button
                  type="button"
                  className="pill-btn active"
                  disabled={busy || verifying}
                  onClick={handleSaveTask}
                >
                  {busy ? "Saving…" : draft.originalTaskId ? "Save Changes" : "Add Test"}
                </button>
              </div>
            </>
          ) : (
            <>
              <span className="ak-hint">Local pack · tasks/custom/</span>
              <div className="pill-row">
                <button type="button" className="pill-btn" onClick={onClose}>
                  Close
                </button>
                {hasTasks && (
                  <button
                    type="button"
                    className="pill-btn active"
                    onClick={async () => {
                      await onPackChanged(true);
                      onClose();
                    }}
                  >
                    Use Pack
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
};
