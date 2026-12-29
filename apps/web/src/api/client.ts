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
export type Question = Schemas["Question"];
export type Outside = Schemas["Outside"];
export type Library = Schemas["LibraryView"];
export type Health = Schemas["Health"];
export type Refusal = Schemas["Refusal"];

export class Refused extends Error {
  constructor(readonly refusal: Refusal) {
    super(refusal.message);
  }
}

const unreachable: Refusal = {
  message: "Pulli is not answering",
  next_step: "Check that it is running, then try again.",
};

export async function send(path: string, body?: unknown): Promise<string> {
  const response = await fetch(`/api/${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body ?? {}),
  }).catch(() => null);
  const said = await response?.json().catch(() => null);
  if (!response?.ok) throw new Refused(said?.message ? said : unreachable);
  return said.id;
}
