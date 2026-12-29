"use client";

import { useSyncExternalStore } from "react";

const CHANGED = "pulli:theme";
const system = () => matchMedia("(prefers-color-scheme: dark)");

function subscribe(notify: () => void) {
  const media = system();
  media.addEventListener("change", notify);
  addEventListener(CHANGED, notify);
  return () => {
    media.removeEventListener("change", notify);
    removeEventListener(CHANGED, notify);
  };
}

const isDark = () =>
  (document.documentElement.dataset.theme ?? (system().matches ? "dark" : "light")) === "dark";

export function ThemeSwitch() {
  const dark = useSyncExternalStore(subscribe, isDark, () => null);
  const change = () => {
    const theme = dark ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    document.cookie = `theme=${theme}; path=/; max-age=31536000; samesite=lax`;
    dispatchEvent(new Event(CHANGED));
  };
  return (
    <button
      type="button"
      onClick={change}
      className={`underline-offset-4 hover:underline ${dark === null ? "invisible" : ""}`}
    >
      {dark ? "Light theme" : "Dark theme"}
    </button>
  );
}
