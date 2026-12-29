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

export function When({ at }: { at: string }) {
  const said = useSyncExternalStore(
    never,
    () => here.format(new Date(at)),
    () => utc.format(new Date(at)),
  );
  return <time dateTime={at}>{said}</time>;
}
