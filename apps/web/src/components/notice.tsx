import type { ReactNode } from "react";

export function Notice({
  title,
  children,
  actions,
}: {
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <section className="border-l-4 border-text bg-raised px-5 py-4">
      <h2 className="text-lead font-semibold">{title}</h2>
      {children && <div className="mt-1 max-w-[60ch]">{children}</div>}
      {actions && <div className="mt-4 flex flex-wrap gap-3">{actions}</div>}
    </section>
  );
}
