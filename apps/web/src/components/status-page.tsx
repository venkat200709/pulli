"use client";

import { useQuery } from "@tanstack/react-query";
import { read, type Status } from "@/api/client";
import {
  headline,
  lineOf,
  nameOf,
  type PartState,
  shareOf,
  silent,
  stateOf,
  ticksOf,
  wordOf,
} from "@/status/words";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { Queries } from "./queries";
import { StateMark } from "./state-mark";
import { When } from "./when";

const EVERY = 30_000;

function Days({ part, today }: { part: PartState; today: Date }) {
  const share = shareOf(part);
  if (!share) return null;
  return (
    <span className="mt-2 block">
      <svg viewBox="0 0 90 1" aria-hidden="true" className="block w-full max-w-xl text-text">
        {ticksOf(part, today).map(({ day, held }, at) => {
          const whole = held === 1;
          return (
            <circle
              key={day}
              cx={at + 0.5}
              cy={0.5}
              r={held === null ? 0.1 : whole ? 0.32 : 0.28}
              fill={held === null || whole ? "currentColor" : "none"}
              stroke={held === null || whole ? "none" : "currentColor"}
              strokeWidth={0.16}
              opacity={held === null ? 0.45 : 1}
            >
              <title>{day}</title>
            </circle>
          );
        })}
      </svg>
      <span className="dense mt-1 block text-small text-muted">{share}</span>
    </span>
  );
}

function Shown({ first }: { first: Status }) {
  const { data, isError } = useQuery({
    queryKey: ["status"],
    queryFn: () => read<Status>("status"),
    initialData: first,
    refetchInterval: EVERY,
    retry: false,
  });
  const now = isError ? { ...silent, at: data.at } : data;
  const title = headline(now);
  const dots = now.parts.map((part) => ({ id: part.part, state: stateOf(part) }));
  return (
    <Frame
      name="What the status means"
      strip={{ drawing: <Kolam small run="status" dots={dots} />, text: title }}
      border={
        <>
          <div className="py-8 wide:pt-16">
            <Kolam run="status" dots={dots} label={title} />
          </div>
          <h2 className="wide text-title">One dot for each part</h2>
          <p className="mt-2 text-muted">
            Pulli asks every part of itself once a minute whether it still answers. The line closes when all
            of them do.
          </p>
          <p className="mt-4 text-muted">
            In the rows, a full point is a day on which the part always answered. A ring is a day on which it
            sometimes did not. A small point is a day on which nobody looked.
          </p>
        </>
      }
    >
      <div className="px-5 pb-8 sm:px-8 wide:px-14">
        <h1 className="wide text-large sm:text-display" aria-live="polite">
          {title}
        </h1>
        {now.at && (
          <p className="mt-3 text-muted">
            Looked at <When at={now.at} />
          </p>
        )}
      </div>
      <ul className="pb-16">
        {now.parts.map((part) => (
          <li key={part.part} className="flex gap-4 border-t border-rule px-5 py-4 sm:px-8 wide:px-14">
            <span className="mt-1">
              <StateMark state={stateOf(part)} word={wordOf(part)} />
            </span>
            <span className="min-w-0 grow">
              <span className="block font-semibold">{nameOf(part)}</span>
              <span className="block text-small">{lineOf(part)}</span>
              {now.at && <Days part={part} today={new Date(now.at)} />}
            </span>
          </li>
        ))}
      </ul>
    </Frame>
  );
}

export const StatusPage = ({ first }: { first: Status }) => (
  <Queries>
    <Shown first={first} />
  </Queries>
);
