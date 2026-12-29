"use client";

import { useEffect, useState } from "react";
import type { RunView } from "@/run/view";

function doing(stage: NonNullable<RunView["stage"]>): string {
  const which = stage.round ? `round ${stage.round}` : "the first draft";
  return {
    understand: "Reading your request",
    retrieve: "Finding the controls that apply",
    generate: "Writing the first draft",
    screen: `Looking for code in ${which} that must not run`,
    validate: `Validating ${which} with Terraform`,
    check: `Checking ${which}`,
    repair: `Writing round ${stage.round}`,
    prove: "Building the evidence",
  }[stage.name];
}

function Seconds({ since }: { since: string }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  if (!now) return null;
  return (
    <span className="tabular-nums">, {Math.max(0, Math.round((now - Date.parse(since)) / 1000))} s</span>
  );
}

export function Status({ view, connected }: { view: RunView; connected: boolean }) {
  if (view.ended || view.question || view.failed) return null;
  const text = view.stage
    ? doing(view.stage)
    : view.seq > 1
      ? "Moving to the next stage"
      : "Waiting for a free worker";
  return (
    <p className="flex items-center gap-2.5 text-small text-repair">
      <span className="busy size-2 rounded-full bg-repair" />
      <span role="status">{connected ? text : "Connection lost. Trying again"}</span>
      {connected && view.stage && (
        <span aria-hidden="true" className="-ml-2.5">
          <Seconds key={view.stage.at} since={view.stage.at} />
        </span>
      )}
    </p>
  );
}
