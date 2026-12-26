import React, { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { CustomThemeItem } from "../transport/types";
import {
  applyCustomThemePreview,
  hexToHsv,
  hsvToHex,
  normalizeHex,
} from "../utils/customThemes";

interface CustomThemeModalProps {
  initial?: CustomThemeItem | null;
  existingCount: number;
  anchorPos: { top: number; right: number };
  onSave: (theme: CustomThemeItem) => void;
  onDelete?: (id: string) => void;
  onCancel: () => void;
}

const SLOT_META: Array<{ label: string; hint: string }> = [
  { label: "Canvas", hint: "Main background" },
  { label: "Surface", hint: "Panels & cards" },
  { label: "Accent", hint: "Active & wires" },
  { label: "Signal", hint: "Pass & checks" },
];

const DEFAULT_SWATCHES: [string, string, string, string] = [
  "#0c1018",
  "#151c29",
  "#6366f1",
  "#22d3ee",
];

function randomHexPalette(): [string, string, string, string] {
  const baseHue = Math.floor(Math.random() * 360);
  const accentHue = (baseHue + 140 + Math.floor(Math.random() * 80)) % 360;
  const sigHue = (accentHue + 90 + Math.floor(Math.random() * 60)) % 360;
  return [
    hsvToHex(baseHue, 0.32, 0.08),
    hsvToHex(baseHue, 0.28, 0.14),
    hsvToHex(accentHue, 0.78, 0.94),
    hsvToHex(sigHue, 0.72, 0.86),
  ];
}

export const CustomThemeModal: React.FC<CustomThemeModalProps> = ({
  initial,
  existingCount,
  anchorPos,
  onSave,
  onDelete,
  onCancel,
}) => {
  const uid = useId().replace(/:/g, "");
  const [name, setName] = useState(
    initial?.name || `Custom ${existingCount + 1}`
  );
  const [swatches, setSwatches] = useState<[string, string, string, string]>(
    initial ? [...initial.swatches] as [string, string, string, string] : [...DEFAULT_SWATCHES]
  );
  const [activeSlot, setActiveSlot] = useState<number>(0);

  const initHsv = hexToHsv(swatches[0]);
  const [hue, setHue] = useState<number>(initHsv[0]);
  const [sat, setSat] = useState<number>(initHsv[1]);
  const [val, setVal] = useState<number>(initHsv[2]);
  const [hexDraft, setHexDraft] = useState<string>(swatches[0]);

  const svRef = useRef<SVGSVGElement | null>(null);
  const hueRef = useRef<SVGSVGElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);

  // Live preview the custom colors on the actual HUD
  useEffect(() => {
    applyCustomThemePreview(swatches);
  }, [swatches]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCancel();
    };
    const onDocDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (panelRef.current && !panelRef.current.contains(target)) {
        onCancel();
      }
    };
    window.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDocDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDocDown);
    };
  }, [onCancel]);

  const selectSlot = (idx: number) => {
    setActiveSlot(idx);
    const hex = swatches[idx];
    const [h, s, v] = hexToHsv(hex);
    setHue(h);
    setSat(s);
    setVal(v);
    setHexDraft(hex);
  };

  const commitSlotHsv = (h: number, s: number, v: number, slot = activeSlot) => {
    const clampedH = Math.max(0, Math.min(360, h));
    const clampedS = Math.max(0, Math.min(1, s));
    const clampedV = Math.max(0, Math.min(1, v));
    setHue(clampedH);
    setSat(clampedS);
    setVal(clampedV);
    const hex = hsvToHex(clampedH, clampedS, clampedV);
    setHexDraft(hex);
    setSwatches((prev) => {
      const next = [...prev] as [string, string, string, string];
      next[slot] = hex;
      return next;
    });
  };

  const updateSvFromPointer = (clientX: number, clientY: number) => {
    const el = svRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const s = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    const v = Math.max(0, Math.min(1, 1 - (clientY - rect.top) / rect.height));
    commitSlotHsv(hue, s, v);
  };

  const updateHueFromPointer = (clientX: number) => {
    const el = hueRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const h = Math.max(0, Math.min(359.9, ((clientX - rect.left) / rect.width) * 360));
    commitSlotHsv(h, sat, val);
  };

  const onSvPointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    updateSvFromPointer(e.clientX, e.clientY);
  };

  const onSvPointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    updateSvFromPointer(e.clientX, e.clientY);
  };

  const onHuePointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    updateHueFromPointer(e.clientX);
  };

  const onHuePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    updateHueFromPointer(e.clientX);
  };

  const handleHexInput = (raw: string) => {
    setHexDraft(raw);
    const clean = raw.trim().replace(/^#/, "");
    if (/^[0-9a-fA-F]{6}$/.test(clean)) {
      const hex = normalizeHex(raw);
      const [h, s, v] = hexToHsv(hex);
      setHue(h);
      setSat(s);
      setVal(v);
      setSwatches((prev) => {
        const next = [...prev] as [string, string, string, string];
        next[activeSlot] = hex;
        return next;
      });
    }
  };

  const handleRandomize = () => {
    const pal = randomHexPalette();
    setSwatches(pal);
    const [h, s, v] = hexToHsv(pal[activeSlot]);
    setHue(h);
    setSat(s);
    setVal(v);
    setHexDraft(pal[activeSlot]);
  };

  const handleSave = () => {
    const trimmed = name.trim() || `Custom ${existingCount + 1}`;
    const id = initial?.id || `custom-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
    onSave({
      id,
      name: trimmed.slice(0, 40),
      swatches: swatches.map((c) => normalizeHex(c)) as [string, string, string, string],
    });
  };

  const pureHueHex = hsvToHex(hue, 1, 1);
  const huePct = (hue / 360) * 100;

  return createPortal(
    <div
      ref={panelRef}
      className="ctm-floating"
      style={{
        top: Math.max(12, Math.min(anchorPos.top, window.innerHeight - 460)),
        right: Math.max(12, anchorPos.right),
      }}
      role="dialog"
      aria-label={initial ? "Edit custom appearance" : "Create custom appearance"}
    >
      <div className="ctm-card">
        <div className="ctm-header">
          <div>
            <div className="ctm-title">
              {initial ? "Edit Custom Appearance" : "New Custom Appearance"}
            </div>
            <div className="ctm-sub">
              Pick 4 colors anywhere in the SVG map · live preview active
            </div>
          </div>
          <button
            type="button"
            className="pill-btn sm"
            onClick={handleRandomize}
            title="Generate a random harmonious palette"
          >
            ↻ Random
          </button>
        </div>

        {/* Theme name */}
        <div className="ctm-field">
          <label className="ctm-label" htmlFor={`ctm-name-${uid}`}>
            THEME NAME
          </label>
          <input
            id={`ctm-name-${uid}`}
            type="text"
            className="ctm-input"
            value={name}
            maxLength={40}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Midnight Rose"
            autoFocus
          />
        </div>

        {/* 4 color slots */}
        <div className="ctm-slots">
          {SLOT_META.map((slot, i) => {
            const active = i === activeSlot;
            return (
              <button
                key={slot.label}
                type="button"
                className={`ctm-slot ${active ? "active" : ""}`}
                onClick={() => selectSlot(i)}
                title={`${slot.label}: ${slot.hint}`}
              >
                <span className="ctm-slot-swatch" style={{ background: swatches[i] }} />
                <span className="ctm-slot-meta">
                  <span className="ctm-slot-name">{slot.label}</span>
                  <span className="ctm-slot-hex">{swatches[i]}</span>
                </span>
              </button>
            );
          })}
        </div>

        {/* SVG 2D Saturation / Value Color Map */}
        <div className="ctm-picker-wrap">
          <div className="ctm-sv-stage">
            <svg
              ref={svRef}
              className="ctm-sv-svg"
              viewBox="0 0 280 150"
              preserveAspectRatio="none"
              onPointerDown={onSvPointerDown}
              onPointerMove={onSvPointerMove}
            >
              <defs>
                <linearGradient id={`sv-sat-${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#ffffff" />
                  <stop offset="100%" stopColor={pureHueHex} />
                </linearGradient>
                <linearGradient id={`sv-val-${uid}`} x1="0%" y1="0%" x2="0%" y2="100%">
                  <stop offset="0%" stopColor="#000000" stopOpacity="0" />
                  <stop offset="100%" stopColor="#000000" stopOpacity="1" />
                </linearGradient>
              </defs>
              <rect x="0" y="0" width="280" height="150" rx="4" fill={`url(#sv-sat-${uid})`} />
              <rect x="0" y="0" width="280" height="150" rx="4" fill={`url(#sv-val-${uid})`} />
            </svg>
            <div
              className="ctm-sv-thumb"
              style={{
                left: `${sat * 100}%`,
                top: `${(1 - val) * 100}%`,
                background: swatches[activeSlot],
              }}
            />
          </div>

          {/* SVG Hue Spectrum Bar */}
          <div className="ctm-hue-stage">
            <svg
              ref={hueRef}
              className="ctm-hue-svg"
              viewBox="0 0 280 16"
              preserveAspectRatio="none"
              onPointerDown={onHuePointerDown}
              onPointerMove={onHuePointerMove}
            >
              <defs>
                <linearGradient id={`hue-grad-${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#ff0000" />
                  <stop offset="16.6%" stopColor="#ffff00" />
                  <stop offset="33.3%" stopColor="#00ff00" />
                  <stop offset="50%" stopColor="#00ffff" />
                  <stop offset="66.6%" stopColor="#0000ff" />
                  <stop offset="83.3%" stopColor="#ff00ff" />
                  <stop offset="100%" stopColor="#ff0000" />
                </linearGradient>
              </defs>
              <rect x="0" y="1" width="280" height="14" rx="4" fill={`url(#hue-grad-${uid})`} />
            </svg>
            <div
              className="ctm-hue-thumb"
              style={{ left: `${huePct}%`, background: pureHueHex }}
            />
          </div>

          {/* Active slot hex readout */}
          <div className="ctm-hex-row">
            <span className="ctm-hex-label">
              {SLOT_META[activeSlot].label} ({SLOT_META[activeSlot].hint})
            </span>
            <div className="ctm-hex-input-wrap">
              <span
                className="ctm-hex-preview"
                style={{ background: swatches[activeSlot] }}
              />
              <input
                type="text"
                className="ctm-hex-input"
                value={hexDraft}
                maxLength={7}
                onChange={(e) => handleHexInput(e.target.value)}
                aria-label="Hex color value"
              />
            </div>
          </div>
        </div>

        <div className="ctm-footer">
          {initial && onDelete ? (
            <button
              type="button"
              className="pill-btn danger"
              onClick={() => onDelete(initial.id)}
            >
              Delete
            </button>
          ) : (
            <span className="ctm-sync-hint">Saved locally + data/preferences/</span>
          )}
          <div className="pill-row">
            <button type="button" className="pill-btn" onClick={onCancel}>
              Cancel
            </button>
            <button type="button" className="pill-btn active" onClick={handleSave}>
              {initial ? "Save Changes" : "Save Theme"}
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
};
