import type { Accepted, Entry, Failed, Feedback, Role } from "@/api/client";

export const roleName: Record<Role, string> = {
  owner: "Owner",
  engineer: "Engineer",
  reviewer: "Reviewer",
  viewer: "Viewer",
};

export const roleDoes: Record<Role, string> = {
  owner: "Does everything, and looks after members, repositories and data",
  engineer: "Starts runs, saves and watches stacks, asks for exceptions",
  reviewer: "Decides on exceptions, reads the audit log and the feedback",
  viewer: "Reads runs and stacks",
};

const calendar = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
export const day = (date: string) => calendar.format(new Date(date));

const role = (value: Entry["details"][string] | undefined) => roleName[value as Role] ?? String(value);
const kept = (days: Entry["details"][string] | undefined) =>
  days ? `${days} days` : "as long as the workspace exists";

const did: Record<string, (entry: Entry) => string> = {
  "workspace.opened": ({ subject }) => `opened the workspace ${subject}`,
  "workspace.renamed": ({ subject, details }) => `renamed ${details.before} to ${subject}`,
  "workspace.exported": () => "exported everything in the workspace",
  "workspace.keeps": ({ details }) => `set how long runs are kept: ${kept(details.days)}`,
  "workspace.emptied": () => "deleted everything in the workspace",
  "workspace.deleted": ({ subject }) => `deleted the workspace ${subject}`,
  "member.added": ({ subject, details }) => `added ${subject} as ${role(details.role)}`,
  "member.role": ({ subject, details }) =>
    details.before
      ? `changed ${subject} from ${role(details.before)} to ${role(details.role)}`
      : `became ${role(details.role)}, because ${details.because} names them`,
  "member.removed": ({ who, subject }) => (who === subject ? "left the workspace" : `removed ${subject}`),
  "run.shared": ({ subject }) => `made a link to run ${subject}`,
  "run.unshared": ({ subject }) => `ended the link to run ${subject}`,
  "run.downloaded": ({ subject, details }) => `downloaded ${details.file} of run ${subject}`,
  "run.deleted": ({ subject }) => `deleted run ${subject}`,
  "runs.expired": ({ subject, details }) =>
    `deleted ${subject}, because they were older than ${details.days} days`,
  "repository.connected": ({ subject }) => `connected ${subject}`,
  "repository.disconnected": ({ subject }) => `disconnected ${subject}`,
  "webhook.changed": ({ subject }) => `set the webhook to ${subject}`,
  "webhook.removed": () => "took the webhook away",
  "exception.asked": ({ subject, details }) =>
    `asked to accept a risk until ${day(String(details.expires))}: ${subject}, ${details.resource}`,
  "exception.approved": ({ subject, details }) => `approved an exception: ${subject}, ${details.resource}`,
  "exception.declined": ({ subject, details }) => `declined an exception: ${subject}, ${details.resource}`,
  "exception.ended": ({ subject, details }) => `ended an exception: ${subject}, ${details.resource}`,
};

export const auditLine = (entry: Entry) =>
  did[entry.action]?.(entry) ?? `${entry.action.replace(".", " ")} ${entry.subject}`;

export function waitingLine(exceptions: Accepted[]): string {
  const waiting = exceptions.filter((item) => item.phase === "waiting").length;
  if (!waiting) return "No exception waits for a decision";
  return waiting === 1 ? "1 exception waits for a decision" : `${waiting} exceptions wait for a decision`;
}

export function decidedLine({ phase, decided_by, ended_by, ended_at, expires, answer }: Accepted): string {
  const why = answer ? `: ${answer}` : "";
  if (phase === "declined") return `Declined by ${decided_by}${why}`;
  if (phase === "approved") return `Approved by ${decided_by}, until ${day(expires)}${why}`;
  if (phase === "waiting") return `Waits for a decision, until ${day(expires)}`;
  return ended_by && ended_at ? `Ended by ${ended_by} on ${day(ended_at)}` : `Ran out on ${day(expires)}`;
}

export const aboutWords: Record<Feedback["about"], string> = {
  code: "The code is wrong",
  check: "A check is wrong",
  missing: "Something is missing",
  unclear: "I do not understand something",
  other: "Something else",
};

export const workWords: Record<Failed["kind"], string> = {
  run: "A run",
  check: "Checking a saved stack again",
  watch: "A watch",
  message: "A message to the webhook",
  upkeep: "Upkeep",
};
