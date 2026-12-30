import { describe, expect, test } from "vitest";
import type { Judged, Payload, RunEvent } from "@/api/client";
import { marksFor } from "./marks";
import {
  closedBy,
  dotsIn,
  examplesIn,
  headline,
  missingIn,
  next,
  project,
  refused,
  roundName,
  roundNote,
  withStates,
} from "./view";

const dot = (id: string) => ({
  id,
  control: id,
  resource: "aws_s3_bucket.logs",
  title: `Check ${id}`,
  number: "1.1",
  implied: false,
});
const judged = (states: Record<string, "holds" | "open">, losses: unknown[] = []) =>
  ({
    losses,
    dots: Object.entries(states).map(([id, state]) => ({ dot: id, state, evidence: [] })),
  }) as unknown as Judged;

const log = (...payloads: unknown[]): RunEvent[] =>
  payloads.map((payload, index) => ({
    seq: index + 1,
    at: "2026-12-29T10:00:00Z",
    payload: payload as Payload,
  })) as RunEvent[];

const start = [
  { type: "run.created", request: "A private bucket for logs", benchmark: "cis-7.1.0" },
  { type: "controls.found", dots: [dot("a"), dot("b")], recipe: { id: "r1" } },
];
const draft = [
  { type: "code.started", round: 0 },
  { type: "code.delta", round: 0, text: "one\n" },
  { type: "code.delta", round: 0, text: "two\n" },
  { type: "code.written", round: 0, code: "one\ntwo\n", use: { digest: "sha256:1" } },
  { type: "code.screened", round: 0, problems: [] },
  { type: "code.validated", round: 0, code: "one\ntwo\n", problems: [] },
  {
    type: "code.checked",
    round: 0,
    judged: judged({ a: "holds", b: "open" }),
    advice: [],
    newcomer_results: [],
  },
  { type: "round.settled", round: 0, accepted: true, reasons: [] },
];
const repair = (accepted: boolean, states: Record<string, "holds" | "open">) => [
  { type: "code.started", round: 1 },
  { type: "code.written", round: 1, code: "one\nthree\n", use: { digest: "sha256:1" } },
  { type: "code.checked", round: 1, judged: judged(states), advice: [], newcomer_results: [] },
  {
    type: "round.settled",
    round: 1,
    accepted,
    reasons: accepted ? [] : [{ message: "Check a held before and is open now" }],
  },
];

describe("a run rebuilt from its log", () => {
  test("knows what made it", () => {
    const view = project("k7m2-9xqp", log(...start, ...draft));
    expect(view.recipe?.id).toBe("r1");
    expect(view.digest).toBe("sha256:1");
  });

  test("is the same in one go, event by event, and when events arrive twice", () => {
    const events = log(...start, ...draft, ...repair(true, { a: "holds", b: "holds" }));
    const whole = project("k7m2-9xqp", events);
    const again = events.flatMap((event) => [event, event]).reduce(next, project("k7m2-9xqp", []));
    expect(again).toEqual(whole);
    expect(next(whole, events[0] as RunEvent)).toBe(whole);
  });

  test("shows the streamed text before the code is complete", () => {
    const view = project("k7m2-9xqp", log(...start, ...draft.slice(0, 2)));
    expect(view.rounds[0]).toMatchObject({ text: "one\n", code: null });
  });

  test("starts a round afresh when an interrupted stage runs again", () => {
    const view = project("k7m2-9xqp", log(...start, ...draft.slice(0, 3), ...draft.slice(0, 2)));
    expect(view.rounds).toHaveLength(1);
    expect(view.rounds[0]?.text).toBe("one\n");
  });

  test("forgets a failure as soon as the run moves on", () => {
    const failed = { type: "run.failed", stage: "generate", message: "Stopped", next_step: "Try again" };
    const events = log(...start, failed, { type: "stage.started", stage: "generate", round: 0 });
    expect(project("k7m2-9xqp", events.slice(0, 3)).failed?.message).toBe("Stopped");
    expect(project("k7m2-9xqp", events).failed).toBeNull();
  });
});

