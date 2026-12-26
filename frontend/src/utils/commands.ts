import type { EffortLevel } from "../transport/types";

export type ParsedCommand =
  | { kind: "run"; model?: string; effort?: EffortLevel }
  | { kind: "cancel" }
  | { kind: "model"; model: string }
  | { kind: "effort"; effort: EffortLevel }
  | { kind: "replay"; target: string }
  | { kind: "live" }
  | { kind: "speed"; speed: "0.5" | "1" | "2" | "4" | "fit45" }
  | { kind: "help" }
  | { kind: "error"; message: string };

export function parseCommand(raw: string): ParsedCommand {
  const trimmed = raw.trim();
  if (!trimmed) return { kind: "error", message: "Empty command. Try /help" };
  const parts = trimmed.split(/\s+/);
  const cmd = parts[0].toLowerCase();

  if (cmd === "/help") return { kind: "help" };
  if (cmd === "/live") return { kind: "live" };
  if (cmd === "/cancel") return { kind: "cancel" };

  if (cmd === "/run") {
    let model: string | undefined;
    let effort: EffortLevel | undefined;
    for (const arg of parts.slice(1)) {
      if (arg.startsWith("model=")) model = arg.slice(6);
      else if (arg.startsWith("effort=")) {
        const eff = arg.slice(7);
        if (eff === "low" || eff === "medium" || eff === "high" || eff === "max") effort = eff;
        else return { kind: "error", message: `Invalid effort: ${eff}` };
      }
    }
    return { kind: "run", model, effort };
  }

  if (cmd === "/model") {
    if (!parts[1]) return { kind: "error", message: "Usage: /model <model_id>" };
    return { kind: "model", model: parts[1] };
  }

  if (cmd === "/effort") {
    const eff = parts[1];
    if (eff === "low" || eff === "medium" || eff === "high" || eff === "max") return { kind: "effort", effort: eff };
    return { kind: "error", message: "Usage: /effort low|medium|high|max" };
  }

  if (cmd === "/replay") {
    if (!parts[1]) return { kind: "error", message: "Usage: /replay <run_id_or_slug>" };
    return { kind: "replay", target: parts[1] };
  }

  if (cmd === "/speed") {
    const sp = parts[1]?.toLowerCase();
    if (sp === "0.5" || sp === "1" || sp === "2" || sp === "4" || sp === "fit45") {
      return { kind: "speed", speed: sp };
    }
    return { kind: "error", message: "Usage: /speed 0.5|1|2|4|fit45" };
  }

  return { kind: "error", message: `Unknown command: ${cmd}. Try /help` };
}
