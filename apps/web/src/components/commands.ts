"use client";

import { useEffect, useSyncExternalStore } from "react";

export type Command = { name: string; run: () => void };

const none: Command[] = [];
let offered = none;
const watchers = new Set<() => void>();

function offer(commands: Command[]) {
  offered = commands;
  for (const notify of watchers) notify();
}

function subscribe(notify: () => void) {
  watchers.add(notify);
  return () => {
    watchers.delete(notify);
  };
}

export function useCommands(commands: Command[]) {
  useEffect(() => offer(commands));
  useEffect(() => () => offer(none), []);
}

export const useOffered = () =>
  useSyncExternalStore(
    subscribe,
    () => offered,
    () => none,
  );
