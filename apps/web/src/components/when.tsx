"use client";

import { useSyncExternalStore } from "react";

const never = () => () => {};
const parts = {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
} as const;
const here = new Intl.DateTimeFormat("en-GB", parts);
const utc = new Intl.DateTimeFormat("en-GB", { ...parts, timeZone: "UTC" });

const second = { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false } as const;
const clockHere = new Intl.DateTimeFormat("en-GB", second);
const clockUtc = new Intl.DateTimeFormat("en-GB", { ...second, timeZone: "UTC" });

type Shape = { near: Intl.DateTimeFormat; far: Intl.DateTimeFormat };

function Moment({ at, near, far }: { at: string } & Shape) {
  const said = useSyncExternalStore(
    never,
    () => near.format(new Date(at)),
    () => far.format(new Date(at)),
  );
  return <time dateTime={at}>{said}</time>;
}

export const When = ({ at }: { at: string }) => <Moment at={at} near={here} far={utc} />;
export const Clock = ({ at }: { at: string }) => <Moment at={at} near={clockHere} far={clockUtc} />;
