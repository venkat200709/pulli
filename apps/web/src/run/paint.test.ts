import { expect, test } from "vitest";
import { wordsOf } from "./paint";

const kinds = (line: string) => wordsOf(line).flatMap(({ text, kind }) => (kind ? [`${kind} ${text}`] : []));

test("nothing of a line is lost", () => {
  for (const line of ['  bucket = "a" # why', "", "}", 'name = "half', "a//b", "tags = { a = 1, b = true }"])
    expect(
      wordsOf(line)
        .map(({ text }) => text)
        .join(""),
    ).toBe(line);
});

test("the parts of a line have their kind", () => {
  expect(kinds('resource "aws_s3_bucket" "logs" {')).toEqual([
    "word resource",
    'string "aws_s3_bucket"',
    'string "logs"',
  ]);
  expect(kinds("  days = 90 # not true")).toEqual(["value 90", "comment # not true"]);
  expect(kinds("  bucket = aws_s3_bucket.data_logs.id")).toEqual([]);
  expect(kinds('  text = "resource # 5"')).toEqual(['string "resource # 5"']);
});
