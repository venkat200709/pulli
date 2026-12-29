import type { Standing } from "@/benchmark/words";

const colour: Record<Standing, string> = { passed: "text-holds", short: "text-open", broken: "text-muted" };

export function RunMark({ standing }: { standing: Standing }) {
  return (
    <svg viewBox="0 0 16 16" className={`size-4 shrink-0 ${colour[standing]}`} aria-hidden="true">
      {standing === "passed" && <circle cx="8" cy="8" r="4.5" fill="currentColor" />}
      {standing === "short" && (
        <circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" strokeWidth="2" />
      )}
      {standing === "broken" && (
        <path
          d="M4 4l8 8M12 4l-8 8"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      )}
    </svg>
  );
}
