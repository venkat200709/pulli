"use client";

import { useState } from "react";
import {
  askWatch,
  type Dot,
  type Refusal,
  Refused,
  type StackView,
  type WatchEvent,
  type Wish,
} from "@/api/client";
import type { useWatch } from "@/live/use-watch";
import { type Change, differing, doing, secondsBetween, type WatchView } from "@/live/watch";
import { nameOf } from "@/live/words";
import { Button, field } from "./button";
import { Notice } from "./notice";
import { useSeconds } from "./status";
import { Clock } from "./when";

export function useAsk(watch: string) {
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const ask = async (wish: Wish["wish"], resource: string | null = null) => {
    setRefusal(null);
    try {
      await askWatch(watch, { wish, resource });
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setRefusal(error.refusal);
    }
  };
  return { refusal, ask };
}

const value = (text: string | null | undefined) => text ?? "not set";

function Long({ before, after }: { before: string; after: string }) {
  return (
    <pre
      tabIndex={0}
      className="code mt-1 max-h-60 overflow-auto bg-deep p-3 text-[13px] leading-[19px] whitespace-pre-wrap"
    >
      {differing(before, after).map(({ sign, text, at }) => (
        <span key={`${sign}${at}`} className="grid grid-cols-[1.5rem_1fr]">
          <span aria-hidden="true">{sign}</span>
          <span>
            <span className="sr-only">{sign === "+" ? "Added: " : "Taken away: "}</span>
            {text}
          </span>
        </span>
      ))}
    </pre>
  );
}

