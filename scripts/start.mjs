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

  for (const exe of candidates) {
    if ((exe.includes(path.sep) || exe.includes("/")) && !fs.existsSync(exe)) continue;
    const chk = spawnSync(exe, ["-c", "import fastapi, uvicorn, pydantic_settings"], {
      stdio: "ignore",
      timeout: 5000,
    });
    if (chk.status === 0) return exe;
  }
  console.error("ERROR: Could not find a Python 3.10+ interpreter with fastapi/uvicorn installed.");
  console.error("Run: pip install -r requirements.txt");
  process.exit(1);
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

async function waitForHealth(timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const r = await fetch(`${URL}/api/health`);
      if (r.ok) return true;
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
