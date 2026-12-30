"use client";

import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { type Accepted, type Dot, read, tell, type Workspace } from "@/api/client";
import { day, decidedLine } from "@/workspace/words";
import { Refusing, useAttempt } from "./attempt";
import { Button, field, textual } from "./button";
import { useMe } from "./me";

const later = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

export function Decide({ item, onDone }: { item: Accepted; onDone: () => unknown }) {
  const me = useMe();
  const { refusal, busy, attempt } = useAttempt();
  const [answer, setAnswer] = useState("");
  const settle = (path: string, body?: unknown) =>
    attempt(async () => {
      await tell("POST", `exceptions/${item.id}/${path}`, body);
      await onDone();
    });
  const mine = item.asker === me.person;
  const waiting = item.phase === "waiting";
  if (item.phase !== "approved" && !waiting) return null;
  return (
    <div className="mt-3 space-y-3">
      {waiting && me.may("review") && !mine && (
        <>
          <label className="block text-small">
            A word on your decision, if you like
            <input
              value={answer}
              maxLength={500}
              onChange={(event) => setAnswer(event.target.value)}
              className={`mt-1 ${field}`}
            />
          </label>
          <div className="flex flex-wrap gap-3">
            <Button disabled={busy} onClick={() => settle("decision", { approve: true, answer })}>
              Accept the risk
            </Button>
            <Button
              look="quiet"
              disabled={busy}
              onClick={() => settle("decision", { approve: false, answer })}
            >
              Decline
            </Button>
          </div>
        </>
      )}
      {waiting && me.may("review") && mine && (
        <p className="text-small text-muted">You asked for this, so another Owner or Reviewer decides.</p>
      )}
      {(mine || (me.may("review") && !waiting)) && (
        <button
          type="button"
          disabled={busy}
          onClick={() => settle("end")}
          className={`${textual} text-small underline`}
        >
          {waiting ? "Take the request back" : "End this exception now"}
        </button>
      )}
      <Refusing refusal={refusal} />
    </div>
  );
}

export function Reasons({ item }: { item: Accepted }) {
  return (
    <>
      <p>“{item.reason}”</p>
      <p className="text-muted">
        {item.asked_by} asked on {day(item.asked_at)}. {item.owner} answers for it. {decidedLine(item)}.
      </p>
    </>
  );
}

function Ask({ stack, dot, onDone }: { stack: string; dot: Dot; onDone: () => unknown }) {
  const me = useMe();
  const { refusal, busy, attempt } = useAttempt();
  const { data } = useQuery({
    queryKey: ["workspace", "view"],
    queryFn: () => read<Workspace>("workspace"),
  });
  const ask = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const said = new FormData(event.currentTarget);
    attempt(async () => {
      await tell("POST", `stacks/${stack}/exceptions`, {
        dot: dot.id,
        reason: said.get("reason"),
        owner: Number(said.get("owner")),
        expires: said.get("expires"),
      });
      await onDone();
    });
  };
  if (!data) return null;
  return (
    <form onSubmit={ask} className="mt-3 space-y-3">
      <label className="block">
        Why the risk is acceptable
        <textarea
          name="reason"
          required
          minLength={10}
          maxLength={500}
          rows={3}
          className={`mt-1 ${field}`}
        />
      </label>
      <label className="block">
        Who answers for it
        <select name="owner" defaultValue={me.person ?? undefined} className={`mt-1 ${field}`}>
          {data.members.map(({ person, login }) => (
            <option key={person} value={person}>
              {login}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        Last day
        <input
          type="date"
          name="expires"
          required
          min={later(1)}
          max={later(365)}
          defaultValue={later(30)}
          className={`mt-1 ${field}`}
        />
      </label>
      <Button type="submit" disabled={busy}>
        Ask for approval
      </Button>
      <Refusing refusal={refusal} />
    </form>
  );
}

type Props = { stack: string; dot: Dot; exceptions: Accepted[]; onDone: () => unknown };

export function Risk({ stack, dot, exceptions, onDone }: Props) {
  const me = useMe();
  const [asking, setAsking] = useState(false);
  const item = exceptions.find(({ phase }) => phase === "approved" || phase === "waiting") ?? exceptions[0];
  const standing = item && item.phase !== "declined" && item.phase !== "ended";
  const done = async () => {
    await onDone();
    setAsking(false);
  };
  if (!me.sign_in) return null;
  return (
    <div className="mt-4 border-t border-rule pt-3">
      {item && <Reasons item={item} />}
      {standing && <Decide item={item} onDone={done} />}
      {!standing && me.may("build") && !asking && (
        <button type="button" onClick={() => setAsking(true)} className="mt-1 underline underline-offset-4">
          Ask to accept this risk
        </button>
      )}
      {asking && !standing && <Ask stack={stack} dot={dot} onDone={done} />}
    </div>
  );
}
