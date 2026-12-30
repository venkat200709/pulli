import type { components } from "./schema";

type Schemas = components["schemas"];
export type RunEvent = Schemas["Event"];
export type Payload = RunEvent["payload"];
export type Intent = Schemas["IntentSpec"];
export type Part = Intent["resources"][number];
export type Dot = Schemas["Dot"];
export type DotResult = Schemas["DotResult"];
export type Judged = Schemas["Judged"];
export type Problem = Schemas["Problem"];
export type Advice = Schemas["Advice"];
export type Recipe = Schemas["Recipe"];
export type Question = Schemas["Question"];
export type Outside = Schemas["Outside"];
export type NotAdded = Schemas["NotAdded"];
export type Given = Schemas["Given"];
export type Atlas = Schemas["Atlas"];
export type Place = Atlas["places"][number];
export type Listed = Schemas["Listed"];
export type RunList = Schemas["RunList"];
export type Recording = Schemas["Recording"];
export type Library = Schemas["LibraryView"];
export type Health = Schemas["Health"];
export type Refusal = Schemas["Refusal"];
export type Result = Schemas["Result"];
export type GroupNumbers = Schemas["GroupNumbers"];
export type ArmNumbers = Schemas["ArmNumbers"];
export type Brief = Schemas["Brief"];
export type BenchmarkRun = Schemas["BenchmarkRun"];
export type Turn = Schemas["Turn"];
export type LiveView = Schemas["LiveView"];
export type Stack = Schemas["Stack"];
export type StackView = Schemas["StackView"];
export type StackEvent = Schemas["StackEvent"];
export type Signal = Schemas["Signal"];
export type SourceState = Schemas["SourceState"];
export type WatchEvent = Schemas["WatchEvent"];
export type Wish = Schemas["Wish"];
export type Me = Schemas["Me"];
export type Role = Schemas["Member"]["role"];
export type Right = Me["rights"][number];
export type Workspace = Schemas["WorkspaceView"];
export type Member = Schemas["Member"];
export type Accepted = Schemas["Accepted"];
export type AuditPage = Schemas["AuditPage"];
export type Entry = Schemas["Entry"];
export type Feedback = Schemas["Said"];
export type Work = Schemas["Work"];
export type Failed = Schemas["Failed"];
export type Status = Schemas["Status"];

export const nobody: Me = {
  sign_in: false,
  login: null,
  name: null,
  person: null,
  workspace: null,
  workspace_name: null,
  role: null,
  rights: [],
  trial: null,
  workspaces: [],
};

export class Refused extends Error {
  constructor(readonly refusal: Refusal) {
    super(refusal.message);
  }
}

const unreachable: Refusal = {
  message: "Pulli is not answering",
  next_step: "Check that it is running, then try again.",
};
const signedOut: Refusal = {
  message: "You are signed out by now",
  next_step: "Sign in again in another tab, then send this once more.",
};

async function ask<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/${path}`, options).catch(() => null);
  const said = await response?.json().catch(() => null);
  if (response?.status === 401) throw new Refused(signedOut);
  if (!response?.ok) throw new Refused(said?.message ? said : unreachable);
  return said;
}

const change = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "content-type": "application/json" },
  body: JSON.stringify(body ?? {}),
});

export const read = <T>(path: string) => ask<T>(path);
export const tell = <T = unknown>(method: "POST" | "PUT" | "DELETE", path: string, body?: unknown) =>
  ask<T>(path, change(method, body));

export async function send(path: string, body?: unknown): Promise<string> {
  return (await ask<{ id: string }>(path, change("POST", body))).id;
}

export type Share = Schemas["Share"];
export const readShare = (run: string) => ask<Share>(`runs/${run}/share`);
export const startSharing = (run: string) => ask<Share>(`runs/${run}/share`, change("POST", {}));
export const stopSharing = (run: string) => ask<Share>(`runs/${run}/share`, change("DELETE", {}));

export type Kept = Schemas["Kept"];
export const readKept = (run: string) => ask<Kept>(`runs/${run}/stack`);
export const keepRun = (run: string) => ask<Kept>(`runs/${run}/stack`, change("POST", {}));
export const checkStack = (stack: string) => ask<Kept>(`stacks/${stack}/check`, change("POST", {}));
export const removeStack = (stack: string) => ask<Kept>(`stacks/${stack}`, change("DELETE", {}));
export const startWatch = async (stack: string) =>
  (await ask<Schemas["Started"]>(`stacks/${stack}/watch`, change("POST", {}))).watch;
export const askWatch = (watch: string, wish: Wish) =>
  ask<Schemas["Started"]>(`watches/${watch}/wish`, change("POST", wish));
