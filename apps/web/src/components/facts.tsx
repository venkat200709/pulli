"use client";

import { Popover } from "@base-ui/react/popover";
import { type FormEvent, type ReactNode, useState } from "react";
import type { Given, Intent, NotAdded, Part } from "@/api/client";
import { Button, field } from "./button";
import { kindWord, nameOf } from "./kinds";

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

type FactProps = {
  name: string;
  value: string;
  because: string | undefined;
  said?: true;
  onSave?: ((form: FormData) => void) | undefined;
  children?: ReactNode;
  extra?: ReactNode;
  action?: string;
};

function Fact({
  name,
  value,
  because,
  said,
  onSave,
  children,
  extra,
  action = "Write it again with this",
}: FactProps) {
  const [open, setOpen] = useState(false);
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setOpen(false);
    onSave?.(new FormData(event.currentTarget));
  };
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger className="flex justify-between gap-1 text-left transition-colors duration-150 hover:bg-raised max-sm:w-full max-sm:border-t max-sm:border-rule max-sm:py-2.5 sm:rounded sm:border sm:border-rule sm:px-3 sm:py-1.5">
        <span className="shrink-0 text-muted">{name}</span>{" "}
        <span className="max-sm:text-right">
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
            {extra}
            {onSave && (
              <form onSubmit={save} className="mt-3 space-y-4">
                {children}
                <Button type="submit">{action}</Button>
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
  onPick: ((option: string) => void) | undefined;
};

function Pick({ label, options, chosen, onPick, ...fact }: PickProps) {
  return (
    <Fact {...fact} onSave={onPick && ((form) => onPick(String(form.get("option"))))}>
      <label className="block text-small">
        {label}
        <select name="option" defaultValue={chosen} className={`mt-1 ${field}`}>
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

type SeveralProps = Omit<FactProps, "children" | "onSave" | "value"> & {
  label: string;
  options: string[];
  chosen: string[];
  none: string;
  least?: number;
  onPick: ((options: string[]) => void) | undefined;
};

function Several({ label, options, chosen, none, least = 0, onPick, ...fact }: SeveralProps) {
  const [picked, setPicked] = useState(chosen);
  const mark = (option: string, on: boolean) =>
    setPicked(options.filter((item) => (item === option ? on : picked.includes(item))));
  return (
    <Fact
      {...fact}
      value={chosen.join(" and ") || none}
      onSave={onPick && picked.length >= least ? () => onPick(picked) : undefined}
      extra={
        <fieldset className="mt-3 text-small" disabled={!onPick}>
          <legend>{label}</legend>
          {options.map((option) => (
            <label key={option} className="mt-2 flex items-center gap-2.5">
              <input
                type="checkbox"
                checked={picked.includes(option)}
                onChange={(event) => mark(option, event.target.checked)}
                className="tick size-4"
              />
              <span className="code text-[13px]">{option}</span>
            </label>
          ))}
        </fieldset>
      }
    />
  );
}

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
  buckets: string[];
  online: boolean;
  because: (name: string) => string | undefined;
  onChange: ((name: string, change: Partial<P>) => void) | undefined;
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
        onPick={onChange && ((option) => onChange("keeps_versions", { keeps_versions: option === "yes" }))}
      />
      <Fact
        name="Files"
        value={days ? `deleted after ${days} days` : "never deleted"}
        because={because("expires_after_days")}
        onSave={
          onChange &&
          ((form) => onChange("expires_after_days", { expires_after_days: Number(form.get("days")) || null }))
        }
      >
        <label className="block text-small">
          Days until a file is deleted. Leave it empty to keep files
          <input
            name="days"
            type="number"
            min={1}
            max={36500}
            defaultValue={days ?? ""}
            className={`mt-1 ${field}`}
          />
        </label>
      </Fact>
    </>
  );
}

type Reached = Extract<Part, { type: "aws_db_instance" | "aws_efs_file_system" }>;

function ReachedFact({ part, servers, because, onChange }: PartProps<Reached>) {
  if (servers.length < 2)
    return <Fact name="Reached from" value={servers[0] ?? "its network"} because={undefined} />;
  return (
    <Several
      name="Reached from"
      because={because("reached_by")}
      label="Servers that may connect"
      options={servers}
      chosen={part.reached_by ?? servers}
      none="nothing"
      least={1}
      onPick={onChange && ((reached_by) => onChange("reached_by", { reached_by }))}
    />
  );
}

type NetworkPart = Extract<Part, { type: "aws_vpc" }>;

function NetworkFacts({ part, online, because }: PartProps<NetworkPart>) {
  const alone = part.isolated && !online;
  const { public: open = 1, private: closed = 2, zones = 2 } = part.subnets ?? {};
  return (
    <>
      <Fact name="For" value={part.purpose} because={because("")} />
      {part.subnets && (
        <Fact
          name="Subnets"
          value={`${alone ? "" : `${open} public and `}${closed} private in ${zones} zones`}
          because={undefined}
        />
      )}
      {alone && <Fact name="Internet" value="no way in or out" because={undefined} />}
    </>
  );
}

function PartFacts({ part, servers, buckets, online, because, onChange }: PartProps<Part>) {
  const shared = { servers, buckets, online, because, onChange };
  switch (part.type) {
    case "aws_s3_bucket":
      return (
        <>
          <KeptFacts part={part} {...shared} />
          {part.archives_after_days ? (
            <Fact
              name="Moves to Glacier"
              value={`after ${part.archives_after_days} days`}
              because={undefined}
            />
          ) : null}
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
            onPick={onChange && ((option) => onChange("engine", { engine: option as keyof typeof engines }))}
          />
          <ReachedFact part={part} {...shared} />
        </>
      );
    case "aws_efs_file_system":
      return <ReachedFact part={part} {...shared} />;
    case "aws_instance":
      return (
        <>
          <Pick
            name="Reached from"
            value={
              part.open_to_internet
                ? `the internet, ${part.port ? `${part.port.protocol.toUpperCase()} ` : ""}port ${part.port?.number ?? 443}`
                : "nobody outside"
            }
            because={because("open_to_internet")}
            label="People on the internet"
            options={{
              no: "Cannot reach it",
              yes: part.port ? "Can reach this port" : "Can reach it over HTTPS",
            }}
            chosen={part.open_to_internet ? "yes" : "no"}
            onPick={
              onChange && ((option) => onChange("open_to_internet", { open_to_internet: option === "yes" }))
            }
          />
          {buckets.length > 0 && (
            <Several
              name="Stores files in"
              because={because("stores_in")}
              label="Buckets it may read and write"
              options={buckets}
              chosen={part.stores_in ?? []}
              none="no bucket"
              onPick={onChange && ((stores_in) => onChange("stores_in", { stores_in }))}
            />
          )}
        </>
      );
    case "aws_vpc":
      return <NetworkFacts part={part} {...shared} />;
    case "aws_kms_key":
      return (
        <>
          <Fact name="For" value={part.purpose} because={because("")} />
          {part.alias && <Fact name="Alias" value={part.alias} because={undefined} />}
          {part.used_by?.length ? (
            <Fact name="Also used by" value={`account ${part.used_by.join(" and ")}`} because={undefined} />
          ) : null}
        </>
      );
    default:
      return <Fact name="For" value={part.purpose} because={because("")} />;
  }
}

type BesideProps = {
  intent: Intent;
  leftOut: NotAdded[];
  checked: string[] | null;
  revise: ((name: string, change: Partial<Intent>) => void) | undefined;
};

const besideOf = ({ extras = [], settings = [] }: Intent) => [
  ...extras.map((item) => ({
    id: `${item.type}.${item.name}`,
    name: kindWord(item.type),
    value: item.name,
    asked: item.asked,
    address: `${item.type}.${item.name}`,
    is: (what: string) => what === `${item.type}.${item.name}`,
  })),
  ...settings.map((item) => ({
    id: `${item.address}.${item.setting}`,
    name: `${nameOf(item.address)}, ${item.setting.replaceAll("_", " ")}`,
    value: item.value?.replace(/^"(.*)"$/, "$1") ?? "yes",
    asked: item.asked,
    address: null,
    is: (what: string) => what.split(" ")[0] === item.setting && what.endsWith(` on ${item.address}`),
  })),
];

function Beside({ intent, leftOut, checked, revise }: BesideProps) {
  const without = (id: string) => ({
    extras: intent.extras?.filter((item) => `${item.type}.${item.name}` !== id) ?? [],
    settings: intent.settings?.filter((item) => `${item.address}.${item.setting}` !== id) ?? [],
  });
  const found = besideOf(intent);
  const last = found.length === 1 && !intent.resources.length;
  return (
    <div className="flex flex-wrap items-center sm:gap-2">
      <span className="w-full pt-4 pb-2 text-muted sm:w-auto sm:p-0 sm:pr-2">Also asked for</span>
      {found.map(({ id, name, value, asked, address, is }) => {
        const missing = leftOut.find((item) => is(item.what));
        return (
          <Fact
            key={id}
            name={name}
            value={missing ? `${value}, left out` : value}
            because={
              missing
                ? `${missing.why}. The rest of the stack stands without it.`
                : `Your words: “${asked}”.${address && checked && !checked.includes(address) ? " No check looks at this part, so read it before you use it." : ""}`
            }
            said
            action="Write it again without this"
            onSave={revise && !last ? () => revise(id, without(id)) : undefined}
          />
        );
      })}
    </div>
  );
}

type Props = {
  intent: Intent;
  given: Given | null;
  leftOut: NotAdded[];
  madeUp: string[];
  checked: string[] | null;
  onRevise: ((intent: Intent) => void) | undefined;
};

export function Facts({ intent, given, leftOut, madeUp, checked, onRevise }: Props) {
  const unbuilt = (intent.left_out ?? []).filter(
    (name) => !checked || leftOut.some((item) => item.what === name),
  );
  const because = (name: string) => intent.assumptions?.find((item) => item.field === name)?.because;
  const revise =
    onRevise &&
    ((name: string, change: Partial<Intent>) =>
      onRevise({
        ...intent,
        ...change,
        assumptions: intent.assumptions?.filter((item) => item.field !== name) ?? [],
      }));
  const change = (part: Part) =>
    revise &&
    ((name: string, given: Partial<Part>) =>
      revise(`${part.name}.${name}`, {
        resources: intent.resources.map((item) =>
          item.name === part.name ? ({ ...item, ...given } as Part) : item,
        ),
      }));
  const named = (type: Part["type"]) =>
    intent.resources.filter((part) => part.type === type).map((part) => part.name);
  const several = intent.resources.length > 1;
  const [all, setAll] = useState(false);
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
          onPick={revise && ((region) => revise("region", { region }))}
        />
        {given?.settings && (
          <Fact
            name="Set aside"
            value="provider and backend settings"
            because="Pulli checks without your state or your account, so it puts its own settings in their place. Yours come back in the download."
            said
          />
        )}
        {intent.resources.some((part) => stores.includes(part.type)) && (
          <Pick
            name="Data"
            value={intent.sensitivity}
            because={because("sensitivity")}
            label="Confidential data gets its own encryption key"
            options={{ internal: "Internal", confidential: "Confidential" }}
            chosen={intent.sensitivity}
            onPick={
              revise && ((option) => revise("sensitivity", { sensitivity: option as Intent["sensitivity"] }))
            }
          />
        )}
        {intent.resources.some((part) => part.type === "aws_s3_bucket" && !part.read_by?.length) && (
          <Fact name="Readers" value="only your account" because={because("exposure")} />
        )}
        {unbuilt.length ? (
          <Fact
            name="Left out"
            value={unbuilt.join(" and ")}
            because="This is not in the stack. Pulli builds only what the request asks for by name, what it knows how to build, and what its checks allow."
            said
          />
        ) : null}
        {madeUp.length ? (
          <Fact
            name="To replace"
            value={madeUp.length === 1 ? "1 made-up value" : `${madeUp.length} made-up values`}
            because={`Your request did not give these, so they are made up. Put in your own before you apply: ${madeUp.join(", ")}.`}
            said
          />
        ) : null}
      </div>
      {intent.resources.map((part) => (
        <div
          key={part.name}
          className={`flex flex-wrap items-center sm:gap-2 ${several && !all ? "max-sm:hidden" : ""}`}
        >
          {several && (
            <span className="w-full pt-4 pb-2 text-muted sm:w-auto sm:p-0 sm:pr-2">
              <span className="code text-[13px]">{part.name}</span>, {kindWord(part.type)}
            </span>
          )}
          <PartFacts
            part={part}
            servers={named("aws_instance")}
            buckets={named("aws_s3_bucket")}
            online={intent.resources.some((item) => item.type === "aws_instance" && item.open_to_internet)}
            because={(name) => because(name ? `${part.name}.${name}` : part.name)}
            onChange={change(part)}
          />
        </div>
      ))}
      {besideOf(intent).length > 0 && (
        <Beside intent={intent} leftOut={leftOut} checked={checked} revise={revise} />
      )}
      {several && (
        <button
          type="button"
          aria-expanded={all}
          onClick={() => setAll(!all)}
          className="w-full border-t border-rule py-2.5 text-left underline underline-offset-4 sm:hidden"
        >
          {all ? "Hide the parts" : `Show all ${intent.resources.length} parts`}
        </button>
      )}
    </section>
  );
}
