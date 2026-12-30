import type { RunEvent } from "@/api/client";
import { empty, next, type RunView } from "./view";

const LONGEST_WAIT = 900;
const SHORTEST = 5000;
const LONGEST = 40_000;

export type Track = { views: RunView[]; at: number[]; since: number[]; total: number; marks: Mark[] };
export type Mark = { at: number; round: number };

export function began(events: RunEvent[]): string {
  return (events.find(({ payload }) => payload.type === "stage.started") ?? events[0])?.at ?? "";
}

export function trackOf(id: string, events: RunEvent[]): Track {
  const views: RunView[] = [];
  const since: number[] = [];
  const waits: number[] = [];
  const started = Date.parse(began(events));
  let view = empty(id);
  let before = started;
  for (const event of events) {
    const now = Date.parse(event.at);
    view = next(view, event);
    views.push(view);
    since.push(Math.max(0, now - started));
    waits.push(Math.min(Math.max(0, now - before), LONGEST_WAIT));
    before = now;
  }
  const length = waits.reduce((sum, wait) => sum + wait, 0);
  const pace = Math.min(Math.max(length, SHORTEST), LONGEST) / (length || 1);
  let sum = 0;
  const at = waits.map((wait) => {
    sum += wait * pace;
    return sum;
  });
  const marks = events.flatMap(({ payload }, index) =>
    payload.type === "code.checked" ? [{ at: at[index] ?? 0, round: payload.round }] : [],
  );
  return { views, at, since, total: sum, marks };
}

export function indexAt({ at }: Track, time: number): number {
  let [low, high] = [0, at.length - 1];
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if ((at[middle] ?? 0) <= time) low = middle;
    else high = middle - 1;
  }
  return low;
}

export function spent(milliseconds: number): string {
  const seconds = Math.round(milliseconds / 1000);
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes} min ${seconds % 60} s` : `${seconds} s`;
}
