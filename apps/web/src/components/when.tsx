"use client";

import { useSyncExternalStore } from "react";

const never = () => () => {};
const look = new Intl.DateTimeFormat("en", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});

export function When({ at }: { at: string }) {
  const said = useSyncExternalStore(
    never,
    () => look.format(new Date(at)),
    () => "",
  );
  return <time dateTime={at}>{said}</time>;
}
