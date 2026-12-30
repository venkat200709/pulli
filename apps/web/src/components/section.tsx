import type { ReactNode } from "react";

export function Section({ title, count, children }: { title: string; count?: number; children: ReactNode }) {
  return (
    <details className="group border-t border-rule">
      <summary className="flex list-none items-baseline justify-between py-3 text-small text-muted">
        <span>
          {title}
          {count !== undefined && `, ${count}`}
        </span>
        <span aria-hidden="true" className="transition-transform duration-150 group-open:rotate-45">
          +
        </span>
      </summary>
      <ul className="pb-4">{children}</ul>
    </details>
  );
}
