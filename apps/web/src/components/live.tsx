"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";
import { type LiveView, read, type Signal, type SourceState, type Stack } from "@/api/client";
import { fromGate, reachOf, reasonOf, standingOf } from "@/live/words";
import { primary } from "./button";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { Notice } from "./notice";
import { Queries } from "./queries";
import { Section } from "./section";
import { Threads } from "./threads";
import { When } from "./when";

const EVERY = 5000;
type Keep = (id: string) => (element: HTMLElement | null) => void;

function Row({ stack, why, keep }: { stack: Stack; why: string | null; keep: Keep }) {
  const reason = reasonOf(stack);
  return (
    <li
      data-touched={why !== null || undefined}
      className="relative flex items-center gap-4 border-t border-rule px-5 py-3 transition-colors duration-150 hover:bg-raised data-touched:bg-raised sm:px-8 wide:px-14"
    >
      <span className="on-border flex size-14 shrink-0 items-center justify-center rounded bg-border">
        <Kolam small run={stack.run} dots={stack.states.map((state, at) => ({ id: String(at), state }))} />
      </span>
      <span className="min-w-0 grow">
        <Link href={`/live/${stack.id}`} className="line-clamp-2 font-semibold after:absolute after:inset-0">
          {stack.name}
        </Link>
        <span className="dense flex flex-wrap gap-x-4 text-small text-muted">
          <span>{standingOf(stack)}</span>
          <span>
            Checked <When at={stack.checked_at} />
          </span>
          {stack.watch && <span className="font-semibold text-text">Being watched</span>}
        </span>
        {reason && <span className="block text-small">{reason}</span>}
        {why && <span className="block text-small font-semibold">{why}</span>}
      </span>
      <span ref={keep(stack.id)} aria-hidden="true" className="h-8 w-px shrink-0" />
    </li>
  );
}

type ItemProps = {
  signal: Signal;
  stacks: Stack[];
  source: SourceState | undefined;
  chosen: boolean;
  onChoose: () => void;
  keep: Keep;
};

function Item({ signal, stacks, source, chosen, onChoose, keep }: ItemProps) {
  const nameOf = (id: string) => stacks.find((stack) => stack.id === id)?.name ?? id;
  return (
    <li className="border-t border-rule">
      <button
        type="button"
        ref={keep(`signal-${signal.id}`)}
        aria-expanded={chosen}
        onClick={onChoose}
        className="block w-full py-3 text-left"
      >
        <span className="dense flex justify-between gap-4 text-small text-muted">
          <span>{source?.title}</span>
          <span className="shrink-0">
            {!signal.published && "Found "}
            <When at={signal.at} />
          </span>
        </span>
        <span className="block font-semibold break-words">{signal.title}</span>
        <span className="block text-small text-muted">{reachOf(signal)}</span>
      </button>
      {chosen && (
        <div className="space-y-3 pb-4 text-small">
          {signal.summary && (
            <p>
              {signal.summary}
              <span className="block text-muted">Summed up by {signal.summary_by}. It does not judge.</span>
            </p>
          )}
          {signal.touches.length > 0 && (
            <ul aria-label="Stacks that it touches" className="space-y-2">
              {signal.touches.map(({ stack, why }) => (
                <li key={stack}>
                  <Link href={`/live/${stack}`} className="line-clamp-2 underline underline-offset-4">
                    {nameOf(stack)}
                  </Link>
                  <span className="text-muted">{why}</span>
                </li>
              ))}
            </ul>
          )}
          <a
            href={signal.link}
            target="_blank"
            rel="noreferrer"
            className="inline-block underline underline-offset-4"
          >
            {fromGate(signal) ? "Open the pull request" : "Read it at the source"}
          </a>
        </div>
      )}
    </li>
  );
}

const often = (minutes: number) => (minutes < 60 ? `Every ${minutes} minutes` : "Once a day");

function Sources({ sources }: { sources: SourceState[] }) {
  return (
    <Section title="Where this comes from" count={sources.length}>
      {sources.map((source) => (
        <li key={source.name} className="py-2 text-small">
          <a href={source.page} target="_blank" rel="noreferrer" className="underline underline-offset-4">
            {source.title}
          </a>
          <span className="block text-muted">
            {source.told ? "GitHub tells Pulli" : often(source.every_minutes)}.{" "}
            {source.worked_at ? (
              <>
                Last {source.told ? "heard" : "read"} <When at={source.worked_at} />
              </>
            ) : source.told ? (
              "Nothing heard yet"
            ) : (
              "Not read yet"
            )}
          </span>
          {source.trouble && <span className="block font-semibold">{source.trouble}</span>}
        </li>
      ))}
    </Section>
  );
}

