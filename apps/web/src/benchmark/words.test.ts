import { expect, test } from "vitest";
import type { Brief, Result } from "@/api/client";
import {
  armName,
  inside,
  lasting,
  machinesOf,
  modelOf,
  often,
  onDay,
  percent,
  points,
  sayRun,
  shortOf,
  standingOf,
} from "./words";

const run: Brief = {
  run: "s3-01-1-plain",
  case: "s3-01",
  arm: "plain",
  repeat: 1,
  passed: false,
  valid: true,
  open: 1,
  missing: 2,
};

test("a run says what keeps it from passing", () => {
  expect(sayRun(run)).toBe("1 open check, 2 things missing");
  expect(sayRun({ ...run, open: 0, missing: 1 })).toBe("1 thing missing");
  expect(sayRun({ ...run, passed: true })).toBe("Passed");
  expect(sayRun({ ...run, valid: false })).toBe("Not valid");
});

test("a run that does not plan is not the same as one that falls short", () => {
  expect(standingOf(run)).toBe("short");
  expect(standingOf({ ...run, valid: false })).toBe("broken");
});

test("the way it was measured fits into a line", () => {
  expect(machinesOf({ "4 x EPYC": 3, "4 x Xeon": 2 })).toBe("5 answers, on 2 kinds of processor");
  expect(machinesOf({ Groq: 4 })).toBe("4 answers, on Groq");
  const asked = { model: "gpt-oss-120b", digest: null, thinking: "low" } as Result;
  expect(modelOf(asked)).toBe(
    "gpt-oss-120b, hosted, so its version is not known, asked to think only a little",
  );
  expect(modelOf({ ...asked, digest: "sha256:0123456789abcdef", thinking: null })).toBe(
    "gpt-oss-120b, 0123456789ab",
  );
  expect([lasting(1.05), lasting(60.3), lasting(193.9)]).toEqual(["1 s", "1.0 min", "3.2 min"]);
  expect([often(1), often(3), onDay("2026-12-29")]).toEqual(["once", "3 times", "29 December 2026"]);
});

test("numbers read the same everywhere", () => {
  expect([0.456, -0.021, 0].map(points)).toEqual(["+46", "−2", "0"]);
  expect(percent(0.725)).toBe("73 %");
});

test("a name inside a sentence keeps its own capitals", () => {
  expect(inside(armName.told)).toBe("told to follow CIS");
  expect(inside(armName.retrieved)).toBe("Pulli's first draft");
});

test("two measurements of one model never carry the same name", () => {
  const result = (pulli: string | null, count: number, model = "qwen") =>
    ({ model, pulli, cases: Array(count).fill({}) }) as unknown as Result;
  const [first, second, again, other] = [
    result(null, 70),
    result("0.9.0", 140),
    result("0.9.0", 50),
    result(null, 70, "openai/gpt-oss"),
  ];
  const all = [first, second, again, other];
  expect(all.map((item) => shortOf(item, all))).toEqual([
    "qwen, first measurement",
    "qwen, Pulli 0.9.0, 140 prompts",
    "qwen, Pulli 0.9.0, 50 prompts",
    "gpt-oss",
  ]);
  expect(shortOf(first, [first, second])).toBe("qwen, first measurement");
});
