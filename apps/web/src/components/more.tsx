"use client";

import Link from "next/link";
import { useId } from "react";
import { type Command, usePlace } from "@/workspace/place";
import { roleName } from "@/workspace/words";
import { textual } from "./button";
import { useMe } from "./me";
import { useTheme } from "./theme";

const row = "block w-full rounded-sm px-3 py-2 text-left hover:bg-raised";

export const pages = (member: boolean) => [
  ...(member ? [{ href: "/workspace", name: "Workspace" }] : []),
  { href: "/recorded", name: "Recorded runs" },
  { href: "/status", name: "Status" },
  { href: "/about", name: "About Pulli" },
];

function Choice({ name, run }: Command) {
  return (
    <li>
      <button type="button" onClick={run} className={row}>
        {name}
      </button>
    </li>
  );
}

export function More() {
  const id = useId();
  const me = useMe();
  const theme = useTheme();
  const place = usePlace();
  if (me.sign_in && !me.login)
    return (
      <a href="/sign-in" className={textual}>
        Sign in
      </a>
    );
  return (
    <div className="@max-[40rem]:hidden">
      <button type="button" popoverTarget={id} className={`${textual} block max-w-32 truncate`}>
        {me.login ?? "More"}
      </button>
      <div
        id={id}
        popover="auto"
        className="below w-64 [position-area:bottom_span-left] max-w-[92vw] rounded border border-text bg-body p-1.5 text-text"
      >
        {me.role && me.sign_in && (
          <p className="px-3 py-2 text-small text-muted">
            {roleName[me.role]} of {me.workspace_name}
          </p>
        )}
        <ul>
          {pages(me.trial === null).map(({ href, name }) => (
            <li key={href}>
              <Link href={href} className={row}>
                {name}
              </Link>
            </li>
          ))}
          {place.others.map((other) => (
            <Choice key={other.name} {...other} />
          ))}
          {theme.known && <Choice name={theme.name} run={theme.change} />}
          {place.leave.map((way) => (
            <Choice key={way.name} {...way} />
          ))}
        </ul>
      </div>
    </div>
  );
}
