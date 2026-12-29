"use client";

import dynamic from "next/dynamic";

const CodeView = dynamic(() => import("./code-view"), { ssr: false });
const nothing = new Set<number>();
const ignore = () => {};

export function PlainCode({ code, label }: { code: string; label: string }) {
  return (
    <CodeView
      code={code}
      label={label}
      marks={[]}
      changed={nothing}
      chosen={nothing}
      current={null}
      onChoose={ignore}
    />
  );
}
