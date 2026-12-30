import type { Dot, Judged, WatchEvent } from "@/api/client";
import type { Loss, Shown } from "@/run/view";

type Payload = WatchEvent["payload"];
type Of<T extends Payload["type"]> = Extract<Payload, { type: T }>;
export type Change = Of<"watch.changed">["changes"][number];
type Asked = Of<"watch.asked">;

export type WatchView = {
  seq: number;
  emulator: string;
  startedAt: string;
  parts: number;
  ready: string[];
  dots: Dot[];
  base: Judged | null;
  judged: Judged | null;
  unproven: string[];
  leftOut: Of<"watch.deployed">["left_out"];
  added: string[];
  changes: Change[];
  opened: string[];
  noticedAt: string | null;
  madePublic: { resource: string; at: string } | null;
  wishes: Asked[];
  refused: Of<"watch.refused"> | null;
  ended: { at: string; because: string; failed: boolean } | null;
};

export const fresh: WatchView = {
  seq: 0,
  emulator: "",
  startedAt: "",
  parts: 0,
  ready: [],
  dots: [],
  base: null,
  judged: null,
  unproven: [],
  leftOut: [],
  added: [],
  changes: [],
  opened: [],
  noticedAt: null,
  madePublic: null,
  wishes: [],
  refused: null,
  ended: null,
};

const quiet = { changes: [], opened: [], noticedAt: null, madePublic: null, refused: null };

function apply(view: WatchView, payload: Payload, at: string): WatchView {
  switch (payload.type) {
    case "watch.started":
      return { ...fresh, wishes: view.wishes, emulator: payload.emulator, startedAt: at };
    case "watch.deploying":
      return { ...view, parts: payload.parts, ready: [] };
    case "watch.part_ready":
      return { ...view, ready: [...view.ready, payload.resource] };
    case "watch.deployed": {
      const { dots, judged, unproven, left_out, added } = payload;
      return { ...view, dots, base: judged, judged, unproven, leftOut: left_out, added };
    }
    case "watch.asked":
      return { ...view, wishes: [...view.wishes, payload], refused: null };
    case "watch.bucket_opened":
      return { ...view, wishes: view.wishes.slice(1), madePublic: { resource: payload.resource, at } };
    case "watch.put_back":
      return { ...view, ...quiet, wishes: view.wishes.slice(1), judged: payload.judged };
    case "watch.changed":
      return payload.changes.length
        ? { ...view, changes: payload.changes, opened: payload.opened, judged: payload.judged, noticedAt: at }
        : { ...view, ...quiet, judged: payload.judged };
    case "watch.refused":
      return { ...view, wishes: view.wishes.slice(1), refused: payload };
    case "watch.ended":
      return { ...view, wishes: [], ended: { at, because: payload.because, failed: payload.failed } };
  }
}

export const next = (view: WatchView, event: WatchEvent): WatchView =>
  event.seq <= view.seq ? view : { ...apply(view, event.payload, event.at), seq: event.seq };

export const project = (events: WatchEvent[]): WatchView => events.reduce(next, fresh);

export function doing({ judged, parts, ready, emulator, wishes }: WatchView): string | null {
  const wish = wishes[0]?.wish;
  if (wish === "stop") return "Stopping";
  if (!judged) {
    if (!emulator) return "Starting the emulator";
    if (!parts) return "Planning the stack against the emulator";
    if (ready.length < parts) return `Deploying, ${ready.length} of ${parts} parts are ready`;
    return "Every part is ready. Checking what is there now";
  }
  if (wish === "make_public") return "Making the bucket public";
  if (wish === "put_back") return "Putting the approved code back";
  return null;
}

export const secondsBetween = (from: string, to: string) =>
  Math.max(0, Math.round((Date.parse(to) - Date.parse(from)) / 1000));

export function watchLine(dots: Shown[], missing: Loss[]): string {
  const count = (state: Shown["state"]) => dots.filter((dot) => dot.state === state).length;
  const [open, holds, unproven] = [count("open"), count("holds"), count("unproven")];
  if (!holds && !open) return `${dots.length} checks to watch`;
  if (open) return `${open} of ${dots.length} checks ${open === 1 ? "is" : "are"} open`;
  if (missing.length) return "The checks hold, but the stack lost a part of its job";
  return unproven ? `${holds} of ${dots.length} checks hold` : `All ${dots.length} checks hold`;
}

const pretty = (text: string): string[] => {
  try {
    return JSON.stringify(JSON.parse(text), null, 2).split("\n");
  } catch {
    return text.split("\n");
  }
};

export type Piece = { sign: "+" | "−"; at: number; text: string };

export function differing(before: string, after: string): Piece[] {
  const [old, now] = [pretty(before), pretty(after)];
  const least = Math.min(old.length, now.length);
  let top = 0;
  while (top < least && old[top] === now[top]) top++;
  let bottom = 0;
  while (bottom < least - top && old.at(-1 - bottom) === now.at(-1 - bottom)) bottom++;
  const middle = (sign: Piece["sign"], lines: string[]) =>
    lines.slice(top, lines.length - bottom).map((text, at) => ({ sign, at, text }));
  return [...middle("−", old), ...middle("+", now)];
}
