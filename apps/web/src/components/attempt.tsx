"use client";

import { useState } from "react";
import { type Refusal, Refused, tell } from "@/api/client";
import { Notice } from "./notice";

export function useAttempt() {
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [busy, setBusy] = useState(false);
  const attempt = async (work: () => Promise<unknown>) => {
    setRefusal(null);
    setBusy(true);
    try {
      await work();
      return true;
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setRefusal(error.refusal);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { refusal, busy, attempt };
}

export function useChange(onChange: () => unknown) {
  const { attempt, ...rest } = useAttempt();
  const change = (...asked: Parameters<typeof tell>) =>
    attempt(async () => {
      await tell(...asked);
      await onChange();
    });
  return { ...rest, attempt, change };
}

export function Refusing({ refusal }: { refusal: Refusal | null }) {
  return (
    refusal && (
      <div role="alert">
        <Notice title={refusal.message}>{refusal.next_step}</Notice>
      </div>
    )
  );
}
