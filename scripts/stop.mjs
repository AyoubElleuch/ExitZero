#!/usr/bin/env node
/**
 * Cross-OS stop helper (`npm run stop`): stops backend recorded in runs/.exitzero.pid.
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const PID_FILE = path.join(ROOT, "runs", ".exitzero.pid");

if (!fs.existsSync(PID_FILE)) {
  console.log("[ExitZero] No running PID file found.");
  process.exit(0);
}

const pid = fs.readFileSync(PID_FILE, "utf-8").trim();
if (pid) {
  if (process.platform === "win32") {
    spawnSync("taskkill", ["/PID", pid, "/T", "/F"], { stdio: "inherit" });
  } else {
    try {
      process.kill(Number(pid), "SIGTERM");
    } catch {
      // already exited
    }
  }
}
try {
  fs.unlinkSync(PID_FILE);
} catch {
  // ignore
}
console.log(`[ExitZero] Stopped PID ${pid}.`);
