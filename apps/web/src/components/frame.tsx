"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";
import { Mark } from "./mark";
import { ThemeSwitch } from "./theme-switch";

type Props = {
  children: ReactNode;
  strip: { drawing: ReactNode; text: string };
  border: ReactNode;
  closing?: boolean;
  startOver?: boolean;
};

export function Frame({ children, strip, border, closing, startOver }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex min-h-dvh flex-col wide:grid wide:grid-cols-[minmax(0,65fr)_minmax(0,35fr)]">
      <div className="flex min-w-0 grow flex-col">
        <header className="flex items-center justify-between gap-6 px-5 pt-8 pb-8 sm:px-8 wide:px-14 wide:pt-7 wide:pb-12">
          <Link href="/" aria-label="Pulli, start page">
            <Mark />
          </Link>
          <nav aria-label="Main" className="flex items-center gap-6 text-small">
            {startOver && (
              <Link href="/" className="underline-offset-4 hover:underline">
                New request
              </Link>
            )}
            <ThemeSwitch />
          </nav>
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
          <span className="grow font-semibold">{strip.text}</span>
          <span className="text-small text-muted">{open ? "Close" : "Show"}</span>
        </button>
        <section
          aria-label="Checks"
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
