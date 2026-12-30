import type { State } from "@/run/view";

export const stateWord: Record<State | "hidden", string> = {
  holds: "Holds",
  open: "Open",
  excepted: "Risk accepted",
  unproven: "Not checked yet",
  hidden: "Not visible from code",
};

export function StateMark({ state, word }: { state: State | "hidden"; word?: string }) {
  const colour = {
    holds: "text-holds",
    open: "text-open",
    excepted: "text-open",
    unproven: "text-muted",
    hidden: "text-muted",
  }[state];
  return (
    <svg
      viewBox="0 0 16 16"
      className={`size-4 shrink-0 ${colour}`}
      role="img"
      aria-label={word ?? stateWord[state]}
    >
      {state === "holds" && <circle cx="8" cy="8" r="4.5" fill="currentColor" />}
      {state === "open" && <circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" strokeWidth="2" />}
      {state === "excepted" && (
        <>
          <circle cx="8" cy="8" r="3" fill="currentColor" />
          <path d="M3 13 13 3" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        </>
      )}
      {state === "unproven" && <circle cx="8" cy="8" r="2.5" fill="currentColor" />}
      {state === "hidden" && (
        <circle
          cx="8"
          cy="8"
          r="5.5"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeDasharray="1.8 2.5"
        />
      )}
    </svg>
  );
}
