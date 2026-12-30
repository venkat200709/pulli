import { describe, expect, test } from "vitest";
import type { Judged, WatchEvent } from "@/api/client";
import { withStates } from "@/run/view";
import { differing, doing, project, watchLine } from "./watch";

const dot = (id: string) => ({ id, control: id, resource: "aws_s3_bucket.logs", title: id, number: "1.1" });
const judged = (states: Record<string, "holds" | "open">) =>
  ({
    losses: [],
    dots: Object.entries(states).map(([id, state]) => ({ dot: id, state, evidence: [] })),
  }) as unknown as Judged;
const log = (...payloads: unknown[]) =>
  payloads.map((payload, at) => ({
    seq: at + 1,
    at: `2026-12-30T10:00:${10 + at}Z`,
    payload,
  })) as WatchEvent[];

const started = { type: "watch.started", stack: "s", emulator: "AWS Emulator 1" };
const deploying = { type: "watch.deploying", parts: 2 };
const ready = (resource: string) => ({ type: "watch.part_ready", resource, seconds: 1 });
const deployed = {
  type: "watch.deployed",
  seconds: 9,
  dots: [dot("a"), dot("b"), dot("c")],
  judged: judged({ a: "holds", b: "holds" }),
  left_out: [],
  added: [],
  unproven: ["c"],
};
const start = [started, deploying, ready("x"), ready("y"), deployed];
const asked = { type: "watch.asked", wish: "make_public", resource: "aws_s3_bucket.logs" };
const change = { resource: "aws_s3_bucket_policy.logs", how: "changed", settings: [] };
const changed = {
  type: "watch.changed",
  changes: [change],
  judged: judged({ a: "open", b: "holds" }),
  opened: ["a"],
};

describe("what a watch says it is doing", () => {
  test("from the first step to the last part", () => {
    const steps = start.map((_, at) => doing(project(log(...start.slice(0, at)))));
    expect(steps).toEqual([
      "Starting the emulator",
      "Planning the stack against the emulator",
      "Deploying, 0 of 2 parts are ready",
      "Deploying, 1 of 2 parts are ready",
      "Every part is ready. Checking what is there now",
    ]);
    expect(doing(project(log(...start)))).toBeNull();
    expect(doing(project(log(...start, asked)))).toBe("Making the bucket public");
  });
});

describe("a change on the emulator", () => {
  const opened = [...start, asked, { type: "watch.bucket_opened", resource: "aws_s3_bucket.logs" }, changed];

  test("opens the line and says when it was noticed", () => {
    const view = project(log(...opened));
    expect([view.opened, view.madePublic?.at, view.noticedAt]).toEqual([
      ["a"],
      "2026-12-30T10:00:16Z",
      "2026-12-30T10:00:17Z",
    ]);
    expect(watchLine(withStates(view.dots, view.judged), [])).toBe("1 of 3 checks is open");
  });

  test("closes when the approved code is back, and when it goes away by itself", () => {
    const back = { type: "watch.put_back", judged: deployed.judged, seconds: 7 };
    const gone = { type: "watch.changed", changes: [], judged: deployed.judged, opened: [] };
    for (const end of [back, gone]) {
      const view = project(log(...opened, end));
      expect([view.changes, view.opened, view.madePublic]).toEqual([[], [], null]);
      expect(watchLine(withStates(view.dots, view.judged), [])).toBe("2 of 3 checks hold");
    }
  });
});

test("only what differs between two policies is shown", () => {
  const before = JSON.stringify({ Statement: [{ Sid: "one" }] });
  const after = JSON.stringify({ Statement: [{ Sid: "one" }, { Sid: "two" }] });
  expect(differing(before, after).map(({ sign, text }) => `${sign}${text.trim()}`)).toEqual([
    "+},",
    "+{",
    '+"Sid": "two"',
  ]);
  expect(differing("a", "b").map(({ sign, text }) => sign + text)).toEqual(["−a", "+b"]);
  expect(differing("same", "same")).toEqual([]);
});