function Changed({ change }: { change: Change }) {
  return (
    <li className="border-t border-rule py-3">
      <p className="code text-[13px]">{change.resource}</p>
      {change.how === "deleted" && <p>It is gone from the emulator.</p>}
      <ul className="mt-1 space-y-1 text-small">
        {change.settings.map(({ name, before, after }) => {
          const long = Math.max(value(before).length, value(after).length) > 40;
          return (
            <li key={name}>
              <span className="code text-[13px]">{name}</span>
              {long ? (
                <Long before={before ?? ""} after={after ?? ""} />
              ) : (
                <>
                  {" "}
                  was {value(before)}, now <strong>{value(after)}</strong>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </li>
  );
}

function noticed({ madePublic, noticedAt }: WatchView): string {
  if (!madePublic || !noticedAt || madePublic.at > noticedAt) return "";
  return `, ${secondsBetween(madePublic.at, noticedAt)} seconds after you made the bucket public`;
}

function Seen({ view, dots, ask, busy }: { view: WatchView; dots: Dot[]; ask: () => void; busy: boolean }) {
  return (
    <Notice
      title={
        view.opened.length
          ? `Something changed, and ${view.opened.length === 1 ? "1 check" : `${view.opened.length} checks`} opened`
          : "Something changed, and every check still holds"
      }
      actions={
        <Button onClick={ask} disabled={busy}>
          Put it back
        </Button>
      }
    >
      <p>
        Noticed at {view.noticedAt && <Clock at={view.noticedAt} />}
        {noticed(view)}.
      </p>
      {view.opened.length > 0 && (
        <ul aria-label="Checks that opened" className="mt-2 list-disc pl-5">
          {view.opened.map((id) => (
            <li key={id}>{nameOf(dots, id)}</li>
          ))}
        </ul>
      )}
      <ul aria-label="What changed" className="mt-3">
        {view.changes.map((change) => (
          <Changed key={change.resource} change={change} />
        ))}
      </ul>
    </Notice>
  );
}

type DemoProps = {
  buckets: string[];
  busy: boolean;
  done: WatchView["madePublic"];
  onOpen: (bucket: string) => void;
};

function Demo({ buckets, busy, done, onOpen }: DemoProps) {
  const [bucket, setBucket] = useState(buckets[0] ?? "");
  return (
    <section aria-labelledby="demo" className="border border-rule px-5 py-4">
      <h3 id="demo" className="text-small text-muted">
        Demo
      </h3>
      {done ? (
        <p role="status" className="max-w-[60ch]">
          <span className="code text-[13px]">{done.resource}</span> is public since <Clock at={done.at} />.
          Nobody told the watch, so it finds out when it looks next.
        </p>
      ) : (
        <>
          <p className="max-w-[60ch]">
            See what happens when somebody opens a bucket to the internet behind Terraform's back. It happens
            only on the emulator.
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            {buckets.length > 1 && (
              <select
                aria-label="Which bucket"
                value={bucket}
                onChange={(event) => setBucket(event.target.value)}
                className={`max-w-xs ${field}`}
              >
                {buckets.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            )}
            <Button look="quiet" disabled={busy} onClick={() => onOpen(bucket)}>
              Make this bucket public
            </Button>
            {buckets.length === 1 && <span className="code text-[13px] text-muted">{bucket}</span>}
          </div>
        </>
      )}
    </section>
  );
}

function Standing({ view, lookedAt, connected }: Omit<ReturnType<typeof useWatch>, "log">) {
  const work = doing(view);
  const seconds = useSeconds(work && !view.judged ? view.startedAt : undefined);
  return (
    <p className="flex flex-wrap items-center gap-x-2.5 text-small">
      <span
        className={`size-2 rounded-full bg-text ${view.ended ? "opacity-50" : "busy"}`}
        aria-hidden="true"
      />
      <span role="status">
        {!connected && !view.ended
          ? "Connection lost. Trying again"
          : (work ?? `Watching on ${view.emulator}`)}
      </span>
      {connected && seconds !== null && (
        <span aria-hidden="true" className="text-muted tabular-nums">
          {seconds} s
        </span>
      )}
      {connected && !work && lookedAt && (
        <span className="text-muted">
          Last looked at <Clock at={lookedAt} />
        </span>
      )}
    </p>
  );
}

type Props = {
  id: string;
  live: ReturnType<typeof useWatch>;
  given: StackView;
  onAgain: () => void;
};

export function Watch({ id, live, given, onAgain }: Props) {
  const { view } = live;
  const { refusal, ask } = useAsk(id);
  const busy = view.wishes.length > 0;
  const there = given.buckets.filter((bucket) => !view.leftOut.some((item) => item.resource === bucket));
  const said = refusal ?? view.refused;
  if (view.ended)
    return (
      <Notice
        title={view.ended.failed ? "The watch stopped" : "The watch has ended"}
        actions={<Button onClick={onAgain}>Watch it again</Button>}
      >
        {view.ended.because}. The emulator and everything on it are gone.
      </Notice>
    );
  return (
    <div className="space-y-6">
      <Standing {...live} />
      {said && (
        <div role="alert">
          <Notice title={said.message}>{said.next_step}</Notice>
        </div>
      )}
      {view.changes.length > 0 && (
        <Seen view={view} dots={view.dots} ask={() => ask("put_back")} busy={busy} />
      )}
      {view.judged && !view.changes.length && there.length > 0 && (
        <Demo
          buckets={there}
          busy={busy}
          done={view.madePublic}
          onOpen={(name) => ask("make_public", name)}
        />
      )}
      <Differences view={view} />
      <Button
        look="quiet"
        onClick={() => ask("stop")}
        disabled={view.wishes.some(({ wish }) => wish === "stop")}
      >
        Stop watching
      </Button>
    </div>
  );
}

function Differences({ view }: { view: WatchView }) {
  const names = view.unproven.map((id) => nameOf(view.dots, id));
  if (!view.judged) return null;
  return (
    <div className="space-y-3 text-small text-muted">
      <p className="max-w-[70ch]">
        The emulator shows which settings are there. It does not decide who may open a file or use a key, so a
        policy that holds here is still only read, not tried out.
      </p>
      {view.added.map((text) => (
        <p key={text}>{text}.</p>
      ))}
      {view.leftOut.length > 0 && (
        <div>
          <p>The emulator could not build these parts, so nobody watches them:</p>
          <ul aria-label="Parts left out" className="list-disc pl-5">
            {view.leftOut.map((item) => (
              <li key={item.resource}>
                <span className="code text-[13px]">{item.resource}</span>: {item.why}
              </li>
            ))}
          </ul>
        </div>
      )}
      {names.length > 0 && (
        <div>
          <p>These checks hold in the code, but the emulator does not show them:</p>
          <ul aria-label="Checks not shown" className="list-disc pl-5">
            {names.map((name) => (
              <li key={name}>{name}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export type Watched = { id: string; log: WatchEvent[] };
