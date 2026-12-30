import "server-only";
import type {
  BenchmarkRun,
  Health,
  Library,
  LiveView,
  Result,
  RunEvent,
  RunList,
  StackView,
  WatchEvent,
} from "./client";

const api = process.env.PULLI_API_URL ?? "http://127.0.0.1:8000";

async function read<T>(path: string): Promise<T | null> {
  const response = await fetch(`${api}/api/${path}`, { cache: "no-store" });
  if (response.status === 404 || response.status === 422) return null;
  if (!response.ok) throw new Error(`The API answered ${response.status}`);
  return response.json();
}

export const readLibrary = () => read<Library>("library");
export const readResults = () => read<Result[]>("benchmarks");
export const readBenchmarkRun = (name: string, run: string) =>
  read<BenchmarkRun>(`benchmarks/${encodeURIComponent(name)}/${encodeURIComponent(run)}`);
export const readHealth = () => read<Health>("health");
export const readRuns = (search: string) => read<RunList>(`runs?${search}`);
export const readShared = (token: string) => read<RunEvent[]>(`shared/${encodeURIComponent(token)}/log`);
export const readLog = (run: string) => read<RunEvent[]>(`runs/${encodeURIComponent(run)}/log`);
export const readLive = () => read<LiveView>("stacks");
export const readStack = (stack: string) => read<StackView>(`stacks/${encodeURIComponent(stack)}`);
export const readWatch = (watch: string) => read<WatchEvent[]>(`watches/${watch}/log`);
