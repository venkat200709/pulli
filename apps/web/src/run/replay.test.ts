import { describe, expect, test } from "vitest";
import type { RunEvent } from "@/api/client";
import { indexAt, spent, trackOf } from "./replay";

const event = (seq: number, second: number, payload: unknown) =>
  ({ run: "r", seq, at: new Date(Date.UTC(2026, 0, 1) + second * 1000).toISOString(), payload }) as RunEvent;

const log = [
  event(1, 0, { type: "run.created", request: "A bucket for logs", benchmark: "cis" }),
  event(2, 1, { type: "code.started", round: 0 }),
  event(3, 400, { type: "code.delta", round: 0, text: "one\n" }),
  event(4, 400.1, { type: "code.written", round: 0, code: "one\n", use: { digest: "sha256:1" } }),
  event(5, 420, { type: "code.checked", round: 0, judged: null, advice: [], newcomer_results: [] }),
  event(6, 421, { type: "run.finished", outcome: "closed" }),
];

describe("a replay", () => {
  const track = trackOf("r", log);

  test("shows every recorded state in order and never moves backwards", () => {
    expect(track.views.map((view) => view.seq)).toEqual([1, 2, 3, 4, 5, 6]);
    expect([...track.at].sort((one, other) => one - other)).toEqual(track.at);
    expect(track.views.at(-1)?.outcome).toBe("closed");
  });

  test("shortens long waits but tells the real time", () => {
    expect(track.total).toBeLessThanOrEqual(40_000);
    expect(track.total).toBeGreaterThanOrEqual(5000);
    expect(track.since.at(-1)).toBe(421_000);
    expect(spent(track.since.at(-1) ?? 0)).toBe("7 min 1 s");
  });

  test("leaves the time out that the run waited for a worker", () => {
    const [created, ...rest] = log;
    if (!created) throw new Error("no log");
    const later = [created, event(1.5, 300, { type: "stage.started", stage: "understand", round: 0 })];
    const waited = trackOf("r", [...later, ...rest.slice(1)]);
    expect(waited.since.at(0)).toBe(0);
    expect(spent(waited.since.at(-1) ?? 0)).toBe("2 min 1 s");
  });

  test("finds the state for any moment", () => {
    expect(indexAt(track, 0)).toBe(0);
    expect(indexAt(track, track.total)).toBe(5);
    track.at.forEach((at, index) => {
      expect(track.at[indexAt(track, at)]).toBe(track.at[index]);
    });
  });

  test("marks when each round was checked", () => {
    expect(track.marks).toEqual([{ at: track.at[4], round: 0 }]);
  });
});
