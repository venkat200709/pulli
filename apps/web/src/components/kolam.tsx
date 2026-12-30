"use client";

import { kolam } from "@pulli/kolam";
import { seedOf } from "@pulli/kolam/seed";
import { type CSSProperties, useEffect, useMemo, useRef, useState } from "react";
import type { Flour } from "@/run/flour";
import type { State } from "@/run/view";

type Props = {
  run: string;
  dots: { id: string; state: State }[];
  label?: string;
  selected?: string | null;
  small?: boolean;
  closing?: boolean;
  grain?: boolean;
};

const curve = (pts: number[][]) => `C${pts[1]} ${pts[2]} ${pts[3]}`;

export function Kolam({ run, dots, label, selected, small, closing, grain }: Props) {
  const count = dots.length;
  const pause = Math.min(90, 700 / Math.max(count, 1));
  const drawn = useMemo(() => {
    const { dots: places, arcs } = kolam(count, seedOf(run));
    const turns = new Map<number, number>();
    const ranks = new Map<number, number>();
    const drawnArcs = arcs.map((arc) => {
      const turn = turns.get(arc.dot) ?? 0;
      turns.set(arc.dot, turn + 1);
      if (!ranks.has(arc.dot)) ranks.set(arc.dot, ranks.size);
      const rank = ranks.get(arc.dot) ?? 0;
      return { dot: arc.dot, turn, rank, pts: arc.pts, d: `M${arc.pts[0]}${curve(arc.pts)}` };
    });
    const xs = places.map(([x]) => x);
    const ys = places.map(([, y]) => y);
    const [left, top] = [Math.min(...xs) - 0.75, Math.min(...ys) - 0.75];
    const [width, height] = [Math.max(...xs) + 0.75 - left, Math.max(...ys) + 0.75 - top];
    const loop = arcs.length ? `M${arcs[0]?.pts[0]}${arcs.map((arc) => curve(arc.pts)).join("")}Z` : "";
    return { places, arcs: drawnArcs, frame: { left, top, width, height }, loop };
  }, [count, run]);
  const { left, top, width, height } = drawn.frame;

  const drawing = useRef<SVGSVGElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [layer, setLayer] = useState<Flour | null>(null);
  const [closed, setClosed] = useState(false);
  if (closing && !closed) setClosed(true);
  const floured = !small && (grain || closed);
  useEffect(() => {
    if (!floured || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let made: Flour | null = null;
    let over = false;
    import("@/run/flour").then(({ flour }) => {
      if (over || !canvas.current || !drawing.current) return;
      const lost = () => setLayer(null);
      made = flour(canvas.current, drawing.current, drawn.arcs, drawn.frame, pause / 1000, lost);
      setLayer(made);
    });
    return () => {
      over = true;
      made?.end();
      setLayer(null);
    };
  }, [floured, drawn, pause]);
  const held = dots.map((dot) => (dot.state === "holds" ? "1" : "0")).join("");
  useEffect(() => layer?.draw([...held].map((state) => state === "1")), [layer, held]);
  useEffect(() => {
    if (closing) layer?.close();
  }, [layer, closing]);

  const size = small ? undefined : { width: `min(100%, ${Math.round(width * 120)}px)` };
  const picture = (
    <svg
      ref={drawing}
      viewBox={`${left} ${top} ${width} ${height}`}
      role="img"
      aria-label={label}
      aria-hidden={!label}
      data-closing={closing || undefined}
      data-grain={layer ? "" : undefined}
      className={small ? "h-12 w-12" : "mx-auto block max-h-[46vh]"}
      style={size}
    >
      {!small && (
        <filter id="flour" x="-5%" y="-5%" width="110%" height="110%">
          <feTurbulence type="fractalNoise" baseFrequency="45" numOctaves="2" seed="4" />
          <feDisplacementMap in="SourceGraphic" scale="0.055" xChannelSelector="R" yChannelSelector="G" />
        </filter>
      )}
      <g
        fill="none"
        stroke="var(--text)"
        strokeWidth={small ? 0.13 : 0.085}
        strokeLinecap="round"
        filter={small ? undefined : "url(#flour)"}
      >
        {drawn.arcs.map(({ dot, turn, rank, d }) => (
          <path
            key={d}
            d={d}
            pathLength={1}
            className="arc"
            data-on={dots[dot]?.state === "holds" || undefined}
            style={{ "--turn": turn, "--wait": `${Math.round(rank * pause)}ms` } as CSSProperties}
          />
        ))}
      </g>
      {!small && (
        <path
          d={drawn.loop}
          pathLength={1}
          className="light"
          fill="none"
          stroke="#fff"
          strokeWidth={0.16}
          strokeLinecap="round"
        />
      )}
      {drawn.places.map(([cx, cy], index) => {
        const dot = dots[index];
        const open = dot?.state === "open";
        const excepted = dot?.state === "excepted";
        const fill =
          open || excepted ? "var(--open)" : dot?.state === "holds" ? "var(--holds)" : "var(--muted)";
        return (
          <g key={dot?.id ?? index}>
            {open && (
              <circle
                cx={cx}
                cy={cy}
                r={0.19}
                fill="none"
                stroke="var(--open)"
                strokeWidth={small ? 0.08 : 0.045}
              />
            )}
            {excepted && (
              <path
                d={`M${cx - 0.19} ${cy + 0.19}l.38-.38`}
                stroke="var(--open)"
                strokeWidth={small ? 0.08 : 0.045}
                strokeLinecap="round"
              />
            )}
            {selected && dot?.id === selected && (
              <circle cx={cx} cy={cy} r={0.29} fill="none" stroke="var(--text)" strokeWidth={0.025} />
            )}
            <circle cx={cx} cy={cy} r={small ? 0.1 : 0.075} fill={fill} />
          </g>
        );
      })}
    </svg>
  );
  if (small) return picture;
  return (
    <div className="relative">
      {picture}
      {floured && <canvas ref={canvas} key={`${run} ${count}`} className="flour" />}
    </div>
  );
}
