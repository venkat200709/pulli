"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useMemo } from "react";
import type { RunEvent } from "@/api/client";
import { spent } from "@/run/replay";
import { dotsIn, headline, missingIn, project, type RunView, type Shown, type State } from "@/run/view";
import { Frame } from "./frame";
import { kindOf, kindWord } from "./kinds";
import { Kolam } from "./kolam";
import { StateMark } from "./state-mark";

const ChangesView = dynamic(() => import("./changes-view"), { ssr: false });

type Side = { view: RunView; dots: Shown[]; said: string; code: string };

function sideOf(events: RunEvent[]): Side {
  const view = project(events[0]?.run ?? "", events);
  const round = view.rounds.find((item) => item.number === view.current);
  const dots = dotsIn(view, round);
  const said = view.outside ? "Nothing was written" : headline(dots, missingIn(view, round));
  return { view, dots, said, code: round?.code ?? "" };
}

const worst = (states: State[]): State =>
  (["open", "excepted", "unproven"] as const).find((state) => states.includes(state)) ?? "holds";

function checksOf(sides: Side[]) {
  const found = new Map<string, { title: string; number: string; states: State[][] }>();
  sides.forEach(({ dots }, at) => {
    for (const { control, title, number, state } of dots) {
      const row = found.get(control) ?? { title, number, states: sides.map(() => []) };
      row.states[at]?.push(state);
      found.set(control, row);
    }
  });
  const rows = [...found].map(([control, { title, number, states }]) => {
    const each = states.map((items) => (items.length ? worst(items) : null));
    const shared = !each.includes(null);
    return { control, title, number, each, shared, differs: shared && each[0] !== each[1] };
  });
  const rank = (row: (typeof rows)[number]) => (row.differs ? 0 : row.shared ? 1 : 2);
  return rows.sort((one, other) => rank(one) - rank(other));
}

function contents({ intent, dots }: RunView): string {
  const types = [...(intent?.resources ?? []), ...(intent?.extras ?? [])].map((part) => part.type);
  const seen = types.length ? types : [...new Set(dots.map((dot) => dot.resource))].map(kindOf);
  const counted = new Map<string, number>();
  for (const type of seen) counted.set(type, (counted.get(type) ?? 0) + 1);
  return [...counted]
    .map(([type, many]) => (many > 1 ? `${kindWord(type)} (${many})` : kindWord(type)))
    .join(", ");
}

function facts({ view, said, code }: Side): Record<string, string> {
  const rounds = view.rounds.filter((round) => round.number && !round.adds.length).length;
  return {
    Result: said,
    "What it builds": contents(view) || "nothing",
    Region: view.intent?.region ?? "",
    Data: view.given ? "" : (view.intent?.sensitivity ?? ""),
    "Repair rounds": String(rounds),
    "Lines of code": String(code ? code.split("\n").length : 0),
    "Time taken": view.ended ? spent(Date.parse(view.ended) - Date.parse(view.started)) : "not finished",
  };
}

function Mark({ state }: { state: State | null }) {
  return state ? <StateMark state={state} /> : <span className="text-small text-muted">absent</span>;
}

type Props = { logs: [RunEvent[], RunEvent[]] };

export function Compare({ logs: [first, second] }: Props) {
  const one = useMemo(() => sideOf(first), [first]);
  const other = useMemo(() => sideOf(second), [second]);
  const sides = [one, other];
  const checks = checksOf(sides);
  const shared = checks.filter((check) => check.shared).length;
  const differing = checks.filter((check) => check.differs).length;
  const said = !shared
    ? "The runs have no check in common"
    : differing
      ? `${differing} of ${shared} shared checks ${differing === 1 ? "differs" : "differ"}`
      : shared === 1
        ? "The one shared check agrees"
        : `All ${shared} shared checks agree`;
  const [left, right] = [facts(one), facts(other)];
  return (
    <Frame
      strip={{ text: said }}
      border={
        <>
          <div className="grid grid-cols-2 gap-6 pt-4 pb-8 wide:pt-14">
            {sides.map(({ view, dots, said: result }, at) => (
              <figure key={`${view.id}${at ? "b" : "a"}`} className="flex min-w-0 flex-col justify-end">
                {dots.length > 0 && <Kolam run={view.id} dots={dots} label={result} />}
                <figcaption className="mt-3 text-center text-small text-muted">
                  {at ? "Second" : "First"} run
                </figcaption>
              </figure>
            ))}
          </div>
          <h2 className="wide mb-4 text-title">{said}</h2>
          {checks.length > 0 && (
            <table className="w-full border-collapse text-left text-small">
              <thead className="text-muted">
                <tr>
                  <th className="py-2 font-normal">Check</th>
                  <th className="w-16 py-2 font-normal">First</th>
                  <th className="w-16 py-2 font-normal">Second</th>
                </tr>
              </thead>
              <tbody>
                {checks.map(({ control, title, number, each: [a = null, b = null], differs }) => (
                  <tr key={control} className="border-t border-rule">
                    <th scope="row" className={`py-2.5 pr-3 ${differs ? "font-semibold" : "font-normal"}`}>
                      {title} <span className="code text-[13px] font-normal text-muted">{number}</span>
                    </th>
                    <td className="py-2.5">
                      <Mark state={a} />
                    </td>
                    <td className="py-2.5">
                      <Mark state={b} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      }
    >
      <div className="px-5 pb-8 sm:px-8 wide:px-14">
        <h1 className="wide text-large sm:text-display">Two runs side by side</h1>
        <table className="dense mt-8 w-full table-fixed border-collapse text-left align-top">
          <thead>
            <tr>
              <td className="w-24 sm:w-36" />
              {sides.map(({ view }, at) => (
                <th
                  key={`${view.id}${at ? "b" : "a"}`}
                  scope="col"
                  className="pr-4 pb-4 align-top font-semibold"
                >
                  <Link
                    href={`/runs/${view.id}`}
                    className="line-clamp-4 break-words underline underline-offset-4"
                  >
                    {view.request}
                  </Link>
                  <span className="code text-[13px] font-normal text-muted">{view.id}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.keys(left)
              .filter((name) => left[name] || right[name])
              .map((name) => (
                <tr key={name} className="border-t border-rule">
                  <th scope="row" className="py-2.5 pr-3 text-small font-normal text-muted">
                    {name}
                  </th>
                  {[left, right].map((side, at) => (
                    <td
                      key={at ? "b" : "a"}
                      className={`py-2.5 pr-4 break-words ${left[name] === right[name] ? "" : "font-semibold"}`}
                    >
                      {side[name] || "not stated"}
                    </td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <section aria-labelledby="code" className="grow bg-deep">
        <h2 id="code" className="px-5 pt-5 pb-3 text-lead font-semibold sm:px-8 wide:px-14">
          How the code differs, from the first run to the second
        </h2>
        <ChangesView split before={one.code} after={other.code} names={["the first run", "the second run"]} />
      </section>
    </Frame>
  );
}
