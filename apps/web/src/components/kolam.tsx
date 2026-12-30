"use client";

import { kolam } from "@pulli/kolam";
import { seedOf } from "@pulli/kolam/seed";
import { type CSSProperties, useMemo } from "react";
import type { State } from "@/run/view";

type Props = {
  run: string;
  dots: { id: string; state: State }[];
  label?: string;
  selected?: string | null;
  small?: boolean;
  closing?: boolean;
};

const curve = (pts: number[][]) => `C${pts[1]} ${pts[2]} ${pts[3]}`;

export function Kolam({ run, dots, label, selected, small, closing }: Props) {
  const count = dots.length;
  const drawn = useMemo(() => {
    const { dots: places, arcs } = kolam(count, seedOf(run));
    const turns = new Map<number, number>();
    const ranks = new Map<number, number>();
    const drawnArcs = arcs.map((arc) => {
      const turn = turns.get(arc.dot) ?? 0;
      turns.set(arc.dot, turn + 1);
      if (!ranks.has(arc.dot)) ranks.set(arc.dot, ranks.size);
      return { dot: arc.dot, turn, rank: ranks.get(arc.dot) ?? 0, d: `M${arc.pts[0]}${curve(arc.pts)}` };
    });
    const xs = places.map(([x]) => x);
    const ys = places.map(([, y]) => y);
    const [left, top] = [Math.min(...xs) - 0.75, Math.min(...ys) - 0.75];
    const [width, height] = [Math.max(...xs) + 0.75 - left, Math.max(...ys) + 0.75 - top];
    const loop = arcs.length ? `M${arcs[0]?.pts[0]}${arcs.map((arc) => curve(arc.pts)).join("")}Z` : "";
    return { places, arcs: drawnArcs, box: `${left} ${top} ${width} ${height}`, width, height, loop };
  }, [count, run]);

  const pause = Math.min(90, 700 / Math.max(count, 1));
  const size = small ? undefined : { width: `min(100%, ${Math.round(drawn.width * 120)}px)` };
  return (
    <svg
      viewBox={drawn.box}
      role="img"
      aria-label={label}
      aria-hidden={!label}
      data-closing={closing || undefined}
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
}
