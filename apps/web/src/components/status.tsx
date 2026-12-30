"use client";

import { useEffect, useState } from "react";
import type { RunView } from "@/run/view";

function doing(stage: NonNullable<RunView["stage"]>, given: boolean): string {
  const which = stage.round ? `round ${stage.round}` : given ? "your code" : "the first draft";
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

const asksModel = new Set(["understand", "generate", "repair"]);
const SLOW_AFTER = 20;

export function useSeconds(since: string | undefined) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    if (!since) return;
    const tick = () => setNow(Date.now());
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [since]);
  return since && now ? Math.max(0, Math.round((now - Date.parse(since)) / 1000)) : null;
}

type Props = { view: RunView; connected: boolean; replayed: boolean };

export function Status({ view, connected, replayed }: Props) {
  const { stage } = view;
  const seconds = useSeconds(replayed ? undefined : stage?.at);
  if (view.ended || view.question || view.failed) return null;
  const text = stage
    ? doing(stage, view.given !== null)
    : view.seq > 1
      ? "Moving to the next stage"
      : "Waiting for a free worker";
  const slow = connected && stage && asksModel.has(stage.name) && (seconds ?? 0) >= SLOW_AFTER;
  return (
    <div className="text-small">
      <p className="flex items-center gap-2.5 text-repair">
        <span className="busy size-2 rounded-full bg-repair" />
        <span role="status">{connected ? text : "Connection lost. Trying again"}</span>
        {connected && seconds !== null && (
          <span aria-hidden="true" className="-ml-2.5 tabular-nums">
            , {seconds} s
          </span>
        )}
      </p>
      {slow && <p className="text-muted">The model can take minutes on a computer without a graphics card</p>}
    </div>
  );
}
