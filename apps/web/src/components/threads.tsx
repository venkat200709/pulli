"use client";

import { type RefObject, useLayoutEffect, useState } from "react";

type Thread = { id: string; d: string };
type Drawn = { join: number; threads: Thread[] };

const SAG = 0.45;

function between(from: DOMRect, to: DOMRect): string {
  const [x1, y1, x2, y2] = [from.left, from.top + from.height / 2, to.right, to.top + to.height / 2];
  const bend = (x1 - x2) * SAG;
  return `M${x1} ${y1}C${x1 - bend} ${y1} ${x2 + bend} ${y2} ${x2} ${y2}`;
}

type Props = {
  from: string | null;
  to: string[];
  ends: RefObject<Map<string, HTMLElement>>;
};

export function Threads({ from, to, ends }: Props) {
  const [drawn, setDrawn] = useState<Drawn | null>(null);
  const wanted = to.join(" ");

  useLayoutEffect(() => {
    const start = from ? ends.current.get(from) : null;
    const border = start?.closest("aside");
    if (!start || !border) {
      setDrawn(null);
      return;
    }
    let frame = 0;
    const draw = () => {
      frame = 0;
      const threads = wanted.split(" ").flatMap((id) => {
        const end = ends.current.get(id);
        return end ? [{ id, d: between(start.getBoundingClientRect(), end.getBoundingClientRect()) }] : [];
      });
      setDrawn({ join: border.getBoundingClientRect().left, threads });
    };
    const soon = () => {
      frame ||= requestAnimationFrame(draw);
    };
    draw();
    const sizes = new ResizeObserver(soon);
    sizes.observe(document.body);
    sizes.observe(border);
    addEventListener("scroll", soon, { capture: true, passive: true });
    addEventListener("resize", soon);
    return () => {
      cancelAnimationFrame(frame);
      sizes.disconnect();
      removeEventListener("scroll", soon, { capture: true });
      removeEventListener("resize", soon);
    };
  }, [from, wanted, ends]);

  if (!drawn) return null;
  const sides = [
    { ground: "", clipPath: `inset(0 calc(100% - ${drawn.join}px) 0 0)` },
    { ground: "on-border", clipPath: `inset(0 0 0 ${drawn.join}px)` },
  ];
  return sides.map(({ ground, clipPath }) => (
    <svg
      key={ground}
      aria-hidden="true"
      className={`pointer-events-none fixed inset-0 z-20 h-full w-full max-wide:hidden ${ground}`}
      style={{ clipPath }}
    >
      {drawn.threads.map(({ id, d }) => (
        <path
          key={`${from} ${id}`}
          d={d}
          pathLength={1}
          className="thread"
          fill="none"
          stroke="var(--text)"
          strokeWidth={1.75}
          strokeLinecap="round"
        />
      ))}
    </svg>
  ));
}
