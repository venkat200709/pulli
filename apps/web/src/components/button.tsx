import type { ButtonHTMLAttributes } from "react";

export const primary =
  "inline-block rounded bg-text px-5 py-2.5 text-center font-semibold text-body transition-opacity duration-150 hover:opacity-85 disabled:opacity-50";
export const quiet =
  "inline-block rounded border border-text px-5 py-2.5 text-center font-semibold transition-colors duration-150 hover:bg-raised disabled:opacity-50";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & { look?: "primary" | "quiet" };

export function Button({ look = "primary", ...rest }: Props) {
  return <button type="button" {...rest} className={look === "primary" ? primary : quiet} />;
}
