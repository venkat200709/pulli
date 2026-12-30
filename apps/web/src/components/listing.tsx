"use client";

import { memo, useEffect, useRef } from "react";
import type { Scene } from "@/run/film";
import { wordsOf } from "@/run/paint";

const ROW = 25;
const colour = {
  word: "text-(--code-word)",
  string: "text-(--code-string)",
  value: "text-(--code-value)",
  comment: "text-muted",
};
type State = "holds" | "open";
type LineProps = { text: string; number: number; state: State | undefined; title: string; fresh: boolean };

const Line = memo(function Line({ text, number, state, title, fresh }: LineProps) {
  return (
    <div className={`flex h-[25px] w-max min-w-full ${fresh ? "bg-raised" : ""}`}>
      <span aria-hidden="true" className="flex w-9 shrink-0 items-center justify-end pr-2">
        {state === "holds" && <span title={title} className="size-[9px] rounded-full bg-holds" />}
        {state === "open" && <span title={title} className="size-3 rounded-full border-2 border-open" />}
      </span>
      <span aria-hidden="true" className="w-9 shrink-0 pr-1 text-right text-muted">
        {number}
      </span>
      <span className="pr-6 pl-3 whitespace-pre">
        {wordsOf(text).map(({ at, text: part, kind }) => (
          <span key={at} className={kind ? colour[kind] : undefined}>
            {part}
          </span>
        ))}
      </span>
    </div>
  );
});

type Props = { scene: Scene; shown: number; marked: boolean; follows: boolean };

export function Listing({ scene, shown, marked, follows }: Props) {
  const box = useRef<HTMLElement>(null);
  const held = useRef(false);
  const lines = scene.code
    .slice(0, shown)
    .split("\n")
    .map((text, at) => ({ number: at + 1, text }));
  const writing = shown < scene.code.length;
  const marks = marked ? new Map(scene.marks.map((mark) => [mark.line, mark])) : null;
  const first = scene.changed[0] ?? (marked ? scene.marks.find((mark) => mark.state === "open")?.line : 1);
  const row = writing ? lines.length : (first ?? null);

  useEffect(() => {
    if (!follows) held.current = false;
  }, [follows]);
  useEffect(() => {
    const view = box.current;
    if (!view || !follows || held.current || row === null) return;
    view.scrollTop = row * ROW - view.clientHeight + (writing ? 2 * ROW : 0.7 * view.clientHeight);
  }, [row, writing, follows]);

  const hold = () => {
    held.current = true;
  };
  return (
    <section
      ref={box}
      aria-label={`main.tf, ${scene.name.toLowerCase()}`}
      tabIndex={0}
      onWheel={hold}
      onTouchMove={hold}
      onKeyDown={hold}
      className="code h-[min(56dvh,30rem)] overflow-auto bg-deep py-4 text-[14px] leading-[25px] sm:text-[15px]"
    >
      {lines.map(({ number, text }) => {
        const mark = marks?.get(number);
        return (
          <Line
            key={`${scene.name} ${number}`}
            text={text}
            number={number}
            state={mark?.state}
            title={mark?.title ?? ""}
            fresh={scene.changed.includes(number)}
          />
        );
      })}
    </section>
  );
}
