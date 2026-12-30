"use client";

import { useRef, useState } from "react";
import type { RunEvent } from "@/api/client";
import { useStream } from "./use-stream";
import { next, project, type RunView } from "./view";

export function useRun(id: string, initial: RunEvent[], home: string) {
  const [view, setView] = useState<RunView>(() => project(id, initial));
  const [path] = useState(view.ended === null ? `${home}/stream` : null);
  const events = useRef(initial);
  const connected = useStream<RunEvent>({
    path,
    after: view.seq,
    take: (batch) => {
      events.current = [...events.current, ...batch];
      setView((before) => batch.reduce(next, before));
    },
  });
  return { view, connected, events };
}
