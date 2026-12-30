import type { Dot, Signal, Stack, StackEvent } from "@/api/client";

type Checked = Extract<StackEvent["payload"], { type: "stack.checked" }>;
export type Line = { seq: number; at: string; title: string; more: string[] };

const checks = (many: number) => (many === 1 ? "1 check" : `${many} checks`);
const sentence = (text: string) => `${text}.`;

export function standingOf({ states, missing, valid, closed }: Stack): string {
  if (!valid) return "Open, Terraform no longer accepts the code";
  if (closed) return states.length === 1 ? "Closed, its check holds" : `Closed, all ${states.length} hold`;
  const open = states.filter((state) => state === "open").length;
  const left = [open && `${open} of ${checks(states.length)} open`, missing && `${missing} missing`];
  return left.filter(Boolean).join(", ");
}

export function reasonOf({ last }: Stack): string | null {
  if (last.type === "stack.checking") return "Checking it again now";
  if (last.type === "stack.not_checked")
    return "The last check could not run. What was found before still stands";
  const broke = last.type === "stack.checked" && (last.opened.length > 0 || last.judged === null);
  return broke ? `Opened because ${lowered(last.because)}` : null;
}

const lowered = (because: string[]) =>
  because.map((text) => text.replace(/^(The|It|Somebody)\b/, (word) => word.toLowerCase())).join(", and ");

export const fromGate = ({ source }: Pick<Signal, "source">) => source.startsWith("gate:");

export function reachOf({ source, touches }: Pick<Signal, "source" | "touches">): string {
  if (fromGate({ source })) return "In a connected repository";
  if (!touches.length) return "No saved stack is affected";
  return `Touches ${touches.length === 1 ? "1 saved stack" : `${touches.length} saved stacks`}`;
}

export const nameOf = (dots: Dot[], id: string) => {
  const dot = dots.find((item) => item.id === id);
  return dot ? `${dot.title}, ${dot.resource}` : id.replace("@", ", ");
};

function result({ judged, dots, problems }: Checked): string {
  if (!judged) return problems[0]?.summary ?? "Terraform no longer accepts the code";
  const open = judged.dots.filter((dot) => dot.state === "open").length;
  return open
    ? `${open} of ${checks(dots.length)} open`
    : dots.length === 1
      ? "Its check holds"
      : `All ${dots.length} checks hold`;
}

function lineOf({ seq, at, payload }: StackEvent, known: Dot[]): Line | null {
  switch (payload.type) {
    case "stack.checked": {
      const dots = [...payload.dots, ...known];
      const named = (label: string, ids: string[]) => ids.map((id) => `${label}: ${nameOf(dots, id)}`);
      const more = [
        ...payload.because.map(sentence),
        ...named("Opened", payload.opened),
        ...named("Closed", payload.closed),
        ...named("New", payload.joined),
        ...named("No longer checked", payload.gone),
      ];
      return { seq, at, title: result(payload), more };
    }
    case "stack.not_checked":
      return {
        seq,
        at,
        title: "It could not be checked",
        more: [sentence(payload.message), payload.next_step],
      };
    case "stack.notified": {
      const title = payload.sent ? `Told ${payload.host}` : `Could not tell ${payload.host}`;
      return { seq, at, title, more: payload.sent ? [] : ["Pulli tried five times."] };
    }
    default:
      return null;
  }
}

export function historyOf(log: StackEvent[]): Line[] {
  const known = log.flatMap(({ payload }) => (payload.type === "stack.checked" ? payload.dots : []));
  return log.flatMap((event) => lineOf(event, known) ?? []).reverse();
}

export function lastChecked(log: StackEvent[]): Checked | undefined {
  return log.map(({ payload }) => payload).findLast((payload) => payload.type === "stack.checked");
}

const TOOLS: Record<string, string> = {
  terraform: "Terraform",
  "aws provider": "the AWS provider",
  checkov: "Checkov",
  conftest: "Conftest",
};

export const toolsOf = (tools: Record<string, string>) =>
  Object.entries(TOOLS)
    .filter(([name]) => tools[name])
    .map(([name, said]) => `${said} ${tools[name]}`)
    .join(", ");
