"use client";

import { useState, useSyncExternalStore } from "react";
import type { WatchEvent } from "@/api/client";
import { useStream } from "@/run/use-stream";
import { next, project, type WatchView } from "./watch";

function onVisible(notify: () => void) {
  document.addEventListener("visibilitychange", notify);
  return () => document.removeEventListener("visibilitychange", notify);
}

const useVisible = () =>
  useSyncExternalStore(
    onVisible,
    () => document.visibilityState === "visible",
    () => true,
  );

export function useWatch(id: string, initial: WatchEvent[]) {
  const [view, setView] = useState<WatchView>(() => project(initial));
  const [lookedAt, setLookedAt] = useState<string | null>(null);
  const seen = useVisible();
  const connected = useStream<WatchEvent>({
    path: seen && !view.ended ? `watches/${id}/stream` : null,
    after: view.seq,
    take: (batch) => setView((before) => batch.reduce(next, before)),
    looked: (at) => at && setLookedAt(at),
  });
  return { view, lookedAt, connected };
}
