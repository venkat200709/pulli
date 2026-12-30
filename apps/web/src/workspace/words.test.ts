import { expect, test } from "vitest";
import type { Accepted, Entry } from "@/api/client";
import { auditLine, decidedLine, waitingLine } from "./words";

const entry = (action: string, subject: string, details: Entry["details"] = {}, who = "olive"): Entry => ({
  id: 1,
  at: "2026-12-30T10:00:00Z",
  who,
  action,
  subject,
  details,
});
const exception = (more: Partial<Accepted>) =>
  ({
    phase: "waiting",
    expires: "2027-03-03",
    answer: null,
    ended_at: null,
    ended_by: null,
    ...more,
  }) as Accepted;

test("the audit log reads as sentences", () => {
  expect(auditLine(entry("member.added", "eshan", { role: "engineer" }))).toBe("added eshan as Engineer");
  expect(auditLine(entry("member.role", "vik", { before: "viewer", role: "owner" }))).toBe(
    "changed vik from Viewer to Owner",
  );
  expect(auditLine(entry("member.role", "olive", { role: "owner", because: "PULLI_OWNERS" }))).toBe(
    "became Owner, because PULLI_OWNERS names them",
  );
  expect(auditLine(entry("member.removed", "olive"))).toBe("left the workspace");
  expect(auditLine(entry("workspace.keeps", "Home", { before: null, days: 30 }))).toBe(
    "set how long runs are kept: 30 days",
  );
});

test("an action that this version does not know is still shown", () => {
  expect(auditLine(entry("moon.landed", "Eagle"))).toBe("moon landed Eagle");
});

test("an exception says what became of it", () => {
  expect(waitingLine([exception({}), exception({ phase: "declined" })])).toBe(
    "1 exception waits for a decision",
  );
  expect(waitingLine([])).toBe("No exception waits for a decision");
  expect(
    decidedLine(exception({ phase: "approved", decided_by: "rosa", answer: "Fine for the pilot" })),
  ).toBe("Approved by rosa, until 3 Mar 2027: Fine for the pilot");
  expect(decidedLine(exception({ phase: "ended" }))).toBe("Ran out on 3 Mar 2027");
  expect(decidedLine(exception({ phase: "ended", ended_by: "rosa", ended_at: "2027-01-05T09:00:00Z" }))).toBe(
    "Ended by rosa on 5 Jan 2027",
  );
});
