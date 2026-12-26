#!/usr/bin/env node
/**
 * Cross-OS single-command launcher for ExitZero (`npm start`).
 * - Auto-detects Python with fastapi/uvicorn across Windows, macOS, and Linux.
 * - Builds frontend/dist if missing.
 * - Starts Uvicorn on 127.0.0.1:8741, polls /api/health, and opens chromeless --app= window.
 */
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const PORT = process.env.PORT || "8741";
const URL = `http://127.0.0.1:${PORT}`;
const PID_FILE = path.join(ROOT, "runs", ".exitzero.pid");

function findPython() {
  const candidates = [];
  if (process.env.PYTHON) candidates.push(process.env.PYTHON);
  if (process.platform === "win32") {
    candidates.push(path.join(ROOT, ".venv", "Scripts", "python.exe"));
    if (process.env.LOCALAPPDATA) {
      candidates.push(path.join(process.env.LOCALAPPDATA, "Microsoft", "WindowsApps", "python.exe"));
    }
    candidates.push("python");
  } else {
    candidates.push(path.join(ROOT, ".venv", "bin", "python"));
    candidates.push("python3", "python");
  }

  const tried = [];
  for (const exe of candidates) {
    if (!exe) continue;
    const chk = spawnSync(
      exe,
      ["-c", "import sys; assert sys.version_info >= (3, 10); import fastapi, uvicorn, pydantic_settings, httpx, pytest"],
      { stdio: "ignore", timeout: 10000 }
    );
    if (chk.status === 0) return exe;
    tried.push(`  - ${exe}: ${chk.error ? "not found" : "missing packages or Python < 3.10"}`);
  }
  const venvPy = process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python";
  console.error("\n[ExitZero] ERROR: No usable Python found.");
  console.error("Need Python 3.10+ with the packages in requirements.txt. Tried:");
  console.error(tried.join("\n") || "  (no candidates)");
  console.error("\nFix (recommended, creates a project-local venv that npm start picks up automatically):");
  console.error(`  python -m venv .venv`);
  console.error(`  ${venvPy} -m pip install -r requirements.txt`);
  console.error("Or point to a specific interpreter: set PYTHON=<path-to-python> and re-run npm start.\n");
  process.exit(1);
}

function ensureFrontendDeps() {
  const nm = path.join(ROOT, "frontend", "node_modules");
  if (fs.existsSync(nm)) return;
  console.log("[ExitZero] Installing frontend dependencies (first run only)...");
  const hasLock = fs.existsSync(path.join(ROOT, "frontend", "package-lock.json"));
  const r = spawnSync("npm", ["--prefix", "frontend", hasLock ? "ci" : "install"], {
    cwd: ROOT,
    stdio: "inherit",
    shell: process.platform === "win32",
  });
  if (r.status !== 0) {
    console.error("[ExitZero] ERROR: frontend install failed. Try: npm --prefix frontend install");
    process.exit(r.status || 1);
  }
}

function warnIfNoEnv() {
  if (!fs.existsSync(path.join(ROOT, ".env"))) {
    console.log("[ExitZero] No .env found - recorded replays work, but live runs need an API key.");
    console.log("           Copy .env.example to .env, or add keys later in the HUD settings.");
  }
}

function findChromelessBrowser() {
  if (process.platform === "win32") {
    const winPaths = [
      "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
      "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
      "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
      "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    ];
    for (const p of winPaths) if (fs.existsSync(p)) return p;
  } else if (process.platform === "darwin") {
    const macPaths = [
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
      "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ];
    for (const p of macPaths) if (fs.existsSync(p)) return p;
  } else {
    for (const bin of ["google-chrome", "chromium", "chromium-browser", "microsoft-edge"]) {
      const res = spawnSync("which", [bin], { encoding: "utf-8" });
      if (res.status === 0 && res.stdout.trim()) return res.stdout.trim();
    }
  }
  return null;
}

async function portInUseByOther() {
  try {
    const r = await fetch(`${URL}/api/health`);
    const j = await r.json().catch(() => ({}));
    return j.app !== "exitzero";
  } catch {
    return false;
  }
}

async function waitForHealth(timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const r = await fetch(`${URL}/api/health`);
      if (r.ok && (await r.json().catch(() => ({}))).app === "exitzero") return true;
    } catch {
      // retry
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  return false;
}

function openUi() {
  const browser = findChromelessBrowser();
  if (browser) {
    const profileDir = path.join(os.tmpdir(), "exitzero-app-profile");
    const args = [
      `--user-data-dir=${profileDir}`,
      "--no-first-run",
      "--no-default-browser-check",
      `--app=${URL}`,
      "--window-size=1600,900",
      "--window-position=60,30",
    ];
    const child = spawn(browser, args, { detached: true, stdio: "ignore" });
    child.unref();
    console.log(`[ExitZero] Opened chromeless HUD via ${path.basename(browser)} at ${URL}`);
    return;
  }
  // Fallback to OS default browser
  if (process.platform === "win32") {
    spawn("cmd", ["/c", "start", "", URL], { detached: true, stdio: "ignore" }).unref();
  } else if (process.platform === "darwin") {
    spawn("open", [URL], { detached: true, stdio: "ignore" }).unref();
  } else {
    spawn("xdg-open", [URL], { detached: true, stdio: "ignore" }).unref();
  }
  console.log(`[ExitZero] Opened HUD in default browser at ${URL}`);
}

async function main() {
  const distIndex = path.join(ROOT, "frontend", "dist", "index.html");
  if (!fs.existsSync(distIndex)) {
    ensureFrontendDeps();
    console.log("[ExitZero] Building frontend/dist...");
    const b = spawnSync("npm", ["--prefix", "frontend", "run", "build"], {
      cwd: ROOT,
      stdio: "inherit",
      shell: process.platform === "win32",
    });
    if (b.status !== 0) process.exit(b.status || 1);
  }

  // If already running, just open UI
  if (await waitForHealth(600)) {
    console.log(`[ExitZero] Backend already running at ${URL}`);
    openUi();
    return;
  }
  if (await portInUseByOther()) {
    console.error(`[ExitZero] ERROR: Port ${PORT} is used by another program. Free it or run with PORT=<other> npm start.`);
    process.exit(1);
  }

  warnIfNoEnv();
  const py = findPython();
  fs.mkdirSync(path.join(ROOT, "runs"), { recursive: true });
  console.log(`[ExitZero] Starting FastAPI backend on ${URL} using ${py}`);
  const server = spawn(
    py,
    ["-m", "uvicorn", "backend.server:app", "--host", "127.0.0.1", "--port", PORT],
    {
      cwd: ROOT,
      stdio: "inherit",
      env: { ...process.env, ENV: "production" },
    }
  );
  fs.writeFileSync(PID_FILE, String(server.pid), "utf-8");

  const healthy = await waitForHealth(15000);
  if (!healthy) {
    console.error("[ExitZero] Backend did not become healthy within 15s.");
    server.kill();
    process.exit(1);
  }

  openUi();

  const cleanup = () => {
    try {
      if (fs.existsSync(PID_FILE)) fs.unlinkSync(PID_FILE);
    } catch {
      // ignore
    }
    server.kill();
    process.exit(0);
  };
  process.on("SIGINT", cleanup);
  process.on("SIGTERM", cleanup);
  server.on("exit", (code) => {
    try {
      if (fs.existsSync(PID_FILE)) fs.unlinkSync(PID_FILE);
    } catch {
      // ignore
    }
    process.exit(code ?? 0);
  });
}

main();
