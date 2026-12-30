"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { textual } from "./button";
import { Mark } from "./mark";
import { useTheme } from "./theme";

const Palette = dynamic(() => import("./palette"), { ssr: false });

const places = [
  { href: "/", name: "New request" },
  { href: "/live", name: "Live" },
  { href: "/runs", name: "Runs" },
  { href: "/controls", name: "Controls" },
  { href: "/benchmarks", name: "Benchmarks" },
];
const onPhone = new Set(["/live", "/runs", "/controls"]);

function Menu() {
  const here = usePathname();
  const theme = useTheme();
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
      className="flex grow items-center justify-end gap-3.5 text-small max-sm:dense sm:gap-7"
    >
      {places.map(({ href, name }) => (
        <Link
          key={href}
          href={href}
          aria-current={here === href || (href !== "/" && here.startsWith(`${href}/`)) ? "page" : undefined}
          className={`${textual} aria-[current]:font-semibold ${onPhone.has(href) ? "" : "max-sm:hidden"}`}
        >
          {name}
        </Link>
      ))}
      <button type="button" aria-keyshortcuts="Control+K Meta+K" onClick={show} className={textual}>
        <span className="sm:hidden">Menu</span>
        <span className="max-sm:hidden">
          Search <kbd className="dense rounded border border-rule px-1.5 font-sans text-muted">Ctrl K</kbd>
        </span>
      </button>
      <button
        type="button"
        onClick={theme.change}
        className={`${textual} max-sm:hidden ${theme.known ? "" : "invisible"}`}
      >
        {theme.name}
      </button>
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
  shared?: boolean;
};

export function Frame({ children, strip, border, name = "Checks", closing, shared }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex min-h-dvh flex-col wide:grid wide:grid-cols-[minmax(0,65fr)_minmax(0,35fr)]">
      <div className="flex min-w-0 grow flex-col">
        <header className="flex items-center justify-between gap-4 px-5 pt-8 sm:gap-6 pb-8 sm:px-8 wide:px-14 wide:pt-7 wide:pb-12">
          {shared ? (
            <>
              <Mark />
              <p className="text-small text-muted">A shared run. You can read it, not change it</p>
            </>
          ) : (
            <>
              <Link href="/" aria-label="Pulli, start page">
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
