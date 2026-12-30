"use client";

import { useEffect, useRef, useState } from "react";

const RETRY_AFTER = 3000;

type Taken<E> = {
  path: string | null;
  after: number;
  take: (batch: E[]) => void;
  looked?: (at: string) => void;
};

export function useStream<E extends { seq: number }>({ path, after, take, looked }: Taken<E>) {
  const [connected, setConnected] = useState(true);
  const last = useRef(after);
  const kept = useRef({ take, looked });
  useEffect(() => {
    kept.current = { take, looked };
  });

  useEffect(() => {
    if (!path) return;
    let waiting: E[] = [];
    let frame = 0;
    let retry: ReturnType<typeof setTimeout>;
    let source: EventSource;
    const flush = () => {
      frame = 0;
      const batch = waiting;
      waiting = [];
      kept.current.take(batch);
    };
    const open = () => {
      source = new EventSource(`/api/${path}?after=${last.current}`);
      source.onopen = () => setConnected(true);
      source.onerror = () => {
        setConnected(false);
        if (source.readyState === EventSource.CLOSED) retry = setTimeout(open, RETRY_AFTER);
      };
      source.onmessage = (message) => {
        const event: E = JSON.parse(message.data);
        last.current = event.seq;
        waiting.push(event);
        frame ||= requestAnimationFrame(flush);
      };
      source.addEventListener("looked", (message) => kept.current.looked?.(message.data));
      source.addEventListener("end", () => source.close());
    };
    open();
    return () => {
      clearTimeout(retry);
      source.close();
      cancelAnimationFrame(frame);
      if (frame) flush();
    };
  }, [path]);

  return connected;
}
