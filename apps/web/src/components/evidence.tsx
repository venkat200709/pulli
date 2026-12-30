"use client";

import { type ReactNode, useState } from "react";
import type { Advice, Library } from "@/api/client";
import type { Borrowed, Shown } from "@/run/view";
import { Section } from "./section";
import { StateMark, stateWord } from "./state-mark";

const borrowedWords = {
  key: {
    title: "The key of",
    text: "It is not part of this stack, so nobody checked who may use it.",
  },
  bucket: { title: "The bucket", text: "It is not part of this stack. Check that its name is right." },
  script: {
    title: "The start-up script of",
    text: "Pulli does not check what a server runs when it starts. Read it yourself.",
  },
};

const resultWord = { pass: "passes", fail: "fails", skip: "was skipped", missing: "gave no result" } as const;

type RowProps = {
  dot: Shown;
  library: Library;
  chosen: boolean;
  onChoose: () => void;
  onLine?: ((line: number) => void) | undefined;
  from?: ((line: number) => string) | undefined;
  risk?: ((dot: Shown) => ReactNode) | undefined;
};

function Row({ dot, library, chosen, onChoose, onLine, from, risk }: RowProps) {
  const control = library.controls.find((item) => item.slug === dot.control);
  const broken = dot.state === "open" || dot.state === "excepted";
  return (
    <li className="border-t border-rule">
      <button
        type="button"
        aria-expanded={chosen}
        onClick={onChoose}
        className="grid w-full grid-cols-[auto_1fr_auto] items-start gap-x-3 py-3 text-left"
      >
        <span className="pt-1">
          <StateMark state={dot.state} />
        </span>
        <span>
          <span className="block font-semibold">{dot.title}</span>
          <span className="block text-small text-muted">
            {dot.state === "excepted" && `${stateWord.excepted}. `}
            {broken ? control?.when_open : <span className="code text-[13px]">{dot.resource}</span>}
          </span>
        </span>
        <span className="code pt-1 text-[13px] text-muted">{dot.number}</span>
      </button>
      {chosen && (
        <div className="pb-4 pl-7 text-small">
          <p>{control?.summary}</p>
          {broken && <p className="code mt-1 text-[13px] text-muted">{dot.resource}</p>}
          <ul className="mt-3 space-y-1">
            {dot.evidence.map((item) => (
              <li
                key={`${item.check}@${item.resource}`}
                className="dense flex items-baseline justify-between gap-3"
              >
                <span>
                  <span className="code text-[13px]">{item.check}</span> {resultWord[item.result]}
                  {item.says && <span className="block text-muted">{item.says}</span>}
                </span>
                {item.line && onLine && from && (
                  <span className="shrink-0 text-right">
                    <button
                      type="button"
                      onClick={() => onLine(item.line ?? 1)}
                      className="underline underline-offset-4"
                    >
                      line {item.line}
                    </button>
                    <span className="block text-muted">{from(item.line)}</span>
                  </span>
                )}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-muted">
            {control?.reviewed_by
              ? `Mapping reviewed by ${control.reviewed_by}`
              : "Mapping not yet reviewed by a person"}
          </p>
          {broken && risk?.(dot)}
        </div>
      )}
    </li>
  );
}

type Unproven = Library["not_visible"][number];

function Unchecked({ items, benchmark, hidden }: { items: Unproven[]; benchmark: string; hidden?: true }) {
  return items.map((item) => (
    <li key={item.slug} className="flex gap-x-3 py-2 text-small">
      {hidden && (
        <span className="pt-0.5">
          <StateMark state="hidden" />
        </span>
      )}
      <span>
        {item.title}
        <span className="block text-muted">{item.why}</span>
      </span>
      <span className="code ml-auto text-[13px] text-muted">{item.numbers[benchmark]}</span>
    </li>
  ));
}

type Props = {
  dots: Shown[];
  advice: Advice[];
  borrowed: Borrowed[];
  library: Library;
  benchmark: string;
  chosen: string | null;
  onChoose: (dot: string | null) => void;
  onLine?: ((line: number) => void) | undefined;
  from?: ((line: number) => string) | undefined;
  risk?: ((dot: Shown) => ReactNode) | undefined;
};

export function Evidence({
  dots,
  advice,
  borrowed,
  library,
  benchmark,
  chosen,
  onChoose,
  onLine,
  from,
  risk,
}: Props) {
  const [all, setAll] = useState(false);
  const order = { open: 0, excepted: 1, unproven: 2, holds: 3 };
  const sorted = [...dots].sort((one, other) => order[one.state] - order[other.state]);
  const listed = all || sorted.length <= 8 ? sorted : sorted.slice(0, 8);
  const kinds = new Set(dots.map((dot) => dot.resource.split(".")[0]));
  const here = (item: Unproven) =>
    benchmark in item.numbers && item.applies_to.some((kind) => kinds.has(kind));
  const hidden = library.not_visible.filter(here);
  const waiting = library.not_covered.filter(here);
  const account = library.not_visible.filter(
    (item) => benchmark in item.numbers && item.applies_to.length === 0,
  );
  return (
    <div>
      <ul aria-label="Checks">
        {listed.map((dot) => (
          <Row
            key={dot.id}
            dot={dot}
            library={library}
            chosen={chosen === dot.id}
            onChoose={() => onChoose(chosen === dot.id ? null : dot.id)}
            onLine={onLine}
            from={from}
            risk={risk}
          />
        ))}
      </ul>
      {listed.length < sorted.length && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className="w-full border-t border-rule py-3 text-left underline underline-offset-4"
        >
          Show {sorted.length - listed.length} more
        </button>
      )}
      <Section title={stateWord.hidden} count={hidden.length + account.length + borrowed.length}>
        {borrowed.map(({ kind, name }) => (
          <li key={`${kind} ${name}`} className="flex gap-x-3 py-2 text-small">
            <span className="pt-0.5">
              <StateMark state="hidden" />
            </span>
            <span>
              {borrowedWords[kind].title} <span className="code text-[13px]">{name}</span>
              <span className="block text-muted">{borrowedWords[kind].text}</span>
            </span>
          </li>
        ))}
        <Unchecked hidden items={hidden} benchmark={benchmark} />
        <li className="py-2 text-small text-muted">
          These concern the whole AWS account, so no stack can prove them.
        </li>
        <Unchecked hidden items={account} benchmark={benchmark} />
      </Section>
      {waiting.length > 0 && (
        <Section title="Not checked by Pulli yet" count={waiting.length}>
          <Unchecked items={waiting} benchmark={benchmark} />
        </Section>
      )}
      {advice.length > 0 && (
        <Section title="Advice that never blocks" count={advice.length}>
          {advice.map((item) => (
            <li
              key={`${item.check}@${item.resource}`}
              className="dense grid grid-cols-[1fr_auto] gap-x-3 py-2 text-small"
            >
              <span>
                {item.name}
                <span className="code block text-[13px] text-muted">{item.resource}</span>
              </span>
              <span className="code text-[13px] text-muted">{item.check}</span>
            </li>
          ))}
        </Section>
      )}
    </div>
  );
}
