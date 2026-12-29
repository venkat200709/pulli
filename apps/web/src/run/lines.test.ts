import { expect, test } from "vitest";
import { carried, changedLines, origins } from "./lines";

test("only lines that are new or different count as changed", () => {
  const before = 'resource "a" "b" {\n  name = "one"\n  size = 1\n}';
  const after = 'resource "a" "b" {\n  name = "one"\n  size = 2\n  kind = "x"\n}';
  expect([...changedLines(before, after)]).toEqual([3, 4]);
});

test("code that did not change has no changed lines", () => {
  expect(changedLines("a\nb\n", "a\nb\n").size).toBe(0);
});

test("a removed line marks nothing and an added empty line marks nothing", () => {
  expect(changedLines("a\nb\nc", "a\nc").size).toBe(0);
  expect(changedLines("a\nb", "a\n\nb").size).toBe(0);
});

test("every line knows the round that wrote it, also through a rejected round", () => {
  const rounds = [
    { number: 0, base: 0, code: "a\nb\nc" },
    { number: 1, base: 0, code: "x\ny" },
    { number: 2, base: 0, code: "a\nB\nc" },
    { number: 3, base: 2, code: "a\nB\nnew\nc" },
  ];
  const last = rounds[3];
  expect(last && origins(rounds, last)).toEqual([0, 2, 3, 0]);
});

test("a line that moved past a change is still the same line", () => {
  expect(carried("a\nb\nc\nd", "a\nx\nc\nd\ne")).toEqual([0, null, 2, 3, null]);
});

test("two large files that share nothing are compared without a stall", () => {
  const lines = (word: string) => Array.from({ length: 5000 }, (_, at) => `${word} ${at}`).join("\n");
  expect(changedLines(lines("one"), lines("two")).size).toBe(5000);
});
