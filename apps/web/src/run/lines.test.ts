import { expect, test } from "vitest";
import { changedLines } from "./lines";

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
