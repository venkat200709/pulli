import Link from "next/link";
import type { Given } from "@/api/client";
import { type Round, refused, roundName } from "@/run/view";
import { quiet } from "./button";
import { Notice } from "./notice";

type Props = { round: Round; given: Given | null; change: string | null };

export function Problems({ round, given, change }: Props) {
  const name = roundName(round.number, given);
  if (round.accepted === false)
    return (
      <Notice title={`${name} was rejected`}>
        <ul>
          {round.reasons.slice(0, 4).map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
        {round.reasons.length > 4 && <p>And {round.reasons.length - 4} more reasons</p>}
      </Notice>
    );
  if (!round.problems.length) return null;
  const mine = given && !round.number;
  const title = refused(round)
    ? "This code was refused before any tool ran it"
    : mine
      ? "Terraform cannot plan this code"
      : `${name} did not validate`;
  return (
    <Notice
      title={title}
      actions={
        mine &&
        change && (
          <Link href={change} className={quiet}>
            Change the code
          </Link>
        )
      }
    >
      <ul>
        {round.problems.map((problem) => (
          <li key={`${problem.line}${problem.summary}`}>
            {problem.line ? `Line ${problem.line}: ` : ""}
            {problem.summary}
          </li>
        ))}
      </ul>
    </Notice>
  );
}
