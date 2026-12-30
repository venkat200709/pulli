"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { tell } from "@/api/client";
import { aboutWords } from "@/workspace/words";
import { Refusing, useAttempt } from "./attempt";
import { Button, field, textual } from "./button";
import { useMe } from "./me";

export function After({ run }: { run: string }) {
  const router = useRouter();
  const { may } = useMe();
  const { refusal, busy, attempt } = useAttempt();
  const [open, setOpen] = useState<"feedback" | "delete" | null>(null);
  const [thanked, setThanked] = useState(false);

  const say = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const said = Object.fromEntries(new FormData(event.currentTarget));
    attempt(async () => {
      await tell("POST", `runs/${run}/feedback`, said);
      setOpen(null);
      setThanked(true);
    });
  };
  const remove = () =>
    attempt(async () => {
      await tell("DELETE", `runs/${run}`);
      router.push("/runs");
    });
  const toggle = (item: "feedback" | "delete") => setOpen(open === item ? null : item);

  return (
    <section
      aria-label="About this run"
      className="space-y-4 border-t border-rule px-5 py-6 text-small sm:px-8 wide:px-14"
    >
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        <button
          type="button"
          aria-expanded={open === "feedback"}
          onClick={() => toggle("feedback")}
          className={`${textual} underline`}
        >
          Say what is wrong
        </button>
        {may("own") && (
          <button
            type="button"
            aria-expanded={open === "delete"}
            onClick={() => toggle("delete")}
            className={`${textual} underline`}
          >
            Delete this run
          </button>
        )}
      </div>
      <p role="status" className="empty:hidden">
        {thanked && "Thank you. It is on the list of the Workspace page."}
      </p>
      {open === "feedback" && (
        <form onSubmit={say} className="max-w-xl space-y-3">
          <label className="block">
            What it is about
            <select name="about" className={`mt-1 ${field}`}>
              {Object.entries(aboutWords).map(([about, words]) => (
                <option key={about} value={about}>
                  {words}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            What you saw, and what you expected
            <textarea
              name="words"
              required
              minLength={5}
              maxLength={1000}
              rows={3}
              className={`mt-1 ${field}`}
            />
          </label>
          <Button type="submit" disabled={busy}>
            Send it
          </Button>
        </form>
      )}
      {open === "delete" && (
        <div className="max-w-xl space-y-3">
          <p>
            This deletes the run, its files, its shared link and the stack that was saved from it. Only a
            backup can bring them back.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button disabled={busy} onClick={remove}>
              Delete it
            </Button>
            <Button look="quiet" onClick={() => setOpen(null)}>
              Keep it
            </Button>
          </div>
        </div>
      )}
      <Refusing refusal={refusal} />
    </section>
  );
}
