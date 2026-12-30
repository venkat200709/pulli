import { readdirSync, readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import type { RunEvent } from "@/api/client";
import { filmOf } from "./film";

const home = new URL("../../../../demo/", import.meta.url);
const runs = readdirSync(home, { withFileTypes: true }).flatMap((item) =>
  item.isDirectory() ? [item.name] : [],
);
const logOf = (run: string): RunEvent[] =>
  readFileSync(new URL(`${run}/events.jsonl`, home), "utf8")
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));

describe.each(runs)("the film of recorded run %s", (run) => {
  const film = filmOf(run, logOf(run));
  if (!film) throw new Error("This run has no film");

  test("takes less than half a minute and never moves backwards", () => {
    const at = film.beats.map((beat) => beat.at);
    expect(at).toEqual([...new Set(at)].sort((one, other) => one - other));
    expect(film.total).toBe(at.at(-1));
    expect(film.total).toBeGreaterThan(5000);
    expect(film.total).toBeLessThan(30_000);
    expect(film.seconds).toBeGreaterThan(film.total / 1000);
  });

  test("ends with what the run ended with", () => {
    const log = logOf(run);
    const last = film.beats.at(-1);
    const checked = log.findLast(({ payload }) => payload.type === "code.checked")?.payload;
    const finished = log.at(-1)?.payload;
    expect(checked?.type === "code.checked" && finished?.type === "run.finished").toBe(true);
    if (finished?.type !== "run.finished") return;
    expect(last?.states.every((state) => state === "holds")).toBe(finished.outcome === "closed");
    expect(last?.shown).toBe(film.scenes.at(last?.scene ?? 0)?.code.length);
    expect(last?.works).toBe(false);
  });

  test("never waits long for the next sign of life", () => {
    const at = film.beats.map((beat) => beat.at);
    expect(Math.max(...at.slice(1).map((next, index) => next - (at[index] ?? 0)))).toBeLessThan(2000);
  });

  test("shows no line before the first check, and code only as it arrives", () => {
    const first = film.beats.findIndex((beat) => beat.marked);
    const before = film.beats.slice(0, first);
    expect(before.every((beat) => beat.states.every((state) => state === "unproven"))).toBe(true);
    const shown = before.map((beat) => beat.shown);
    expect(shown).toEqual([...shown].sort((one, other) => one - other));
  });
});

test("a run that wrote nothing has no film", () => {
  expect(filmOf("r", [])).toBeNull();
});
