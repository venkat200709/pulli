import { expect, test } from "vitest";
import type { Status } from "@/api/client";
import { headline, lineOf, type PartState, SHOWN, shareOf, silent, ticksOf } from "./words";

const part = (name: PartState["part"], works: boolean | null, days: PartState["days"] = []): PartState => ({
  part: name,
  works,
  at: null,
  days,
});
const status = (...parts: PartState[]): Status => ({ at: "", parts });

test("the headline names what does not work", () => {
  expect(headline(status(part("model", true), part("news", true)))).toBe("Everything works");
  expect(headline(status(part("model", false), part("news", true)))).toBe("The model does not answer");
  expect(headline(status(part("model", false), part("news", false)))).toBe("2 of 2 parts do not work");
  expect(headline(status(part("model", null), part("news", true)))).toBe("1 of 2 parts are not known");
  expect(headline(silent)).toBe("Runs and files cannot be read");
});

test("a part that is down says what still works", () => {
  expect(lineOf(part("model", false))).toContain("Checking your own Terraform still works");
  expect(lineOf(part("model", null))).toBe("Nobody has looked in the last minutes.");
});

test("each of the last days has its place, also without a check", () => {
  const today = new Date("2026-12-30T01:00:00Z");
  const seen = part("model", true, [
    { day: "2026-12-29", held: 0.5 },
    { day: "2026-12-30", held: 1 },
  ]);
  const ticks = ticksOf(seen, today);
  expect(ticks).toHaveLength(SHOWN);
  expect(ticks.slice(-3).map(({ held }) => held)).toEqual([null, 0.5, 1]);
  expect(shareOf(seen)).toBe("Worked 75% of the time over 2 days");
});

test("a share is never rounded up to all", () => {
  expect(shareOf(part("model", true, [{ day: "2026-12-30", held: 0.9999 }]))).toBe(
    "Worked 99.9% of the time today",
  );
});
