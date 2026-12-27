import React, { useState } from "react";
import { useHudStore } from "../state/store";
import { parseCommand, type ParsedCommand } from "../utils/commands";

export const CommandBar: React.FC<{ onCommand: (cmd: ParsedCommand) => void }> = ({ onCommand }) => {
  const [input, setInput] = useState("");
  const selectedModel = useHudStore((s) => s.selectedModel);
  const selectedPack = useHudStore((s) => s.selectedPack);
  const selectedEffort = useHudStore((s) => s.selectedEffort);
  const hudMode = useHudStore((s) => s.hudMode);
  const runState = useHudStore((s) => s.runState);
  const toastError = useHudStore((s) => s.toastError);
  const setToastError = useHudStore((s) => s.setToastError);

  const isRunning = hudMode === "live" && runState.run_id !== null && runState.status === "running";
  const placeholder =
    hudMode === "static-replay"
      ? "/replay <slug> · /speed 2 · /run (opens Run Locally)"
      : `/run pack=${selectedPack} model=${selectedModel} effort=${selectedEffort}`;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    const parsed = parseCommand(input);
    if (parsed.kind === "error") {
      setToastError(parsed.message);
      return;
    }
    setToastError(null);
    onCommand(parsed);
    setInput("");
  };

  return (
    <form className="command-bar" onSubmit={submit}>
      <span className="command-prompt">[ ExitZero ] &gt;</span>
      <input
        className="command-input"
        value={input}
        onChange={(e) => setInput(e.target.value)}
        placeholder={placeholder}
        aria-label="ExitZero command bar"
      />
      {toastError && (
        <span style={{ fontSize: 10, color: "var(--red)", maxWidth: 160, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={toastError}>
          {toastError}
        </span>
      )}
      {hudMode === "live" && !isRunning && (
        <button type="button" className="run-cta-btn compact" onClick={() => onCommand({ kind: "run" })} title="Start live benchmark run (/run)">
          <svg width="9" height="9" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <path d="M4 2.5v11l9.5-5.5L4 2.5z" />
          </svg>
          <span>RUN</span>
        </button>
      )}
      {isRunning && (
        <button type="button" className="run-cta-btn compact stop" onClick={() => onCommand({ kind: "cancel" })} title="Cancel active run (/cancel)">
          <svg width="8" height="8" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <rect x="3" y="3" width="10" height="10" rx="1.5" />
          </svg>
          <span>STOP</span>
        </button>
      )}
    </form>
  );
};
