import React, { useEffect } from "react";

interface ConfirmModalProps {
  open: boolean;
  title: string;
  detail: string;
  confirmLabel?: string;
  busy?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export const ConfirmModal: React.FC<ConfirmModalProps> = ({
  open,
  title,
  detail,
  confirmLabel = "Delete",
  busy = false,
  onCancel,
  onConfirm,
}) => {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) onCancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, busy, onCancel]);

  if (!open) return null;

  return (
    <div className="modal-overlay" onClick={() => !busy && onCancel()}>
      <div className="modal-card confirm-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <strong style={{ fontSize: 13, color: "var(--text-primary)" }}>{title}</strong>
          <button type="button" className="pill-btn sm" disabled={busy} onClick={onCancel}>
            ESC
          </button>
        </div>

        <p style={{ fontSize: 11, color: "var(--text-secondary)", margin: "0 0 16px", lineHeight: 1.55 }}>
          {detail}
        </p>

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
          <button type="button" className="pill-btn" disabled={busy} onClick={onCancel}>
            Cancel
          </button>
          <button type="button" className="pill-btn danger" disabled={busy} onClick={onConfirm}>
            {busy ? "Deleting…" : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};
