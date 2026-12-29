import type { Listed } from "@/api/client";

const count = (many: number, word: string) => `${many} ${word}${many === 1 ? "" : "s"}`;

export function standing({ states, missing, status, outcome }: Listed): string {
  const open = states.filter((state) => state === "open").length;
  if (status === "failed") return "Stopped, and can be continued";
  if (outcome === "closed") return `Closed, all ${states.length} hold`;
  if (outcome === "invalid") return "No plan, so nothing was checked";
  if (outcome === "open" || open || missing) {
    const left = [
      open && `${open} of ${count(states.length, "check")} open`,
      missing && `${count(missing, "part")} missing`,
    ];
    return `${left.filter(Boolean).join(", ")}${outcome ? "" : ", still working"}`;
  }
  if (status === "running") return "Still working";
  return status === "waiting" ? "Waiting for your answer" : "Outside what Pulli builds";
}

export const filters = { all: "All", closed: "Closed", open: "Open", unfinished: "Not finished" };
export type Filter = keyof typeof filters;
export const isFilter = (text: unknown): text is Filter => typeof text === "string" && text in filters;

export function searchFor(words: string, filter: Filter, before?: string): string {
  const search = new URLSearchParams();
  if (words) search.set("words", words);
  if (filter !== "all") search.set("found", filter);
  if (before) search.set("before", before);
  return search.toString();
}
