"use client";

import { Menu } from "@base-ui/react/menu";
import { primary, quiet } from "./button";

export const kinds = [
  { file: "evidence.zip", name: "Everything", what: "ZIP with the code, the results and the seal" },
  { file: "report.pdf", name: "The report", what: "PDF to read, print or send" },
  { file: "report.json", name: "The results", what: "JSON for other programs" },
  { file: "report.sarif", name: "The open checks", what: "SARIF for code scanning tools" },
];

export function Download({ home, look }: { home: string; look: "primary" | "quiet" }) {
  return (
    <Menu.Root modal={false}>
      <Menu.Trigger className={look === "primary" ? primary : quiet}>Download the evidence</Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner sideOffset={6} align="start" className="z-20">
          <Menu.Popup className="w-80 max-w-[92vw] rounded border border-text bg-body p-1.5 text-text">
            {kinds.map(({ file, name, what }) => (
              <Menu.LinkItem
                key={file}
                href={`/api/${home}/${file}`}
                closeOnClick
                className="block rounded-sm px-3 py-2 outline-none data-highlighted:bg-raised"
              >
                <span className="block font-semibold">{name}</span>
                <span className="block text-small text-muted">{what}</span>
              </Menu.LinkItem>
            ))}
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}
