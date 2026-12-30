"use client";

import { type FormEvent, useState } from "react";
import type { Workspace } from "@/api/client";
import { Refusing, useChange } from "./attempt";
import { Button, field, textual } from "./button";
import { useMe } from "./me";
import { When } from "./when";

type Props = { view: Workspace; onChange: () => unknown };
type Connected = Workspace["repositories"][number];

function Copied({ name, value }: { name: string; value: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(value);
    setCopied(true);
  };
  return (
    <div className="flex items-end gap-3">
      <label className="min-w-0 grow">
        {name}
        <input
          readOnly
          value={value}
          onFocus={(event) => event.target.select()}
          className={`code mt-1 text-[13px] ${field}`}
        />
      </label>
      <button type="button" onClick={copy} className={`${textual} py-2 underline`}>
        <span className="sr-only">{name}: </span>
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

function Repository({
  item,
  hearing,
  onChange,
}: {
  item: Connected;
  hearing: Workspace["hearing"];
  onChange: () => unknown;
}) {
  const { may } = useMe();
  const { refusal, busy, change } = useChange(onChange);
  const drop = () => change("DELETE", `workspace/repositories/${item.id}`);
  return (
    <li className="border-t border-rule py-3">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
        <span className="min-w-48 grow">
          <span className="font-semibold">{item.name}</span>
          <span className="block text-small text-muted">
            {item.heard_at ? (
              <>
                Last heard <When at={item.heard_at} />
              </>
            ) : hearing === "asks" ? (
              "Pulli asks GitHub every few minutes"
            ) : (
              "Nothing heard yet"
            )}
          </span>
        </span>
        {may("own") && (
          <button
            type="button"
            disabled={busy}
            aria-label={`Disconnect ${item.name}`}
            onClick={drop}
            className={`${textual} text-small underline`}
          >
            Disconnect
          </button>
        )}
      </div>
      {item.address && item.secret && (
        <details open={!item.heard_at} className="mt-2 text-small">
          <summary className={`${textual} underline`}>What to enter on GitHub</summary>
          <div className="mt-2 max-w-xl space-y-3">
            <p className="text-muted">
              In the repository, open Settings, Webhooks, Add webhook. Choose the content type
              application/json, and send only the event “Issue comments”.
            </p>
            <Copied name="Payload URL" value={item.address} />
            <Copied name="Secret" value={item.secret} />
          </div>
        </details>
      )}
      <Refusing refusal={refusal} />
    </li>
  );
}

export function Repositories({ view, onChange }: Props) {
  const { may } = useMe();
  const { refusal, busy, change } = useChange(onChange);
  const connect = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const said = Object.fromEntries(new FormData(form));
    if (await change("POST", "workspace/repositories", said)) form.reset();
  };
  return (
    <>
      <p className="max-w-[60ch] text-small text-muted">
        {view.hearing === "not yet"
          ? "Repositories cannot be connected here yet. Whoever runs Pulli can try it out with a setting."
          : "Live shows what the gate said about their pull requests, and which saved stack that concerns."}
      </p>
      {view.repositories.length > 0 && (
        <ul aria-label="Connected repositories" className="mt-3 border-b border-rule">
          {view.repositories.map((item) => (
            <Repository key={item.id} item={item} hearing={view.hearing} onChange={onChange} />
          ))}
        </ul>
      )}
      {may("own") && view.hearing !== "not yet" && (
        <form onSubmit={connect} className="mt-4 flex flex-wrap items-end gap-3 text-small">
          <label className="min-w-48 grow">
            Owner and name, such as team/shop
            <input
              name="name"
              required
              maxLength={140}
              pattern="[\w.\-]+/[\w.\-]+"
              autoComplete="off"
              className={`mt-1 h-10.5 text-base ${field}`}
            />
          </label>
          <Button type="submit" look="quiet" disabled={busy}>
            Connect
          </Button>
        </form>
      )}
      <Refusing refusal={refusal} />
    </>
  );
}

export function Webhook({ view, onChange }: Props) {
  const { may } = useMe();
  const { refusal, busy, change } = useChange(onChange);
  const set = (url: string) => change("PUT", "workspace/webhook", { url });
  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    if (await set(String(new FormData(form).get("url")))) form.reset();
  };
  return (
    <>
      <p className="max-w-[60ch] text-small text-muted">
        {view.webhook
          ? `Pulli writes to ${view.webhook} when a saved stack opens.`
          : "Pulli can write to one address when a saved stack opens. Slack, Discord with /slack, and any address that takes JSON work."}
      </p>
      {may("own") && (
        <form onSubmit={save} className="mt-3 flex flex-wrap items-end gap-3 text-small">
          <label className="min-w-48 grow">
            {view.webhook ? "Another address" : "Address"}
            <input
              name="url"
              type="url"
              required
              maxLength={500}
              autoComplete="off"
              placeholder="https://"
              className={`mt-1 h-10.5 text-base ${field}`}
            />
          </label>
          <Button type="submit" look="quiet" disabled={busy}>
            Try it and save
          </Button>
          {view.webhook && (
            <button
              type="button"
              disabled={busy}
              onClick={() => set("")}
              className={`${textual} py-2.5 underline`}
            >
              Stop writing to {view.webhook}
            </button>
          )}
        </form>
      )}
      <Refusing refusal={refusal} />
    </>
  );
}
