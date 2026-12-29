"use client";

import { useEffect, useRef, useState } from "react";
import { field } from "./button";

type Props = { label: string; value: string; onSearch: (words: string) => void };

export function SearchBox({ label, value, onSearch }: Props) {
  const [words, setWords] = useState(value);
  const search = useRef(onSearch);
  useEffect(() => {
    search.current = onSearch;
  });
  useEffect(() => {
    if (words === value) return;
    const timer = setTimeout(() => search.current(words), 180);
    return () => clearTimeout(timer);
  }, [words, value]);
  return (
    <label className="block grow text-small text-muted">
      {label}
      <input
        type="search"
        value={words}
        maxLength={200}
        onChange={(event) => setWords(event.target.value)}
        className={`mt-1 h-11 text-base ${field}`}
      />
    </label>
  );
}
