import { expect, test } from "vitest";
import type { Judged, Stack, StackEvent } from "@/api/client";
import { historyOf, reachOf, reasonOf, standingOf, toolsOf } from "./words";

const dot = {
  id: "tls@aws_s3_bucket.logs",
  control: "tls",
  resource: "aws_s3_bucket.logs",
  title: "Refuse plain HTTP",
  number: "2",
};
const judged = (state: "holds" | "open") =>
  ({ losses: [], dots: [{ dot: dot.id, state, evidence: [] }] }) as unknown as Judged;
const nothing = { problems: [], opened: [], closed: [], joined: [], gone: [], tools: {}, dots: [dot] };
const saved = { type: "stack.checked", because: ["It was saved"], judged: judged("holds"), ...nothing };
const broke = {
  ...saved,
  because: ["The AWS provider went from 6.1.0 to 6.2.0", "Checkov went from 3.1 to 3.2"],
  judged: judged("open"),
  opened: [dot.id],
};
const stack = (more: object) =>
  ({
    states: ["holds", "open"],
    missing: 0,
    valid: true,
    closed: false,
    last: saved,
    ...more,
  }) as unknown as Stack;
const log = (...payloads: object[]) =>
  payloads.map((payload, seq) => ({ seq, at: "2026-12-30T10:00:00Z", payload })) as unknown as StackEvent[];

test("a stack says how it stands", () => {
  expect(standingOf(stack({}))).toBe("1 of 2 checks open");
  expect(standingOf(stack({ states: ["holds"], closed: true }))).toBe("Closed, its check holds");
  expect(standingOf(stack({ valid: false }))).toBe("Open, Terraform no longer accepts the code");
  expect(standingOf(stack({ states: ["holds"], missing: 2 }))).toBe("2 missing");
  expect(standingOf(stack({ states: ["holds", "excepted"], accepted_until: "2027-03-03" }))).toBe(
    "1 risk accepted until 3 Mar 2027",
  );
});

test("a line that opened says why", () => {
  expect(reasonOf(stack({ last: broke }))).toBe(
    "Opened because the AWS provider went from 6.1.0 to 6.2.0, and Checkov went from 3.1 to 3.2",
  );
  expect(reasonOf(stack({ last: { type: "stack.checking", because: [] } }))).toBe("Checking it again now");
  expect(reasonOf(stack({}))).toBeNull();
});

test("the history reads newest first and names each check", () => {
  const told = { type: "stack.notified", host: "hooks.example.test", sent: true };
  const lines = historyOf(log({ type: "stack.saved" }, saved, { type: "stack.checking" }, broke, told));
  expect(lines.map((line) => line.title)).toEqual([
    "Told hooks.example.test",
    "1 of 1 check open",
    "Its check holds",
  ]);
  expect(lines[1]?.more).toContain("Opened: Refuse plain HTTP, aws_s3_bucket.logs");
});

test("the history says who accepted a risk, and how it ended", () => {
  const risk = { title: "Refuse plain HTTP", resource: "aws_s3_bucket.logs" };
  const accepted = { ...risk, owner: "eshan", approved_by: "rosa", expires: "2027-03-03" };
  const lines = historyOf(
    log(
      { type: "stack.excepted", ...accepted },
      { type: "stack.exception_ended", ...risk, ended_by: "olive" },
      { type: "stack.exception_ended", ...risk, ended_by: null },
    ),
  );
  expect(lines.map((line) => line.title)).toEqual([
    "An accepted risk ran out",
    "olive ended an accepted risk",
    "rosa accepted a risk until 3 Mar 2027",
  ]);
});

test("a signal says what it reaches", () => {
  const touch = { stack: "aaaa-bbbb", why: "It uses Amazon S3" };
  expect(reachOf({ source: "checkov", touches: [] })).toBe("No saved stack is affected");
  expect(reachOf({ source: "checkov", touches: [touch] })).toBe("Touches 1 saved stack");
  expect(reachOf({ source: "gate:team/shop", touches: [] })).toBe("In a connected repository");
});

test("tools are named the way people write them", () => {
  expect(toolsOf({ checkov: "3.4", terraform: "1.17", "aws provider": "6.75" })).toBe(
    "Terraform 1.17, the AWS provider 6.75, Checkov 3.4",
  );
});
