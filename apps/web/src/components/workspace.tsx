"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, type ReactNode, useState } from "react";
import {
  type Accepted,
  type AuditPage,
  type Feedback,
  read,
  tell,
  type Work,
  type Workspace,
} from "@/api/client";
import { decidedLine, waitingLine } from "@/workspace/words";
import { Refusing, useAttempt } from "./attempt";
import { Button, field, textual } from "./button";
import { Frame } from "./frame";
import { useMe } from "./me";
import { Repositories, Webhook } from "./outside";
import { People } from "./people";
import { Queries } from "./queries";
import { Audit, Data, FailedWork, FeedbackList } from "./records";
import { Decide, Reasons } from "./risk";
import { Section } from "./section";
import { StateMark } from "./state-mark";

type First = {
  view: Workspace;
  exceptions: Accepted[];
  audit: AuditPage | null;
  feedback: Feedback[] | null;
  work: Work | null;
};

function Exception({ item, onDone }: { item: Accepted; onDone: () => unknown }) {
  return (
    <li className="border-t border-rule py-4 text-small">
      <p className="grid grid-cols-[auto_1fr] gap-x-3">
        <span className="pt-0.5">
          <StateMark state={item.phase === "approved" ? "excepted" : "open"} />
        </span>
        <span>
          <span className="block text-base font-semibold">{item.title}</span>
          <span className="code text-[13px] wrap-anywhere">{item.resource}</span>
          <Link href={`/live/${item.stack}`} className="block underline underline-offset-4">
            {item.stack_name}
          </Link>
        </span>
      </p>
      <div className="mt-2 pl-7">
        <Reasons item={item} />
        <Decide item={item} onDone={onDone} />
      </div>
    </li>
  );
}

function Exceptions({ items, onDone }: { items: Accepted[]; onDone: () => unknown }) {
  const of = (...phases: Accepted["phase"][]) => items.filter((item) => phases.includes(item.phase));
  const [waiting, approved, over] = [of("waiting"), of("approved"), of("declined", "ended")];
  return (
    <>
      <h2 aria-live="polite" className="wide pt-4 pb-2 text-title wide:pt-16">
        {waitingLine(items)}
      </h2>
      <p className="mb-6 text-muted">
        An accepted risk lets the stack through until its last day. The line stays open at that dot. Nobody
        approves their own.
      </p>
      {waiting.length > 0 && (
        <ul aria-label="Waiting for a decision" className="mb-6">
          {waiting.map((item) => (
            <Exception key={item.id} item={item} onDone={onDone} />
          ))}
        </ul>
      )}
      {approved.length > 0 && (
        <>
          <h3 className="text-small text-muted">Accepted now</h3>
          <ul aria-label="Accepted now" className="mt-2 mb-6">
            {approved.map((item) => (
              <Exception key={item.id} item={item} onDone={onDone} />
            ))}
          </ul>
        </>
      )}
      {over.length > 0 && (
        <Section title="Declined or over" count={over.length}>
          {over.map((item) => (
            <li key={item.id} className="py-2 text-small">
              {item.title}, <span className="code text-[13px] wrap-anywhere">{item.resource}</span>
              <span className="block text-muted">{decidedLine(item)}</span>
            </li>
          ))}
        </Section>
      )}
    </>
  );
}

const ALONE = "This Pulli is for one person";

function Alone() {
  return (
    <>
      <h2 className="wide pt-4 pb-2 text-title wide:pt-16">{ALONE}</h2>
      <p className="text-muted">
        It answers on this computer only, and whoever uses this computer can do everything. Signing in with
        GitHub brings members with four roles, exceptions that somebody else approves, and names in the audit
        log. The file docs/accounts.md says how to switch it on.
      </p>
    </>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="border-t border-rule pt-6">
      <h2 className="mb-3 text-lead font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Named({ view, onChange }: { view: Workspace; onChange: () => unknown }) {
  const { may, sign_in } = useMe();
  const { refusal, busy, attempt } = useAttempt();
  const [open, setOpen] = useState<"rename" | "new" | null>(null);
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = new FormData(event.currentTarget).get("name");
    attempt(async () => {
      if (open === "rename") {
        await tell("PUT", "workspace", { name });
        await onChange();
        setOpen(null);
        return;
      }
      const { workspace } = await tell<{ workspace: string }>("POST", "workspace/new", { name });
      await tell("POST", "me/workspace", { workspace });
      location.reload();
    });
  };
  const toggle = (item: "rename" | "new") => setOpen(open === item ? null : item);
  return (
    <div className="space-y-4">
      <h1 className="wide text-large break-words sm:text-display">{view.name}</h1>
      {may("own") && (
        <p className="flex flex-wrap gap-x-5 text-small">
          <button type="button" onClick={() => toggle("rename")} className={`${textual} underline`}>
            Rename it
          </button>
          {sign_in && (
            <button type="button" onClick={() => toggle("new")} className={`${textual} underline`}>
              Open another workspace
            </button>
          )}
        </p>
      )}
      {open && (
        <form key={open} onSubmit={save} className="flex max-w-xl flex-wrap items-end gap-3 text-small">
          <label className="min-w-48 grow">
            {open === "rename" ? "New name" : "Name of the other workspace"}
            <input
              name="name"
              required
              minLength={2}
              maxLength={60}
              autoComplete="off"
              defaultValue={open === "rename" ? view.name : ""}
              className={`mt-1 h-10.5 text-base ${field}`}
            />
          </label>
          <Button type="submit" look="quiet" disabled={busy}>
            {open === "rename" ? "Save" : "Open it"}
          </Button>
        </form>
      )}
      <Refusing refusal={refusal} />
    </div>
  );
}

function Page({ first }: { first: First }) {
  const { sign_in } = useMe();
  const client = useQueryClient();
  const { data: view } = useQuery({
    queryKey: ["workspace", "view"],
    queryFn: () => read<Workspace>("workspace"),
    initialData: first.view,
  });
  const { data: exceptions } = useQuery({
    queryKey: ["workspace", "exceptions"],
    queryFn: () => read<Accepted[]>("workspace/exceptions"),
    initialData: first.exceptions,
    refetchInterval: 15_000,
  });
  const onChange = () => client.invalidateQueries({ queryKey: ["workspace"] });
  return (
    <Frame
      name="Exceptions"
      strip={{ text: sign_in ? waitingLine(exceptions) : ALONE }}
      border={sign_in ? <Exceptions items={exceptions} onDone={onChange} /> : <Alone />}
    >
      <div className="space-y-10 px-5 pb-16 sm:px-8 wide:px-14">
        <Named view={view} onChange={onChange} />
        {sign_in && (
          <Part title="Members">
            <People view={view} onChange={onChange} />
          </Part>
        )}
        <Part title="Connected repositories">
          <Repositories view={view} onChange={onChange} />
        </Part>
        <Part title="Webhook">
          <Webhook view={view} onChange={onChange} />
        </Part>
        {first.feedback && (
          <Part title="Feedback">
            <FeedbackList first={first.feedback} onChange={onChange} />
          </Part>
        )}
        {first.work && (
          <Part title="Work that failed">
            <FailedWork first={first.work} onChange={onChange} />
          </Part>
        )}
        {first.work && (
          <Part title="Data">
            <Data view={view} onChange={onChange} />
          </Part>
        )}
        {first.audit && (
          <Part title="Audit log">
            <Audit first={first.audit} />
          </Part>
        )}
      </div>
    </Frame>
  );
}

export function WorkspacePage(props: { first: First }) {
  return (
    <Queries>
      <Page {...props} />
    </Queries>
  );
}
