import type { RunEnvelope } from "../state/types";
import type {
  AppConfig,
  BenchData,
  DataSource,
  OverviewInspector,
  ProvidersStatus,
  RunListItem,
  TaskInspector,
} from "./types";

async function fetchStaticJson<T>(url: string): Promise<T> {
  const resp = await fetch(url);
  if (!resp.ok) throw new Error(`Static asset missing (${resp.status}): ${url}`);
  return (await resp.json()) as T;
}

export class StaticFileSource implements DataSource {
  readonly mode = "static-replay" as const;
  private slugByRunId = new Map<string, string>();
  private taskCache = new Map<string, TaskInspector>();
  private eventsCache = new Map<string, RunEnvelope[]>();

  private resolveSlug(runIdOrSlug: string): string {
    return this.slugByRunId.get(runIdOrSlug) || runIdOrSlug;
  }

  async getConfig(): Promise<AppConfig> {
    return fetchStaticJson<AppConfig>("/replays/site-config.json");
  }

  async getProvidersStatus(): Promise<ProvidersStatus> {
    return {
      checked_at: new Date().toISOString(),
      surfaces: [
        {
          id: "static_bundle",
          label: "static replay",
          status: "ok",
          detail: "zero-backend browser playback",
          latency_ms: 0,
        },
        {
          id: "ws_stream",
          label: "ws stream",
          status: "no_key",
          detail: "disabled in static build (0 WS)",
          latency_ms: null,
        },
      ],
    };
  }

  async listRuns(): Promise<RunListItem[]> {
    const idx = await fetchStaticJson<{ replays: RunListItem[] }>("/replays/index.json");
    for (const r of idx.replays) {
      if (r.slug) {
        this.slugByRunId.set(r.run_id, r.slug);
        this.slugByRunId.set(r.slug, r.slug);
      }
    }
    return idx.replays;
  }

  async getBench(_packId?: string): Promise<BenchData> {
    return fetchStaticJson<BenchData>("/replays/bench.json");
  }

  async getRunEvents(runIdOrSlug: string, afterSeq = 0) {
    const slug = this.resolveSlug(runIdOrSlug);
    let all = this.eventsCache.get(slug);
    if (!all) {
      const resp = await fetch(`/replays/${encodeURIComponent(slug)}/events.jsonl`);
      if (!resp.ok) throw new Error(`Missing events.jsonl for ${slug}`);
      const text = await resp.text();
      all = text
        .split(/\r?\n/)
        .filter((l) => l.trim().length > 0)
        .map((l) => JSON.parse(l) as RunEnvelope);
      this.eventsCache.set(slug, all);
    }
    const filtered = afterSeq > 0 ? all.filter((e) => e.seq > afterSeq) : all;
    const lastSeq = all.length > 0 ? all[all.length - 1].seq : 0;
    return { events: filtered, last_seq: lastSeq, terminal: true };
  }

  async getOverviewInspector(runIdOrSlug: string): Promise<OverviewInspector> {
    const slug = this.resolveSlug(runIdOrSlug);
    return fetchStaticJson<OverviewInspector>(`/replays/${encodeURIComponent(slug)}/overview.json`);
  }

  async getTaskInspector(runIdOrSlug: string, taskId: string): Promise<TaskInspector> {
    const slug = this.resolveSlug(runIdOrSlug);
    const key = `${slug}::${taskId}`;
    const cached = this.taskCache.get(key);
    if (cached) return cached;
    const data = await fetchStaticJson<TaskInspector>(
      `/replays/${encodeURIComponent(slug)}/tasks/${encodeURIComponent(taskId)}.json`
    );
    this.taskCache.set(key, data);
    return data;
  }

  getEventsDownloadUrl(runIdOrSlug: string): string {
    const slug = this.resolveSlug(runIdOrSlug);
    return `/replays/${encodeURIComponent(slug)}/events.jsonl`;
  }
}
