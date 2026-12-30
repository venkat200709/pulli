"use client";

import { type FormEvent, useState } from "react";
import { type Member, type Role, tell, type Workspace } from "@/api/client";
import { roleDoes, roleName } from "@/workspace/words";
import { Refusing, useAttempt, useChange } from "./attempt";
import { Button, field, textual } from "./button";
import { useMe } from "./me";
import { When } from "./when";

const roles = Object.entries(roleName) as [Role, string][];
type Props = { view: Workspace; onChange: () => unknown };

function Person({ member, onChange }: { member: Member; onChange: () => unknown }) {
  const me = useMe();
  const { refusal, busy, attempt, change } = useChange(onChange);
  const { person, login, name, role, seen_at } = member;
  const mine = person === me.person;
  const leave = () =>
    attempt(async () => {
      await tell("POST", "workspace/leave");
      location.assign("/studio");
    });
  return (
    <li className="border-t border-rule py-3">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <span className="grow max-sm:basis-full">
          <span className="font-semibold">{login}</span> {mine && <span className="text-muted">(you)</span>}
          <span className="block text-small text-muted">
            {name && `${name}. `}
            {seen_at ? (
              <>
                Last here <When at={seen_at} />
              </>
            ) : (
              "Has not signed in yet"
            )}
          </span>
        </span>
        {me.may("own") ? (
          <select
            aria-label={`Role of ${login}`}
            value={role}
            disabled={busy}
            onChange={(event) => {
              const chosen = event.target.value;
              change("PUT", `workspace/members/${person}`, { role: chosen });
            }}
            className="rounded border border-rule bg-body px-2 py-1.5 text-small"
          >
            {roles.map(([id, words]) => (
              <option key={id} value={id}>
                {words}
              </option>
            ))}
          </select>
        ) : (
          <span className="text-small">{roleName[role]}</span>
        )}
        {(mine || me.may("own")) && (
          <button
            type="button"
            disabled={busy}
            aria-label={mine ? "Leave this workspace" : `Remove ${login}`}
            onClick={mine ? leave : () => change("DELETE", `workspace/members/${person}`)}
            className={`${textual} text-small underline`}
          >
            {mine ? "Leave" : "Remove"}
          </button>
        )}
      </div>
      <Refusing refusal={refusal} />
    </li>
  );
}

function Invite({ onChange }: { onChange: () => unknown }) {
  const { refusal, busy, change } = useChange(onChange);
  const add = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const said = Object.fromEntries(new FormData(form));
    if (await change("POST", "workspace/members", said)) form.reset();
  };
  return (
    <form onSubmit={add} className="mt-4 space-y-3 text-small">
      <div className="flex flex-wrap items-end gap-3">
        <label className="min-w-48 grow">
          GitHub name
          <input
            name="login"
            required
            maxLength={60}
            autoComplete="off"
            className={`mt-1 h-10.5 text-base ${field}`}
          />
        </label>
        <label>
          Role
          <select name="role" defaultValue="engineer" className={`mt-1 h-10.5 ${field}`}>
            {roles.map(([id, words]) => (
              <option key={id} value={id}>
                {words}
              </option>
            ))}
          </select>
        </label>
        <Button type="submit" look="quiet" disabled={busy}>
          Add
        </Button>
      </div>
      <Refusing refusal={refusal} />
    </form>
  );
}

function Account() {
  const { login } = useMe();
  const { refusal, busy, attempt } = useAttempt();
  const [sure, setSure] = useState(false);
  const forget = () =>
    attempt(async () => {
      await tell("DELETE", "me");
      location.assign("/sign-in");
    });
  return (
    <div className="mt-6 space-y-3 text-small">
      <p className="max-w-[60ch] text-muted">
        Of you, Pulli keeps your GitHub number, your GitHub name and your display name.{" "}
        <button
          type="button"
          aria-expanded={sure}
          onClick={() => setSure(!sure)}
          className={`${textual} text-text underline`}
        >
          Delete my account
        </button>
      </p>
      {sure && (
        <>
          <p className="max-w-[60ch]">
            You leave every workspace and are signed out everywhere. Your runs stay with their workspace, and
            the audit log keeps the name {login}.
          </p>
          <Button disabled={busy} onClick={forget}>
            Delete my account now
          </Button>
        </>
      )}
      <Refusing refusal={refusal} />
    </div>
  );
}

export function People({ view, onChange }: Props) {
  const { may } = useMe();
  return (
    <>
      <dl className="mb-4 grid gap-x-4 text-small sm:grid-cols-[6rem_1fr]">
        {roles.map(([id, words]) => (
          <div key={id} className="contents">
            <dt className="font-semibold">{words}</dt>
            <dd className="text-muted">{roleDoes[id]}</dd>
          </div>
        ))}
      </dl>
      <ul aria-label="Members" className="border-b border-rule">
        {view.members.map((member) => (
          <Person key={member.person} member={member} onChange={onChange} />
        ))}
      </ul>
      {may("own") && <Invite onChange={onChange} />}
      <Account />
    </>
  );
}
