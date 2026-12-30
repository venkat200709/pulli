"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { textual } from "./button";
import { Mark } from "./mark";
import { useMe } from "./me";
import { More } from "./more";

const Palette = dynamic(() => import("./palette"), { ssr: false });

const places = [
  { href: "/studio", name: "New request", needs: "try" },
  { href: "/live", name: "Live", needs: "read", member: true },
  { href: "/runs", name: "Runs", needs: "read" },
  { href: "/controls", name: "Controls" },
  { href: "/benchmarks", name: "Benchmarks" },
] as const;
const always = new Set<string>(["/live", "/runs", "/controls"]);

function Menu() {
  const here = usePathname();
  const me = useMe();
  const [open, setOpen] = useState(false);
  const [wanted, setWanted] = useState(false);

  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      setWanted(true);
      setOpen((before) => !before);
    };
    addEventListener("keydown", keys);
    return () => removeEventListener("keydown", keys);
  }, []);

  const show = () => {
    setWanted(true);
    setOpen(true);
  };
  return (
    <nav
      aria-label="Main"
      className="flex grow items-center justify-end gap-3.5 text-small whitespace-nowrap max-sm:dense @min-[40rem]:gap-5 @min-[47rem]:gap-7"
    >
      {places
        .filter((place) => !("needs" in place) || me.may(place.needs))
        .filter((place) => !("member" in place) || !me.trial)
        .map(({ href, name }) => (
          <Link
            key={href}
            href={href}
            aria-current={here === href || here.startsWith(`${href}/`) ? "page" : undefined}
            className={`${textual} aria-[current]:font-semibold ${always.has(href) ? "" : "@max-[40rem]:hidden"}`}
          >
            {name}
          </Link>
        ))}
      <button type="button" aria-keyshortcuts="Control+K Meta+K" onClick={show} className={textual}>
        <span className="@min-[40rem]:hidden">Menu</span>
        <span className="@max-[40rem]:hidden">
          Search{" "}
          <kbd className="dense @max-[47rem]:hidden rounded border border-rule px-1.5 font-sans text-muted">
            Ctrl K
          </kbd>
        </span>
      </button>
      <More />
      {wanted && <Palette open={open} onOpenChange={setOpen} />}
    </nav>
  );
}

type Props = {
  children: ReactNode;
  strip: { drawing?: ReactNode; text: string };
  border: ReactNode;
  name?: string;
  closing?: boolean;
  note?: string | undefined;
};

export function Frame({ children, strip, border, name = "Checks", closing, note }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex min-h-dvh flex-col wide:grid wide:grid-cols-[minmax(0,65fr)_minmax(0,35fr)]">
      <div className="flex min-w-0 grow flex-col">
        <header className="@container flex items-center justify-between gap-4 px-5 pt-8 sm:gap-6 pb-8 sm:px-8 wide:px-14 wide:pt-7 wide:pb-12">
          {note !== undefined ? (
            <>
              <Mark />
              <p className="text-small text-muted">{note}</p>
            </>
          ) : (
            <>
              <Link href="/" aria-label="Pulli, first page">
                <Mark />
              </Link>
              <Menu />
            </>
          )}
        </header>
        <main className="flex grow flex-col">{children}</main>
      </div>
      <aside
        aria-label="Evidence"
        data-closing={closing || undefined}
        className="on-border sticky top-0 -order-1 z-10 bg-border text-text wide:order-none wide:h-dvh"
      >
        <span className="silk" />
        <span className="teeth max-wide:hidden" />
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="relative flex w-full items-center gap-4 px-5 py-2 text-left sm:px-8 wide:hidden"
        >
          {strip.drawing}
          <span className="flex min-h-12 grow items-center font-semibold">{strip.text}</span>
          <span className="text-small text-muted">{open ? "Close" : "Show"}</span>
        </button>
        <section
          aria-label={name}
          tabIndex={0}
          className={`relative px-5 pb-8 sm:px-8 wide:block wide:h-full wide:overflow-y-auto wide:py-7 wide:pr-12 wide:pl-16 max-wide:max-h-[75dvh] max-wide:overflow-y-auto ${open ? "" : "max-wide:hidden"}`}
        >
          {border}
        </section>
        <span className="teeth-below wide:hidden" />
      </aside>
    </div>
  );
}
