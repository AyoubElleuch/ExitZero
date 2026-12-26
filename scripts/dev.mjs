#!/usr/bin/env node
/**
 * Cross-OS dev orchestrator (`npm run dev`): starts Uvicorn (--reload, ENV=development) + Vite HMR on :5173.
 */
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");

function findPython() {
  const candidates = process.platform === "win32"
    ? [
        path.join(ROOT, ".venv", "Scripts", "python.exe"),
        process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, "Microsoft", "WindowsApps", "python.exe") : "",
        "python",
      ]
    : [path.join(ROOT, ".venv", "bin", "python"), "python3", "python"];

  for (const exe of candidates) {
    if (!exe) continue;
    if ((exe.includes(path.sep) || exe.includes("/")) && !fs.existsSync(exe)) continue;
    if (spawnSync(exe, ["-c", "import fastapi, uvicorn"], { stdio: "ignore", timeout: 5000 }).status === 0) {
      return exe;
    }
  }
  console.error("ERROR: Python with fastapi/uvicorn not found.");
  process.exit(1);
}

const py = findPython();
const backend = spawn(
  py,
  ["-m", "uvicorn", "backend.server:app", "--host", "127.0.0.1", "--port", "8741", "--reload"],
  { cwd: ROOT, stdio: "inherit", env: { ...process.env, ENV: "development" } }
);
const frontend = spawn("npm", ["--prefix", "frontend", "run", "dev"], {
  cwd: ROOT,
  stdio: "inherit",
  shell: process.platform === "win32",
});

const shutdown = () => {
  backend.kill();
  frontend.kill();
  process.exit(0);
};
process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
