import "server-only";
import type { Health, Library, RunEvent } from "./client";

const api = process.env.PULLI_API_URL ?? "http://127.0.0.1:8000";

async function read<T>(path: string): Promise<T | null> {
  const response = await fetch(`${api}/api/${path}`, { cache: "no-store" });
  if (response.status === 404 || response.status === 422) return null;
  if (!response.ok) throw new Error(`The API answered ${response.status}`);
  return response.json();
}

export const readLibrary = () => read<Library>("library");
export const readHealth = () => read<Health>("health");
export const readLog = (run: string) => read<RunEvent[]>(`runs/${encodeURIComponent(run)}/log`);
