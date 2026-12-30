"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, useState } from "react";
import { type AuditPage, type Feedback, read, tell, type Work, type Workspace } from "@/api/client";
import { aboutWords, auditLine, workWords } from "@/workspace/words";
import { Refusing, useChange } from "./attempt";
import { field, primary, quiet, textual } from "./button";
import { useMe } from "./me";
import { When } from "./when";

export function Audit({ first }: { first: AuditPage }) {
  const found = useInfiniteQuery({
    queryKey: ["workspace", "audit"],
    queryFn: ({ pageParam }) => read<AuditPage>(`workspace/audit${pageParam ? `?before=${pageParam}` : ""}`),
    initialPageParam: 0,
    getNextPageParam: (last) => last.next ?? undefined,
    initialData: { pages: [first], pageParams: [0] },
  });
  const entries = found.data.pages.flatMap((page) => page.entries);
  if (!entries.length) return <p className="text-small text-muted">Nothing has happened yet.</p>;
  return (
    <>
      <ol aria-label="Audit log" className="border-b border-rule text-small">
        {entries.map((entry) => (
          <li key={entry.id} className="grid gap-x-6 border-t border-rule py-2 sm:grid-cols-[9rem_1fr]">
            <span className="dense text-muted">
              <When at={entry.at} />
            </span>
            <span className="wrap-anywhere">
              <span className="font-semibold">{entry.who}</span> {auditLine(entry)}
            </span>
          </li>
        ))}
      </ol>
      {found.hasNextPage && (
        <button
          type="button"
          disabled={found.isFetchingNextPage}
          onClick={() => found.fetchNextPage()}
          className={`${textual} mt-3 text-small underline`}
        >
          Show older entries
        </button>
      )}
    </>
  );
}

export function FeedbackList({ first, onChange }: { first: Feedback[]; onChange: () => unknown }) {
  const { refusal, busy, change } = useChange(onChange);
  const { data } = useQuery({
    queryKey: ["workspace", "feedback"],
    queryFn: () => read<Feedback[]>("workspace/feedback"),
    initialData: first,
  });
  if (!data.length)
    return (
      <p className="max-w-[60ch] text-small text-muted">
        Nobody has said anything yet. At the end of each run is “Say what is wrong”.
      </p>
    );
  return (
    <>
      <ul aria-label="Feedback" className="border-b border-rule text-small">
        {data.map((item) => (
          <li key={item.id} className="border-t border-rule py-3">
            <p className="text-muted">
              {item.said_by}, <When at={item.at} />. {aboutWords[item.about]}
            </p>
            <p className="text-base whitespace-pre-wrap wrap-anywhere">{item.words}</p>
            <p className="mt-1 flex flex-wrap gap-x-5">
              <Link href={`/runs/${item.run}`} className="line-clamp-1 underline underline-offset-4">
                {item.request}
              </Link>
              {item.settled_at ? (
                <span className="text-muted">Settled by {item.settled_by}</span>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => change("POST", `workspace/feedback/${item.id}/settle`)}
                  className={`${textual} underline`}
                >
                  Mark as settled
                </button>
              )}
            </p>
          </li>
        ))}
      </ul>
      <Refusing refusal={refusal} />
    </>
  );
}

export function FailedWork({ first, onChange }: { first: Work; onChange: () => unknown }) {
  const { refusal, busy, change } = useChange(onChange);
  const { data } = useQuery({
    queryKey: ["workspace", "work"],
    queryFn: () => read<Work>("workspace/work"),
    initialData: first,
    refetchInterval: 15_000,
  });
  const waits = data.waiting === 1 ? "1 piece of work waits" : `${data.waiting} pieces of work wait`;
  return (
    <>
      <p className="text-small text-muted">
        {!data.failed.length && "Nothing has failed. "}
        {data.waiting > 0 && `${waits} for a free worker.`}
      </p>
      {data.failed.length > 0 && (
        <ul aria-label="Failed work" className="mt-3 border-b border-rule text-small">
          {data.failed.map((item) => (
            <li
              key={item.id}
              className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-rule py-3"
            >
              <span className="min-w-48 grow">
                <span className="font-semibold">{workWords[item.kind]}</span>
                {item.name && <span className="line-clamp-1">{item.name}</span>}
                <span className="block text-muted">
                  Failed {item.at && <When at={item.at} />}, tried {item.attempts}{" "}
                  {item.attempts === 1 ? "time" : "times"}
                </span>
              </span>
              <button
                type="button"
                disabled={busy}
                onClick={() => change("POST", `workspace/work/${item.id}/again`)}
                className={`${textual} underline`}
              >
                Try again
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => change("DELETE", `workspace/work/${item.id}`)}
                className={`${textual} underline`}
              >
                Drop it
              </button>
            </li>
          ))}
        </ul>
      )}
      <Refusing refusal={refusal} />
    </>
  );
}

const periods: Record<string, string> = {
  "": "As long as the workspace exists",
  "30": "30 days",
  "90": "90 days",
  "365": "1 year",
};

export function Data({ view, onChange }: { view: Workspace; onChange: () => unknown }) {
  const { sign_in } = useMe();
  const { refusal, busy, attempt, change } = useChange(onChange);
  const [sure, setSure] = useState(false);
  const days = String(view.keep_days ?? "");
  const keep = (chosen: string) => change("PUT", "workspace/keep", { days: chosen ? Number(chosen) : null });
  const remove = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = new FormData(event.currentTarget).get("name");
    attempt(async () => {
      await tell("DELETE", "workspace", { name });
      location.assign("/studio");
    });
  };
  return (
    <div className="space-y-5 text-small">
      <label className="block max-w-xs">
        Keep runs for
        <select
          value={days}
          disabled={busy}
          onChange={(event) => keep(event.target.value)}
          className={`mt-1 ${field}`}
        >
          {Object.entries(days in periods ? periods : { ...periods, [days]: `${days} days` }).map(
            ([id, words]) => (
              <option key={id} value={id}>
                {words}
              </option>
            ),
          )}
        </select>
      </label>
      <p className="max-w-[60ch] text-muted">
        Older runs are deleted once a day. A run that a saved stack comes from stays as long as the stack.
      </p>
      <div className="flex flex-wrap gap-3">
        <a href="/api/workspace/export.zip" download className={quiet}>
          Export everything
        </a>
        <button type="button" aria-expanded={sure} onClick={() => setSure(!sure)} className={quiet}>
          Delete everything
        </button>
      </div>
      {sure && (
        <form onSubmit={remove} className="max-w-xl space-y-3">
          <p>
            This deletes every run, file, saved stack and repository of {view.name}. Only a backup can bring
            them back. The audit log stays, and says who did it.
          </p>
          <label className="block">
            Write “{view.name}” to go on
            <input name="name" required autoComplete="off" className={`mt-1 text-base ${field}`} />
          </label>
          <button type="submit" disabled={busy} className={primary}>
            Delete {view.name}
            {sign_in ? "" : " and everything in it"}
          </button>
        </form>
      )}
      <Refusing refusal={refusal} />
    </div>
  );
}
