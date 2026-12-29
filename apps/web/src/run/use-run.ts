"use client";

import { useEffect, useRef, useState } from "react";
import type { RunEvent } from "@/api/client";
import { next, project, type RunView } from "./view";

const RETRY_AFTER = 3000;

export function useRun(id: string, initial: RunEvent[], home: string) {
  const [view, setView] = useState<RunView>(() => project(id, initial));
  const [connected, setConnected] = useState(true);
  const ended = useRef(view.ended !== null);
  const last = useRef(view.seq);
  const events = useRef(initial);

  useEffect(() => {
    if (ended.current) return;
    let waiting: RunEvent[] = [];
    let frame = 0;
    let retry: ReturnType<typeof setTimeout>;
    let source: EventSource;
    const flush = () => {
      frame = 0;
      const batch = waiting;
      waiting = [];
      events.current = [...events.current, ...batch];
      setView((before) => batch.reduce(next, before));
    };
    const open = () => {
      source = new EventSource(`/api/${home}/stream?after=${last.current}`);
      source.onopen = () => setConnected(true);
      source.onerror = () => {
        setConnected(false);
        if (source.readyState === EventSource.CLOSED) retry = setTimeout(open, RETRY_AFTER);
      };
      source.onmessage = (message) => {
        const event: RunEvent = JSON.parse(message.data);
        last.current = event.seq;
        waiting.push(event);
        frame ||= requestAnimationFrame(flush);
      };
      source.addEventListener("end", () => {
        ended.current = true;
        source.close();
      });
    };
    open();
    return () => {
      clearTimeout(retry);
      source.close();
      cancelAnimationFrame(frame);
      if (frame) flush();
    };
  }, [home]);

  return { view, connected, events };
}
