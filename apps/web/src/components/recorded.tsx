import Link from "next/link";
import type { Recording, RunEvent } from "@/api/client";
import { standing } from "@/run/listed";
import { began, spent } from "@/run/replay";
import { Kolam } from "./kolam";

const day = new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" });

export function RecordedRuns({ runs }: { runs: Recording[] }) {
  return (
    <ul className="border-b border-rule">
      {runs.map((run) => (
        <li
          key={run.id}
          className="relative flex items-center gap-4 border-t border-rule py-4 transition-colors duration-150 focus-within:bg-raised hover:bg-raised"
        >
          <span className="on-border flex size-14 shrink-0 items-center justify-center rounded bg-border">
            <Kolam small run={run.id} dots={run.states.map((state, at) => ({ id: String(at), state }))} />
          </span>
          <span className="min-w-0 grow">
            <Link href={`/recorded/${run.id}`} className="font-semibold after:absolute after:inset-0">
              {run.request}
            </Link>
            <span className="block">{run.shows}</span>
            <span className="dense block text-small text-muted">
              {standing(run)}, took {spent(run.seconds * 1000)}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

export function Recorded({ log, given }: { log: RunEvent[]; given: boolean }) {
  const [first, last] = [log[0], log.at(-1)];
  if (first?.payload.type !== "run.created" || !last) return null;
  const { request } = first.payload;
  const again = given ? "/check" : `/studio?${new URLSearchParams({ request })}`;
  return (
    <p className="mb-5 flex flex-wrap gap-x-5 gap-y-1 text-small text-muted">
      <span>
        A recorded run from {day.format(new Date(first.at))}. It took{" "}
        {spent(Date.parse(last.at) - Date.parse(began(log)))}
      </span>
      <Link href={again} className="text-text underline underline-offset-4">
        {given ? "Check code of your own" : "Start this request live"}
      </Link>
    </p>
  );
}
