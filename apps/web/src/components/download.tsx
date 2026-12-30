import { useId } from "react";
import { primary, quiet } from "./button";

export const kinds = [
  { file: "evidence.zip", name: "Everything", what: "ZIP with the code, the results and the seal" },
  { file: "report.pdf", name: "The report", what: "PDF to read, print or send" },
  { file: "report.json", name: "The results", what: "JSON for other programs" },
  { file: "report.sarif", name: "The open checks", what: "SARIF for code scanning tools" },
];

export function Download({ home, look }: { home: string; look: "primary" | "quiet" }) {
  const id = useId();
  return (
    <div>
      <button type="button" popoverTarget={id} className={look === "primary" ? primary : quiet}>
        Download the evidence
      </button>
      <ul
        id={id}
        popover="auto"
        aria-label="Download"
        className="below w-80 max-w-[92vw] rounded border border-text bg-body p-1.5 text-text"
      >
        {kinds.map(({ file, name, what }) => (
          <li key={file}>
            <a
              href={`/api/${home}/${file}`}
              onClick={(event) => event.currentTarget.closest<HTMLElement>("[popover]")?.hidePopover()}
              className="block rounded-sm px-3 py-2 hover:bg-raised"
            >
              <span className="block font-semibold">{name}</span>
              <span className="block text-small text-muted">{what}</span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
