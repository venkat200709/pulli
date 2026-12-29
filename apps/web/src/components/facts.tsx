"use client";

import { Popover } from "@base-ui/react/popover";
import { type FormEvent, type ReactNode, useState } from "react";
import type { Intent, Part } from "@/api/client";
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
  said?: true;
  onSave?: (form: FormData) => void;
  children?: ReactNode;
};

function Fact({ name, value, because, said, onSave, children }: FactProps) {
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
          {because && !said && <span className="text-muted"> (assumed)</span>}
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

type Options = Record<string, string>;

type PickProps = Omit<FactProps, "children" | "onSave"> & {
  label: string;
  options: Options;
  chosen: string;
  onPick: (option: string) => void;
};

function Pick({ label, options, chosen, onPick, ...fact }: PickProps) {
  return (
    <Fact {...fact} onSave={(form) => onPick(String(form.get("option")))}>
      <label className="block text-small">
        {label}
        <select name="option" defaultValue={chosen} className={field}>
          {Object.entries(options).map(([id, text]) => (
            <option key={id} value={id}>
              {text}
            </option>
          ))}
        </select>
      </label>
    </Fact>
  );
}

const kinds: Record<Part["type"], string> = {
  aws_s3_bucket: "bucket",
  aws_cloudtrail: "audit trail",
  aws_db_instance: "database",
  aws_efs_file_system: "shared folder",
  aws_instance: "server",
  aws_vpc: "network",
  aws_kms_key: "encryption key",
  aws_iam_role: "role",
  aws_iam_group: "group",
  aws_iam_account_password_policy: "password rules",
};
const engines = { postgres: "PostgreSQL", mysql: "MySQL", mariadb: "MariaDB" };
const stores = ["aws_s3_bucket", "aws_db_instance", "aws_efs_file_system"];

type Kept = Extract<Part, { type: "aws_s3_bucket" | "aws_cloudtrail" }>;

function versionsKept({ keeps_versions, expires_after_days }: Kept): string {
  if (!keeps_versions) return "not kept";
  return expires_after_days ? `kept for ${expires_after_days} days` : "kept";
}

type PartProps<P extends Part> = {
  part: P;
  servers: string[];
  because: (name: string) => string | undefined;
  onChange: (name: string, change: Partial<P>) => void;
};

function KeptFacts({ part, because, onChange }: PartProps<Kept>) {
  const days = part.expires_after_days;
  return (
    <>
      <Pick
        name="Old versions"
        value={versionsKept(part)}
        because={because("keeps_versions")}
        label="When a file is replaced or deleted"
        options={{ yes: "Keep the old version", no: "Do not keep it" }}
        chosen={part.keeps_versions ? "yes" : "no"}
        onPick={(option) => onChange("keeps_versions", { keeps_versions: option === "yes" })}
      />
      <Fact
        name="Files"
        value={days ? `deleted after ${days} days` : "never deleted"}
        because={because("expires_after_days")}
        onSave={(form) =>
          onChange("expires_after_days", { expires_after_days: Number(form.get("days")) || null })
        }
      >
        <label className="block text-small">
          Days until a file is deleted. Leave it empty to keep files
          <input name="days" type="number" min={1} max={36500} defaultValue={days ?? ""} className={field} />
        </label>
      </Fact>
    </>
  );
}

function PartFacts({ part, servers, because, onChange }: PartProps<Part>) {
  const shared = { servers, because, onChange };
  const reached = servers.length ? servers.join(" and ") : "its network";
  switch (part.type) {
    case "aws_s3_bucket":
      return (
        <>
          <KeptFacts part={part} {...shared} />
          {part.read_by?.length ? (
            <Fact name="Also read by" value={`account ${part.read_by.join(" and ")}`} because={undefined} />
          ) : null}
          {part.receives_access_logs && (
            <Fact
              name="Written by"
              value="S3 access logs"
              because="S3 can write access logs only to a bucket without a KMS key, so this one uses AES256."
              said
            />
          )}
          {part.own_key && <Fact name="Key" value="its own" because={undefined} />}
        </>
      );
    case "aws_cloudtrail":
      return <KeptFacts part={part} {...shared} />;
    case "aws_db_instance":
      return (
        <>
          <Pick
            name="Engine"
            value={engines[part.engine ?? "postgres"]}
            because={because("engine")}
            label="Database engine"
            options={engines}
            chosen={part.engine ?? "postgres"}
            onPick={(option) => onChange("engine", { engine: option as keyof typeof engines })}
          />
          <Fact name="Reached from" value={reached} because={undefined} />
        </>
      );
    case "aws_efs_file_system":
      return <Fact name="Reached from" value={reached} because={undefined} />;
    case "aws_instance":
      return (
        <Pick
          name="Reached from"
          value={part.open_to_internet ? "the internet, port 443" : "nobody outside"}
          because={because("open_to_internet")}
          label="People on the internet"
          options={{ no: "Cannot reach it", yes: "Can reach it over HTTPS" }}
          chosen={part.open_to_internet ? "yes" : "no"}
          onPick={(option) => onChange("open_to_internet", { open_to_internet: option === "yes" })}
        />
      );
    default:
      return <Fact name="For" value={part.purpose} because={because("")} />;
  }
}

type Props = { intent: Intent; onRevise: (intent: Intent) => void };

export function Facts({ intent, onRevise }: Props) {
  const because = (name: string) => intent.assumptions?.find((item) => item.field === name)?.because;
  const revise = (name: string, change: Partial<Intent>) =>
    onRevise({
      ...intent,
      ...change,
      assumptions: intent.assumptions?.filter((item) => item.field !== name) ?? [],
    });
  const change = (part: Part, name: string, given: Partial<Part>) =>
    revise(`${part.name}.${name}`, {
      resources: intent.resources.map((item) =>
        item.name === part.name ? ({ ...item, ...given } as Part) : item,
      ),
    });
  const servers = intent.resources.filter((part) => part.type === "aws_instance").map((part) => part.name);
  const several = intent.resources.length > 1;
  return (
    <section
      aria-label="What Pulli understood"
      className="dense text-small max-sm:border-b max-sm:border-rule sm:space-y-3"
    >
      <div className="flex flex-wrap sm:gap-2">
        <Pick
          name="Region"
          value={regions[intent.region] ?? intent.region}
          because={because("region")}
          label="Region"
          options={Object.fromEntries(Object.entries(regions).map(([id, place]) => [id, `${place}, ${id}`]))}
          chosen={intent.region}
          onPick={(region) => revise("region", { region })}
        />
        {intent.resources.some((part) => stores.includes(part.type)) && (
          <Pick
            name="Data"
            value={intent.sensitivity}
            because={because("sensitivity")}
            label="Confidential data gets its own encryption key"
            options={{ internal: "Internal", confidential: "Confidential" }}
            chosen={intent.sensitivity}
            onPick={(option) => revise("sensitivity", { sensitivity: option as Intent["sensitivity"] })}
          />
        )}
        {intent.resources.some((part) => part.type === "aws_s3_bucket" && !part.read_by?.length) && (
          <Fact name="Readers" value="only your account" because={because("exposure")} />
        )}
        {intent.left_out?.length ? (
          <Fact
            name="Left out"
            value={intent.left_out.join(" and ")}
            because="This is not in the stack. Pulli builds only what the request asks for by name, what it knows how to build, and what its checks allow."
            said
          />
        ) : null}
      </div>
      {intent.resources.map((part) => (
        <div key={part.name} className="flex flex-wrap items-center sm:gap-2">
          {several && (
            <span className="w-full pt-4 pb-2 text-muted sm:w-auto sm:p-0 sm:pr-2">
              <span className="code text-[13px]">{part.name}</span>, {kinds[part.type]}
            </span>
          )}
          <PartFacts
            part={part}
            servers={servers}
            because={(name) => because(name ? `${part.name}.${name}` : part.name)}
            onChange={(name, given) => change(part, name, given)}
          />
        </div>
      ))}
    </section>
  );
}