function Down({ sources, all }: { sources: SourceState[]; all: number }) {
  const [first] = sources;
  if (!first) return null;
  return (
    <p className="mb-4 text-small font-semibold">
      {sources.length > 1 ? (
        <>
          {sources.length} of {all} sources cannot be read.{" "}
          {sources.some((source) => source.worked_at)
            ? "What they said last is shown"
            : "Pulli tries again soon"}
        </>
      ) : (
        <>
          {first.title} cannot be read. {first.trouble}.{" "}
          {first.worked_at ? (
            <>
              What it said on <When at={first.worked_at} /> is shown
            </>
          ) : (
            "Pulli tries again soon"
          )}
        </>
      )}
      .
    </p>
  );
}

function heading({ signals, reading, stacks }: LiveView): string {
  if (!reading) return "Reading the news is switched off";
  if (!signals.length) return "No signals yet";
  const touching = signals.filter((signal) => signal.touches.length).length;
  if (!touching) return stacks.length ? "No saved stack is affected" : "What is new";
  return touching === 1 ? "1 signal touches your stacks" : `${touching} signals touch your stacks`;
}

function Live({ first }: { first: LiveView }) {
  const [chosen, setChosen] = useState<number | null>(null);
  const ends = useRef(new Map<string, HTMLElement>());
  const { data, isError } = useQuery({
    queryKey: ["live"],
    queryFn: () => read<LiveView>("stacks"),
    initialData: first,
    refetchInterval: EVERY,
  });
  const { stacks, signals, sources } = data;
  const signal = signals.find((item) => item.id === chosen);
  const why = new Map(signal?.touches.map((touch) => [touch.stack, touch.why]));
  const down = sources.filter((source) => source.trouble);
  const keep: Keep = (id) => (element) => {
    if (element) ends.current.set(id, element);
    else ends.current.delete(id);
  };
  const said = heading(data);
  const open = stacks.filter((stack) => !stack.closed).length;

  return (
    <Frame
      name="Signals"
      strip={{ text: said }}
      border={
        <>
          <h2 aria-live="polite" className="wide pt-4 pb-2 text-title wide:pt-16">
            {said}
          </h2>
          <p className="mb-6 text-small text-muted">
            A signal never opens a line by itself. Only a check does.
          </p>
          <Down sources={down} all={sources.length} />
          {signals.length > 0 && (
            <ul aria-label="Signals" className="mb-8 border-b border-rule">
              {signals.map((item) => (
                <Item
                  key={item.id}
                  signal={item}
                  stacks={stacks}
                  source={sources.find((source) => source.name === item.source)}
                  chosen={item.id === chosen}
                  onChoose={() => setChosen(item.id === chosen ? null : item.id)}
                  keep={keep}
                />
              ))}
            </ul>
          )}
          <Sources sources={sources} />
        </>
      }
    >
      <div className="px-5 pb-6 sm:px-8 wide:px-14">
        <h1 className="wide text-large sm:text-display">Live</h1>
        <p className="mt-2 max-w-[60ch] text-muted">
          {open
            ? `${open} of ${stacks.length} saved ${stacks.length === 1 ? "stack is" : "stacks are"} open.`
            : "Pulli checks every saved stack again when Checkov, Terraform or its own checks change."}
        </p>
      </div>
      {isError && (
        <div className="px-5 pb-6 sm:px-8 wide:px-14">
          <Notice title="Pulli is not answering">This page shows what it last said.</Notice>
        </div>
      )}
      {stacks.length > 0 ? (
        <ul aria-label="Saved stacks" className="border-b border-rule">
          {stacks.map((stack) => (
            <Row key={stack.id} stack={stack} why={why.get(stack.id) ?? null} keep={keep} />
          ))}
        </ul>
      ) : (
        <div className="px-5 sm:px-8 wide:px-14">
          <p>No stack is saved yet. Open a finished run and choose “Save this stack”.</p>
          <Link href="/runs?found=closed" className={`mt-4 ${primary}`}>
            Pick a finished run
          </Link>
        </div>
      )}
      <Threads
        from={signal ? `signal-${signal.id}` : null}
        to={signal?.touches.map((touch) => touch.stack) ?? []}
        ends={ends}
      />
    </Frame>
  );
}

export function LivePage(props: { first: LiveView }) {
  return (
    <Queries>
      <Live {...props} />
    </Queries>
  );
}
