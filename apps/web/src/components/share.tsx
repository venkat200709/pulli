"use client";

import { Popover } from "@base-ui/react/popover";
import { useState } from "react";
import { Refused, readShare, type Share as Shared, startSharing, stopSharing } from "@/api/client";
import { Button, field, textual } from "./button";

export function Share({ run }: { run: string }) {
  const [token, setToken] = useState<string | null>(null);
  const [said, setSaid] = useState("");
  const link = token && `${location.origin}/shared/${token}`;

  const work = async (ask: (run: string) => Promise<Shared>, then = "") => {
    setSaid("");
    try {
      setToken((await ask(run)).token ?? null);
      setSaid(then);
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setSaid(`${error.refusal.message}. ${error.refusal.next_step}`);
    }
  };
  const copy = async () => {
    await navigator.clipboard.writeText(link ?? "");
    setSaid("Copied");
  };

  return (
    <Popover.Root onOpenChange={(open) => open && work(readShare)}>
      <Popover.Trigger className={`${textual} underline`}>Share</Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner sideOffset={6} align="end" className="z-20">
          <Popover.Popup className="w-96 max-w-[92vw] rounded border border-text bg-body p-4 text-text">
            <Popover.Title className="font-semibold">Share this run</Popover.Title>
            <Popover.Description className="mt-1 text-small text-muted">
              Whoever has the link and can open this Pulli can read the run. They cannot change it.
            </Popover.Description>
            {link ? (
              <>
                <input
                  readOnly
                  aria-label="Link"
                  value={link}
                  onFocus={(event) => event.target.select()}
                  className={`code mt-3 text-[13px] ${field}`}
                />
                <div className="mt-3 flex flex-wrap gap-3">
                  <Button onClick={copy}>Copy the link</Button>
                  <Button look="quiet" onClick={() => work(stopSharing, "The link does not work any more")}>
                    Stop sharing
                  </Button>
                </div>
              </>
            ) : (
              <div className="mt-3">
                <Button onClick={() => work(startSharing)}>Make a link</Button>
              </div>
            )}
            <p role="status" className="mt-2 text-small empty:hidden">
              {said}
            </p>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}
