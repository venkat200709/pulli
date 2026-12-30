"use client";

import Link from "next/link";
import { quiet } from "./button";
import { useMe } from "./me";
import { Notice } from "./notice";

export function Trial() {
  const { trial } = useMe();
  if (!trial) return null;
  if (!trial.left)
    return (
      <div className="mt-6">
        <Notice
          title="No live runs are left for today"
          actions={
            <Link href="/recorded" className={quiet}>
              Look at recorded runs
            </Link>
          }
        >
          Tomorrow there are new ones. The recorded runs are real ones, with their code and evidence.
        </Notice>
      </div>
    );
  return (
    <p className="mt-4 max-w-[62ch] text-small text-muted">
      You can start {trial.left} live {trial.left === 1 ? "run" : "runs"} today, and everything in them is
      deleted after a day.
      {trial.model_at &&
        ` What you write goes to a language model at ${trial.model_at}, so leave out anything private.`}
    </p>
  );
}
