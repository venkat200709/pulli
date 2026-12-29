"use client";

import { animate } from "motion";
import { useEffect, useRef, useState } from "react";
import { indexAt, spent, type Track } from "@/run/replay";
import { dotsIn, headline, missingIn, roundName } from "@/run/view";
import { Button } from "./button";

type Props = { track: Track; onSeek: (index: number) => void; onClose: () => void };

export default function Replay({ track, onSeek, onClose }: Props) {
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(true);
  const from = useRef(0);
  const index = indexAt(track, time);

  useEffect(() => onSeek(index), [index, onSeek]);

  useEffect(() => {
    if (!playing) return;
    const start = from.current >= track.total ? 0 : from.current;
    const motion = animate(start, track.total, {
      duration: (track.total - start) / 1000,
      ease: "linear",
      onUpdate: (now) => {
        from.current = now;
        setTime(now);
      },
      onComplete: () => setPlaying(false),
    });
    return () => motion.stop();
  }, [playing, track]);

  const seek = (to: number) => {
    setPlaying(false);
    from.current = to;
    setTime(to);
  };
  const view = track.views[index];
  const round = view?.rounds.findLast((item) => item.code !== null || item.text);
  const said = view ? headline(dotsIn(view, round), missingIn(view, round)) : "";
  const since = track.since[index] ?? 0;

  return (
    <section
      aria-label="Replay"
      className="sticky bottom-0 z-10 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-rule bg-body px-5 py-3 sm:px-8 wide:px-14"
    >
      <Button onClick={() => setPlaying(!playing)}>
        {playing ? "Pause" : index >= track.at.length - 1 ? "Play again" : "Play"}
      </Button>
      <div className="relative min-w-40 grow">
        <input
          type="range"
          aria-label="Place in the run"
          aria-valuetext={`${spent(since)} into the run. ${said}`}
          min={0}
          max={track.total}
          step={track.total / 500}
          value={time}
          onChange={(event) => seek(Number(event.target.value))}
          className="scrubber block w-full"
        />
        {track.marks.map((mark) => (
          <span
            key={mark.round}
            title={`${roundName(mark.round, view?.given)} checked`}
            className="pointer-events-none absolute top-0 h-1.5 w-0.5 bg-text"
            style={{ left: `calc(9px + (100% - 18px) * ${mark.at / track.total})` }}
          />
        ))}
      </div>
      <p className="dense min-w-0 text-small tabular-nums max-sm:grow max-sm:basis-44">
        {spent(since)} of {spent(track.since.at(-1) ?? 0)}
        <span className="block text-muted">A recorded run. Waits are shortened</span>
      </p>
      <Button look="quiet" onClick={onClose}>
        End replay
      </Button>
    </section>
  );
}
