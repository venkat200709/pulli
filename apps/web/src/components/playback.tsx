"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useRef, useState } from "react";
import type { Film } from "@/run/film";
import { spent } from "@/run/replay";
import { headline } from "@/run/view";
import { textual } from "./button";
import { useClosing } from "./closing";
import { Kolam } from "./kolam";
import { Listing } from "./listing";

const LONGEST_FRAME = 100;
const day = new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" });

function usePlayback({ beats }: Film) {
  const last = beats.length - 1;
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(true);
  const time = useRef(0);

  useEffect(() => {
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    time.current = beats[last]?.at ?? 0;
    setPlaying(false);
    setIndex(last);
  }, [beats, last]);

  useEffect(() => {
    if (!playing) return;
    let before = performance.now();
    let frame = 0;
    const step = (now: number) => {
      time.current += Math.min(Math.max(0, now - before), LONGEST_FRAME);
      before = now;
      const reached = beats.findLastIndex((beat) => beat.at <= time.current);
      setIndex(Math.max(0, reached));
      if (reached === last) setPlaying(false);
      else frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [playing, beats, last]);

  const toggle = () => {
    if (!playing && index === last) {
      time.current = 0;
      setIndex(0);
    }
    setPlaying(!playing);
  };
  return { index, over: index === last, playing, toggle };
}

type Props = { film: Film; top: ReactNode; lead: ReactNode; children: ReactNode };

export function Playback({ film, top, lead, children }: Props) {
  const { index, over, playing, toggle } = usePlayback(film);
  const beat = film.beats[index];
  const scene = film.scenes[beat?.scene ?? 0];
  const closing = useClosing(over ? film.outcome : null);
  if (!beat || !scene) return null;
  const dots = film.dots.map((dot, at) => ({ ...dot, state: beat.states[at] ?? "unproven" }));
  const said = headline(dots, []);
  const started = beat.states.some((state) => state !== "unproven");

  const facts = (
    <span className="block text-small text-muted">
      A real run from {day.format(new Date(film.day))}, written by{" "}
      <span className="whitespace-nowrap">{film.model}</span>. It took {spent(film.seconds * 1000)}. The waits
      are shortened here.
    </span>
  );

  return (
    <div className="min-h-dvh wide:grid wide:grid-cols-[minmax(0,65fr)_minmax(0,35fr)] wide:grid-rows-[auto_1fr]">
      {top}
      <aside
        aria-label="A recorded run"
        data-closing={closing || undefined}
        className="on-border relative bg-border text-text wide:sticky wide:top-0 wide:col-start-2 wide:row-span-2 wide:row-start-1 wide:h-dvh"
      >
        <span className="silk" />
        <span className="teeth max-wide:hidden" />
        <div className="relative flex flex-col px-5 pt-3 pb-5 sm:px-8 wide:h-full wide:overflow-y-auto wide:py-7 wide:pr-12 wide:pl-16">
          <p className="flex justify-between gap-4 text-small text-muted">
            <span>
              Recorded run <span className="code text-[14px]">{film.run}</span>
            </span>
            <span>{scene.name}</span>
          </p>
          <div className="py-4 max-wide:[&_svg]:max-h-[24dvh] wide:py-10">
            <Kolam run={film.run} dots={dots} label={said} closing={closing} grain />
          </div>
          <h2 className="wide text-title">{started ? said : `${dots.length} checks to pass`}</h2>
          <p className="mt-1 min-h-[2lh] text-muted">{beat.says}</p>
          <div className="mt-2 flex items-center gap-x-6 text-small wide:mt-4">
            <button
              type="button"
              onClick={toggle}
              className="rounded border border-text px-4 py-1.5 font-semibold transition-colors duration-150 hover:bg-raised"
            >
              {playing ? "Pause" : over ? "Play again" : "Play"}
            </button>
            <Link href={`/recorded/${film.run}`} className={`${textual} underline`}>
              Look inside this run
            </Link>
          </div>
          <div className="mt-auto pt-8 max-wide:hidden">{facts}</div>
        </div>
        <span className="teeth-below wide:hidden" />
      </aside>
      <main className="min-w-0 wide:col-start-1">
        {lead}
        <figure className="mt-10">
          <figcaption className="px-5 pb-4 sm:px-8 wide:px-14">
            <span className="block text-small text-muted">What was asked for</span>
            <span className="block text-lead">{film.request}</span>
            <span className="block pt-2 wide:hidden">{facts}</span>
          </figcaption>
          <Listing scene={scene} shown={beat.shown} marked={beat.marked} follows={playing || index === 0} />
        </figure>
        {children}
      </main>
    </div>
  );
}