describe("what a round shows", () => {
  test("an example address counts only when it was not in the code before", () => {
    const code = 'cidr_ipv4 = "203.0.113.0/24"\ncidr_ipv6 = "2001:DB8::/32"\n';
    const view = project("k7m2-9xqp", log(...start, ...draft));
    const round = { ...view.rounds[0], code } as (typeof view.rounds)[number];
    expect(examplesIn(view, round)).toEqual(["2001:DB8::/32", "203.0.113.0/24"]);
    const given = { code, repair: true };
    expect(examplesIn({ ...view, given } as typeof view, round)).toEqual([]);
  });

  test("names the servers whose start-up script nobody checked", () => {
    const checked = { type: "code.checked", round: 0, judged: null, advice: [], newcomer_results: [] };
    const scripted = { ...checked, scripts_unread: ["aws_instance.web"] };
    const view = project("k7m2-9xqp", log(...start, ...draft.slice(0, 4), scripted));
    expect(view.rounds[0]?.scripts).toEqual(["aws_instance.web"]);
  });

  test("nothing is proven before the first check", () => {
    const view = project("k7m2-9xqp", log(...start));
    const dots = dotsIn(view, undefined);
    expect(dots.map((item) => item.state)).toEqual(["unproven", "unproven"]);
    expect(headline(dots, [])).toBe("2 checks to pass");
  });

  test("a round that is still being written shows the last proven state", () => {
    const view = project(
      "k7m2-9xqp",
      log(...start, ...draft, ...repair(true, { a: "holds", b: "holds" }).slice(0, 2)),
    );
    const dots = dotsIn(view, view.rounds[1]);
    expect(headline(dots, [])).toBe("1 of 2 checks is open");
    expect(closedBy(view, view.rounds[1] as never).size).toBe(0);
  });

  test("an accepted round names what it closed", () => {
    const view = project("k7m2-9xqp", log(...start, ...draft, ...repair(true, { a: "holds", b: "holds" })));
    expect(view.current).toBe(1);
    expect([...closedBy(view, view.rounds[1] as never)]).toEqual(["b"]);
    expect(headline(dotsIn(view, view.rounds[1]), [])).toBe("All 2 checks hold");
    expect(view.rounds.map(roundNote)).toEqual(["1 open", "all hold"]);
  });

  test("an accepted risk is never called closed", () => {
    const view = project("k7m2-9xqp", log(...start, ...draft));
    const judged = view.rounds[0]?.judged ?? null;
    const dots = withStates(view.dots, judged, new Set(["a", "b"]));
    expect(dots.map((item) => item.state)).toEqual(["holds", "excepted"]);
    expect(headline(dots, [])).toBe("1 accepted risk keeps the line open");
    const other = dots.map((item, at) => ({ ...item, state: at ? item.state : ("open" as const) }));
    expect(headline(other, [])).toBe("1 of 2 checks is open, and 1 risk is accepted");
  });

  test("a part of the request that is missing is never called all hold", () => {
    const loss = {
      resource: "aws_s3_bucket.logs",
      job: "expires_after",
      does: "delete objects after 90 days",
    };
    const checked = { ...draft[6], judged: judged({ a: "holds", b: "holds" }, [loss]) };
    const view = project("k7m2-9xqp", log(...start, ...draft.slice(0, 6), checked));
    const [round] = view.rounds;
    expect(roundNote(round as never)).toBe("1 part missing");
    expect(headline(dotsIn(view, round), missingIn(view, round))).toBe(
      "The checks hold, but 1 part of your request is missing",
    );
  });

  test("a rejected round leaves the last proven code in place and closes nothing", () => {
    const view = project("k7m2-9xqp", log(...start, ...draft, ...repair(false, { a: "open", b: "holds" })));
    expect(view.current).toBe(0);
    expect(view.rounds[1]?.reasons).toEqual(["Check a held before and is open now"]);
    expect(closedBy(view, view.rounds[1] as never).size).toBe(0);
    expect(roundNote(view.rounds[1] as never)).toBe("rejected");
  });
});

test("a closed check is noted once, on the first of its lines that the round changed", () => {
  const events = log(...start, ...draft, ...repair(true, { a: "holds", b: "holds" }));
  const view = project("k7m2-9xqp", events);
  const at = (line: number, result = "pass") => ({ check: "c", resource: "r", result, line });
  const shown = [
    { ...dot("a"), state: "holds", evidence: [at(1)] },
    { ...dot("b"), state: "holds", evidence: [at(1), at(5), at(7)] },
  ] as unknown as Parameters<typeof marksFor>[0];
  const marks = marksFor(shown, view.rounds[1], view, new Set([5, 7]));
  expect(marks.map(({ line, note }) => [line, note])).toEqual([
    [1, ""],
    [5, "Closed by round 1: check b"],
    [7, ""],
  ]);
  expect(marks[0]).toMatchObject({ dots: ["a", "b"], title: "Check a, Check b", state: "holds" });
});

describe("code that somebody submitted", () => {
  const given = { code: "mine\n", repair: true, files: ["main.tf"], settings: "", masked: [] };
  const sent = { type: "run.created", request: "aws_s3_bucket.logs", benchmark: "cis-7.1.0", given };

  test("is there from the first event and is called what it is", () => {
    const view = project("r", log(sent));
    expect(view.rounds.map((round) => [round.number, round.code])).toEqual([[0, "mine\n"]]);
    expect([roundName(0, view.given), roundName(0), roundName(2, view.given)]).toEqual([
      "As given",
      "First draft",
      "Round 2",
    ]);
  });

  test("says refused when the screen stopped it, and not that Terraform did", () => {
    const problems = [{ stage: "screen", line: 1, summary: "No", detail: "", block: "" }];
    const [round] = project("r", log(sent, { type: "code.screened", round: 0, problems })).rounds;
    expect(refused(round)).toBe(true);
    expect(round && roundNote(round)).toBe("refused");
  });
});
