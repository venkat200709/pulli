"use client";

import { type KeyboardEvent, type Ref, useId } from "react";

type Props = {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  placeholder?: string;
  ref?: Ref<HTMLTextAreaElement>;
};

export function RequestBox({ value, onChange, onSend, placeholder, ref }: Props) {
  const id = useId();
  const keys = (event: KeyboardEvent) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      onSend();
    }
  };
  return (
    <div>
      <label htmlFor={id} className="sr-only">
        Your request
      </label>
      <textarea
        id={id}
        ref={ref}
        value={value}
        rows={1}
        maxLength={1000}
        spellCheck={false}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={keys}
        className="wide -mx-2 block field-sizing-content w-full max-w-[24ch] resize-none rounded bg-transparent px-2 text-large text-balance placeholder:text-muted hover:bg-raised focus:bg-raised focus:outline-2 sm:text-display"
      />
    </div>
  );
}
