"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { type Kept, keepRun, Refused, readKept } from "@/api/client";
import { textual } from "./button";
import { useMe } from "./me";

export function Keep({ run }: { run: string }) {
  const { may } = useMe();
  const [stack, setStack] = useState<string | null>(null);
  const [known, setKnown] = useState(false);
  const [said, setSaid] = useState("");

  useEffect(() => {
    let wanted = true;
    const show = (kept: Kept) => {
      if (!wanted) return;
      setStack(kept.stack);
      setKnown(true);
    };
    readKept(run).then(show, () => {});
    return () => {
      wanted = false;
    };
  }, [run]);

  const save = async () => {
    try {
      setStack((await keepRun(run)).stack);
      setSaid("Saved. Pulli checks it again when a tool changes.");
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setSaid(`${error.refusal.message}. ${error.refusal.next_step}`);
    }
  };

  if (!stack && !may("build")) return null;
  if (!known)
    return (
      <span aria-hidden="true" className="invisible">
        Save this stack
      </span>
    );
  return (
    <>
      {stack ? (
        <Link href={`/live/${stack}`} className={`${textual} underline`}>
          Open it in Live
        </Link>
      ) : (
        <button type="button" onClick={save} className={`${textual} underline`}>
          Save this stack
        </button>
      )}
      <p role="status" className="text-small text-muted empty:hidden">
        {said}
      </p>
    </>
  );
}
