import React from "react";
import { useHudStore } from "../state/store";

// Set VITE_REPO_URL at build time (e.g. https://github.com/<owner>/ExitZero) to show the real clone URL.
const REPO_URL = (import.meta.env.VITE_REPO_URL as string | undefined) || "https://github.com/<your-handle>/ExitZero";

export const RunLocallyModal: React.FC = () => {
  const open = useHudStore((s) => s.runLocallyOpen);
  const setOpen = useHudStore((s) => s.setRunLocallyOpen);
  if (!open) return null;

  return (
    <div className="modal-overlay" onClick={() => setOpen(false)}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <strong style={{ fontSize: 14 }}>Run ExitZero Locally</strong>
          <button className="pill-btn" onClick={() => setOpen(false)}>
            CLOSE
          </button>
        </div>
        <p style={{ fontSize: 11, color: "var(--text-secondary)", marginTop: 0 }}>
          This public site plays recorded, scrubbed JSONL runs with zero backend. To execute live LLM swarms
          verified by local <code>pytest</code> sandboxes on Windows, macOS, or Linux:
        </p>
        <pre className="code-block" style={{ marginBottom: 12 }}>
{`git clone ${REPO_URL}
cd ExitZero
cp .env.example .env   # add OPENROUTER_API_KEY
python -m pip install -r requirements.txt
npm --prefix frontend install
npm start`}
        </pre>
        <div style={{ fontSize: 10, color: "var(--text-dim)" }}>
          Starts FastAPI on <code>http://127.0.0.1:8741</code> and opens the chromeless HUD automatically.
        </div>
      </div>
    </div>
  );
};
