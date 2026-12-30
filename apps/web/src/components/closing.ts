import { useEffect, useRef, useState } from "react";
import type { RunView } from "@/run/view";

const CLOSING_FOR = 3200;

export function useClosing(outcome: RunView["outcome"]) {
  const before = useRef(outcome);
  const [closing, setClosing] = useState(false);
  useEffect(() => {
    const was = before.current;
    before.current = outcome;
    setClosing(outcome === "closed" && was !== "closed");
    const timer = setTimeout(() => setClosing(false), CLOSING_FOR);
    return () => clearTimeout(timer);
  }, [outcome]);
  return closing;
}
