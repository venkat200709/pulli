"use client";

import { Popover } from "@base-ui/react/popover";
import { type FormEvent, type ReactNode, useState } from "react";
import type { Intent, Required } from "@/api/client";
import { Button } from "./button";

const regions = {
  "us-east-1": "N. Virginia",
  "us-east-2": "Ohio",
  "us-west-1": "N. California",
  "us-west-2": "Oregon",
  "ca-central-1": "Canada",
  "sa-east-1": "São Paulo",
  "eu-west-1": "Ireland",
  "eu-west-2": "London",
  "eu-west-3": "Paris",
  "eu-central-1": "Frankfurt",
  "eu-north-1": "Stockholm",
  "ap-south-1": "Mumbai",
  "ap-south-2": "Hyderabad",
  "ap-southeast-1": "Singapore",
  "ap-southeast-2": "Sydney",
  "ap-northeast-1": "Tokyo",
  "ap-northeast-2": "Seoul",
} as Record<string, string>;

const field = "mt-1 block w-full rounded border border-rule bg-body px-3 py-2 text-text";

type FactProps = {
  name: string;
  value: string;
  because: string | undefined;
  onSave?: (form: FormData) => void;
  children?: ReactNode;
};

function Fact({ name, value, because, onSave, children }: FactProps) {
  const [open, setOpen] = useState(false);
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setOpen(false);
    onSave?.(new FormData(event.currentTarget));
  };
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger className="flex justify-between gap-1 text-left transition-colors duration-150 hover:bg-raised max-sm:w-full max-sm:border-t max-sm:border-rule max-sm:py-2.5 sm:rounded sm:border sm:border-rule sm:px-3 sm:py-1.5">
        <span className="text-muted">{name}</span>{" "}
        <span>
          {value}
          {because && <span className="text-muted"> (assumed)</span>}
        </span>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner sideOffset={6} align="start" className="z-20">
          <Popover.Popup className="w-80 max-w-[90vw] rounded border border-text bg-body p-4 text-text">
            <Popover.Title className="font-semibold">{name}</Popover.Title>
            <Popover.Description className="mt-1 text-small text-muted">
              {because ?? "This comes from your request."}
            </Popover.Description>
            {onSave && (
              <form onSubmit={save} className="mt-3 space-y-4">
                {children}
                <Button type="submit">Write it again with this</Button>
              </form>
            )}
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}

type Props = { intent: Intent; onRevise: (intent: Intent) => void };

function versionsKept({ keeps_versions, expires_after_days }: Required): string {
  if (!keeps_versions) return "not kept";
  return expires_after_days ? `kept for ${expires_after_days} days` : "kept";
}

export function Facts({ intent, onRevise }: Props) {
  const because = (name: string) => intent.assumptions?.find((item) => item.field === name)?.because;
  const revise = (name: string, change: Partial<Intent>) =>
    onRevise({
      ...intent,
      ...change,
      assumptions: intent.assumptions?.filter((item) => item.field !== name) ?? [],
    });
  const change = (resource: Required, name: string, part: Partial<Required>) =>
    revise(`${resource.name}.${name}`, {
      resources: intent.resources.map((item) => (item.name === resource.name ? { ...item, ...part } : item)),
    });
  const several = intent.resources.length > 1;
  return (
    <section
      aria-label="What Pulli understood"
      className="dense text-small max-sm:border-b max-sm:border-rule sm:space-y-3"
    >
      <div className="flex flex-wrap sm:gap-2">
        <Fact
          name="Region"
          value={regions[intent.region] ?? intent.region}
          because={because("region")}
          onSave={(form) => revise("region", { region: String(form.get("region")) })}
        >
          <label className="block text-small">
            Region
            <select name="region" defaultValue={intent.region} className={field}>
              {Object.entries(regions).map(([id, place]) => (
                <option key={id} value={id}>
                  {place}, {id}
                </option>
              ))}
            </select>
          </label>
        </Fact>
        <Fact
          name="Data"
          value={intent.sensitivity}
          because={because("sensitivity")}
          onSave={(form) =>
            revise("sensitivity", {
              sensitivity: form.get("sensitivity") === "confidential" ? "confidential" : "internal",
            })
          }
        >
          <label className="block text-small">
            Confidential data gets its own encryption key
            <select name="sensitivity" defaultValue={intent.sensitivity} className={field}>
              <option value="internal">Internal</option>
              <option value="confidential">Confidential</option>
            </select>
          </label>
        </Fact>
        <Fact name="Readers" value="only your account" because={because("exposure")} />
      </div>
      {intent.resources.map((resource) => (
        <div key={resource.name} className="flex flex-wrap items-center sm:gap-2">
          {several && (
            <span className="code w-full pt-4 pb-2 text-[13px] text-muted sm:w-auto sm:p-0 sm:pr-2">
              {resource.name}
            </span>
          )}
          <Fact
            name="Old versions"
            value={versionsKept(resource)}
            because={because(`${resource.name}.keeps_versions`)}
            onSave={(form) =>
              change(resource, "keeps_versions", { keeps_versions: form.get("versions") === "yes" })
            }
          >
            <label className="block text-small">
              When a file is replaced or deleted
              <select name="versions" defaultValue={resource.keeps_versions ? "yes" : "no"} className={field}>
                <option value="yes">Keep the old version</option>
                <option value="no">Do not keep it</option>
              </select>
            </label>
          </Fact>
          <Fact
            name="Files"
            value={
              resource.expires_after_days
                ? `deleted after ${resource.expires_after_days} days`
                : "never deleted"
            }
            because={because(`${resource.name}.expires_after_days`)}
            onSave={(form) =>
              change(resource, "expires_after_days", { expires_after_days: Number(form.get("days")) || null })
            }
          >
            <label className="block text-small">
              Days until a file is deleted. Leave it empty to keep files
              <input
                name="days"
                type="number"
                min={1}
                max={36500}
                defaultValue={resource.expires_after_days ?? ""}
                className={field}
              />
            </label>
          </Fact>
        </div>
      ))}
    </section>
  );
}
