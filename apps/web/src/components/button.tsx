import type { ButtonHTMLAttributes } from "react";

const boxed = "inline-block rounded px-5 py-2.5 text-center font-semibold duration-150 disabled:opacity-50";
export const primary = `${boxed} bg-text text-body transition-opacity hover:opacity-85`;
export const quiet = `${boxed} border border-text transition-colors hover:bg-raised`;
export const textual = "underline-offset-4 hover:underline";
export const field = "block w-full rounded border border-rule bg-body px-3 py-2 text-text";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & { look?: "primary" | "quiet" };

export function Button({ look = "primary", ...rest }: Props) {
  return <button type="button" {...rest} className={look === "primary" ? primary : quiet} />;
}
