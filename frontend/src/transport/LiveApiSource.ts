import type { RunEnvelope } from "../state/types";
import type {
  AppConfig,
  BenchData,
  CatalogModelItem,
  LiveDataSource,
  LiveStreamCallbacks,
  OverviewInspector,
  ProvidersStatus,
  RunListItem,
  StartRunPayload,
  TaskInspector,
  UserPreferencesData,
} from "./types";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = await resp.json();
      detail = typeof body?.detail === "string" ? body.detail : JSON.stringify(body?.detail ?? body);
    } catch {
      // ignore non-JSON body
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export class LiveApiSource implements LiveDataSource {
  readonly mode = "live" as const;

  async getHealth() {
    return fetchJson<{ ok: boolean; python_version: string; platform: string; active_run_id: string | null }>(
      "/api/health"
    );
  }

  async getConfig(): Promise<AppConfig> {
    return fetchJson<AppConfig>("/api/config");
  }

  async getModelsCatalog(refresh = false): Promise<CatalogModelItem[]> {
    const res = await fetchJson<{ count: number; models: CatalogModelItem[] }>(
      `/api/models/catalog${refresh ? "?refresh=true" : ""}`
    );
    return res.models;
  }

  async getUserPreferences(): Promise<UserPreferencesData> {
    return fetchJson<UserPreferencesData>("/api/user-data/preferences");
  }

  async saveUserPreferences(patch: Record<string, unknown>): Promise<UserPreferencesData> {
    return fetchJson<UserPreferencesData>("/api/user-data/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
  }

  async resetUserPreferences(): Promise<{ reset: boolean }> {
    return fetchJson<{ reset: boolean }>("/api/user-data/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
  }

  async saveReportToDisk(runId: string, markdown: string): Promise<{ saved: boolean; path: string }> {
    return fetchJson<{ saved: boolean; path: string }>("/api/user-data/reports", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ run_id: runId, markdown }),
    });
  }

  async getProvidersStatus(force = false): Promise<ProvidersStatus> {
    if (force) {
      return fetchJson<ProvidersStatus>("/api/providers/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
    }
    return fetchJson<ProvidersStatus>("/api/providers/status");
  }

  async listRuns(): Promise<RunListItem[]> {
    const res = await fetchJson<{ runs: RunListItem[] }>("/api/runs?limit=50");
    return res.runs;
  }

  async deleteRun(runId: string): Promise<{ deleted: boolean; run_id: string }> {
    return fetchJson<{ deleted: boolean; run_id: string }>(`/api/runs/${encodeURIComponent(runId)}`, {
      method: "DELETE",
    });
  }

  async getBench(packId = "core-72"): Promise<BenchData> {
    return fetchJson<BenchData>(`/api/bench?pack_id=${encodeURIComponent(packId)}`);
  }

  async getRunEvents(runId: string, afterSeq = 0) {
    return fetchJson<{ events: RunEnvelope[]; last_seq: number; terminal: boolean }>(
      `/api/runs/${encodeURIComponent(runId)}/events?after_seq=${afterSeq}`
    );
  }

  async getOverviewInspector(runId: string): Promise<OverviewInspector> {
    return fetchJson<OverviewInspector>(`/api/runs/${encodeURIComponent(runId)}/inspector/overview`);
  }

  async getTaskInspector(runId: string, taskId: string): Promise<TaskInspector> {
    return fetchJson<TaskInspector>(
      `/api/runs/${encodeURIComponent(runId)}/inspector/tasks/${encodeURIComponent(taskId)}`
    );
  }

  getEventsDownloadUrl(runId: string): string {
    return `/api/runs/${encodeURIComponent(runId)}/events.jsonl`;
  }

  async startRun(payload: StartRunPayload) {
    return fetchJson<{ run_id: string; ws_path: string }>("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  }

  async cancelRun(runId: string) {
    return fetchJson<{ cancelled: boolean; run_id: string }>(`/api/runs/${encodeURIComponent(runId)}/cancel`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
  }

  subscribeRun(runId: string, initialAfterSeq: number, cb: LiveStreamCallbacks): () => void {
    let closed = false;
    let ws: WebSocket | null = null;
    let lastSeq = initialAfterSeq;
    let retryIdx = 0;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    const backoffs = [250, 500, 1000, 2000, 5000];

    const clearTimers = () => {
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      if (pingTimer !== null) {
        window.clearInterval(pingTimer);
        pingTimer = null;
      }
    };

    const connect = () => {
      if (closed) return;
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${proto}//${window.location.host}/ws/runs/${encodeURIComponent(runId)}?after_seq=${lastSeq}`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (closed) return;
        retryIdx = 0;
        cb.onConnected();
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ control: "ping" }));
          }
        }, 20000);
      };

      ws.onmessage = (evt) => {
        if (closed) return;
        try {
          const msg = JSON.parse(evt.data);
          if (msg && typeof msg === "object" && "control" in msg) {
            if (msg.control === "ping" && ws && ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ control: "pong" }));
            } else if (msg.control === "end") {
              closed = true;
              clearTimers();
              cb.onTerminal(String(msg.status || "completed"));
            }
            return;
          }
          const env = msg as RunEnvelope;
          if (env.seq > lastSeq) {
            lastSeq = env.seq;
          }
          cb.onEvent(env);
        } catch {
          // ignore malformed frame
        }
      };

      ws.onclose = async (ev) => {
        clearTimers();
        if (closed) return;
        if (ev.code === 4000) {
          closed = true;
          try {
            const res = await this.getRunEvents(runId, lastSeq);
            for (const e of res.events) {
              if (e.seq > lastSeq) {
                lastSeq = e.seq;
              }
              cb.onEvent(e);
            }
          } catch {
            // ignore backfill error on terminal close
          }
          cb.onTerminal("completed");
          return;
        }
        cb.onDisconnected();
        // Backfill via REST before reconnecting
        const delay = backoffs[Math.min(retryIdx, backoffs.length - 1)];
        retryIdx += 1;
        reconnectTimer = window.setTimeout(async () => {
          if (closed) return;
          try {
            const res = await this.getRunEvents(runId, lastSeq);
            for (const e of res.events) {
              if (e.seq > lastSeq) {
                lastSeq = e.seq;
              }
              cb.onEvent(e);
            }
            if (res.terminal) {
              closed = true;
              cb.onTerminal("completed");
              return;
            }
          } catch {
            // retry again on next backoff
          }
          connect();
        }, delay);
      };
    };

    connect();

    return () => {
      closed = true;
      clearTimers();
      if (ws) {
        try {
          ws.close();
        } catch {
          // ignore
        }
        ws = null;
      }
    };
  }
}
