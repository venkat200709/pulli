import "server-only";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";
import type {
  Accepted,
  AuditPage,
  BenchmarkRun,
  Feedback,
  Health,
  Library,
  LiveView,
  Me,
  Recording,
  Result,
  RunEvent,
  RunList,
  StackView,
  Status,
  WatchEvent,
  Work,
  Workspace,
} from "./client";

const api = process.env.PULLI_API_URL ?? "http://127.0.0.1:8000";

async function signInFirst(): Promise<never> {
  if (!(await readMe()).sign_in) redirect("/recorded");
  redirect(`/sign-in?then=${encodeURIComponent((await headers()).get("x-path") ?? "/studio")}`);
}

async function read<T>(path: string): Promise<T | null> {
  const asked = await headers();
  const passed = asked.get("x-forwarded-for") ?? "";
  const response = await fetch(`${api}/api/${path}`, {
    cache: "no-store",
    headers: {
      cookie: asked.get("cookie") ?? "",
      "x-forwarded-for": `${passed}, ${passed.split(",").at(-1)}`,
    },
  });
  if (response.status === 401) await signInFirst();
  if (response.status === 403) redirect("/sign-in?problem=no-workspace");
  if (response.status === 404 || response.status === 422) return null;
  if (!response.ok) throw new Error(`The API answered ${response.status}`);
  return response.json();
}

async function must<T>(path: string): Promise<T> {
  const found = await read<T>(path);
  if (!found) throw new Error(`The API has no ${path}`);
  return found;
}

export const readMe = cache(() => must<Me>("me"));
export const readLibrary = () => read<Library>("library");
export const readResults = () => read<Result[]>("benchmarks");
export const readBenchmarkRun = (name: string, run: string) =>
  read<BenchmarkRun>(`benchmarks/${encodeURIComponent(name)}/${encodeURIComponent(run)}`);
export const readStatus = () => read<Status>("status");
export const readHealth = () => read<Health>("health");
export const readRuns = (search: string) => read<RunList>(`runs?${search}`);
export const readShared = (token: string) => read<RunEvent[]>(`shared/${encodeURIComponent(token)}/log`);
export const readRecorded = () => must<Recording[]>("recorded");
export const readRecording = (run: string) => read<RunEvent[]>(`recorded/${encodeURIComponent(run)}/log`);
export const readLog = (run: string) => read<RunEvent[]>(`runs/${encodeURIComponent(run)}/log`);
export const readLive = () => read<LiveView>("stacks");
export const readStack = (stack: string) => read<StackView>(`stacks/${encodeURIComponent(stack)}`);
export const readWatch = (watch: string) => read<WatchEvent[]>(`watches/${watch}/log`);
export const readWorkspace = () => must<Workspace>("workspace");
export const readExceptions = () => must<Accepted[]>("workspace/exceptions");
export const readAudit = () => must<AuditPage>("workspace/audit");
export const readFeedback = () => must<Feedback[]>("workspace/feedback");
export const readWork = () => must<Work>("workspace/work");

export async function tries(): Promise<void> {
  const me = await readMe();
  if (me.rights.includes("try")) return;
  if (!me.workspace) await signInFirst();
  redirect("/runs");
}
