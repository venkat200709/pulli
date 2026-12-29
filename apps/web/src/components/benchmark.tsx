import Link from "next/link";
import type { ArmNumbers, Brief, GroupNumbers, Result } from "@/api/client";
import {
  armGets,
  armName,
  armShort,
  arms,
  groupName,
  groupOf,
  groupSays,
  inside,
  often,
  percent,
  points,
  ruleWords,
  sayRun,
  standingOf,
} from "@/benchmark/words";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { RunMark } from "./run-mark";

const wide = "px-5 sm:px-8 wide:px-14";
const ticks = [0, 25, 50, 75, 100];
const whole = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 0 });
const short = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1 });

type Chosen = { result: Result; group: GroupNumbers };

function Options({
  label,
  items,
}: {
  label: string;
  items: { name: string; href: string; here: boolean }[];
}) {
  return (
    <nav aria-label={label} className="flex w-fit flex-wrap rounded border border-rule text-small">
      {items.map(({ name, href, here }) => (
        <Link
          key={href}
          href={href}
          scroll={false}
          aria-current={here || undefined}
          className="px-3.5 py-1.5 text-muted transition-colors duration-150 hover:text-text aria-[current]:bg-raised aria-[current]:font-semibold aria-[current]:text-text"
        >
          {name}
        </Link>
      ))}
    </nav>
  );
}

function Shares({ group }: { group: GroupNumbers }) {
  return (
    <figure className="mt-8">
      <figcaption>
        <h2 className="text-lead font-semibold">Runs that are secure and hold everything asked for</h2>
        <p className="text-small text-muted">
          The dot is the share of runs that pass. The line around it is the 95 % interval.
        </p>
      </figcaption>
      <ul className="mt-5 space-y-5">
        {group.arms.map(({ arm, passed }) => {
          const ours = arm === "retrieved" || arm === "repaired";
          return (
            <li key={arm} className="grid gap-x-6 gap-y-1 sm:grid-cols-[14rem_1fr] sm:items-center">
              <span>
                <span className="font-semibold">{armName[arm]}</span>
                <span className="block text-small text-muted sm:pr-2">{armGets[arm]}</span>
              </span>
              <span className="grid grid-cols-[1fr_6.5rem] items-center gap-4">
                <span aria-hidden="true" className={`relative h-10 ${ours ? "text-holds" : "text-muted"}`}>
                  {ticks.map((tick) => (
                    <span
                      key={tick}
                      className="absolute inset-y-0 border-l border-rule"
                      style={{ left: `${tick}%` }}
                    />
                  ))}
                  <span
                    className="absolute top-1/2 h-1 -translate-y-1/2 rounded bg-current opacity-50"
                    style={{ left: `${passed.low * 100}%`, width: `${(passed.high - passed.low) * 100}%` }}
                  />
                  <span
                    className="absolute top-1/2 size-3.5 -translate-1/2 rounded-full bg-current ring-2 ring-body"
                    style={{ left: `${passed.value * 100}%` }}
                  />
                </span>
                <span className="whitespace-nowrap">
                  <span className="wide text-title tabular-nums">{percent(passed.value)}</span>
                  <span className="block text-small text-muted tabular-nums">
                    {percent(passed.low)} to {percent(passed.high)}
                  </span>
                </span>
              </span>
            </li>
          );
        })}
        <li aria-hidden="true" className="grid gap-x-6 sm:grid-cols-[14rem_1fr]">
          <span className="max-sm:hidden" />
          <span className="grid grid-cols-[1fr_6.5rem] gap-4 text-small text-muted">
            <span className="flex justify-between">
              {ticks.map((tick) => (
                <span key={tick} className="flex w-0 justify-center tabular-nums">
                  {tick}
                </span>
              ))}
            </span>
          </span>
        </li>
      </ul>
    </figure>
  );
}

function Gains({ group }: { group: GroupNumbers }) {
  return (
    <section className="mt-10">
      <h2 className="text-lead font-semibold">What each step adds</h2>
      <p className="text-small text-muted">
        Both sides get the same prompts. An interval that holds zero proves nothing.
      </p>
      <ul className="mt-3 border-b border-rule">
        {group.differences.map(({ better, than, points: gap, cases_won, cases_lost, cases_tied }) => (
          <li
            key={`${better}${than}`}
            className="grid gap-x-6 border-t border-rule py-3 sm:grid-cols-[1fr_auto]"
          >
            <span>
              {armName[better]} <span className="text-muted">against</span> {inside(armName[than])}
            </span>
            <span className="tabular-nums sm:text-right">
              <span className="font-semibold">{points(gap.value)} points</span>{" "}
              <span className="text-small text-muted">
                ({points(gap.low)} to {points(gap.high)}). Better on {cases_won}, worse on {cases_lost}, equal
                on {cases_tied} prompts
              </span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

const measures: [string, (arm: ArmNumbers) => string][] = [
  ["Plans without an error", (arm) => percent(arm.valid.value)],
  ["Every check holds", (arm) => percent(arm.secure.value)],
  ["Holds everything asked for", (arm) => percent(arm.intact.value)],
  [
    "Open checks in a valid file",
    (arm) => (arm.open_checks === null ? "none valid" : short.format(arm.open_checks)),
  ],
  ["Files with a password in them", (arm) => whole.format(arm.secrets)],
  ["Answers that were cut off", (arm) => whole.format(arm.cut_off)],
  ["Tokens written for a run", (arm) => whole.format(arm.output_tokens)],
  ["Minutes the model writes", (arm) => short.format(arm.model_seconds / 60)],
];

function Rest({ group }: { group: GroupNumbers }) {
  return (
    <section className="mt-10">
      <h2 id="rest" className="text-lead font-semibold">
        What else was measured
      </h2>
      <section aria-labelledby="rest" tabIndex={0} className="mt-3 overflow-x-auto">
        <table className="w-full border-b border-rule text-small">
          <thead>
            <tr className="text-left align-bottom text-muted">
              <th className="py-2 pr-4 font-normal">Average of all runs</th>
              {group.arms.map(({ arm }) => (
                <th key={arm} className="w-[17%] py-2 pl-3 text-right font-normal">
                  <span className="sm:hidden">{armShort[arm]}</span>
                  <span className="max-sm:hidden">{armName[arm]}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {measures.map(([name, read]) => (
              <tr key={name} className="border-t border-rule">
                <th scope="row" className="py-2 pr-4 text-left font-normal">
                  {name}
                </th>
                {group.arms.map((arm) => (
                  <td key={arm.arm} className="py-2 pl-3 text-right tabular-nums">
                    {read(arm)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </section>
  );
}

function Runs({ result, group }: Chosen) {
  const cases = result.cases.filter((item) => item.group === group.group);
  return (
    <section className="mt-12 mb-10">
      <div className={wide}>
        <h2 className="text-lead font-semibold">Every run</h2>
        <p className="flex flex-wrap gap-x-5 gap-y-1 pt-1 text-small text-muted">
          <span className="flex items-center gap-1.5">
            <RunMark standing="passed" /> passed
          </span>
          <span className="flex items-center gap-1.5">
            <RunMark standing="short" /> a check is open or something is missing
          </span>
          <span className="flex items-center gap-1.5">
            <RunMark standing="broken" /> does not plan
          </span>
        </p>
      </div>
      <ul aria-label="Every run" className="mt-4 border-b border-rule">
        {cases.map((item) => (
          <li
            key={item.id}
            className={`grid gap-x-6 gap-y-2 border-t border-rule py-3 wide:grid-cols-[1fr_auto] ${wide}`}
          >
            <span>
              <span className="line-clamp-3 text-small">{item.request}</span>
              <span className="code text-[13px] text-muted">
                {item.id}, {item.service}
              </span>
            </span>
            <span className="grid grid-cols-4 gap-x-3 sm:w-fit sm:gap-x-5">
              {arms.map((arm) => (
                <span key={arm}>
                  <span aria-hidden="true" className="dense block text-[13px] text-muted">
                    {armShort[arm]}
                  </span>
                  <span className="-mx-1 flex">
                    {result.runs
                      .filter((run) => run.case === item.id && run.arm === arm)
                      .map((run) => (
                        <RunLink key={run.run} result={result} run={run} />
                      ))}
                  </span>
                </span>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function RunLink({ result, run }: { result: Result; run: Brief }) {
  const says = `${armName[run.arm]}, run ${run.repeat}: ${sayRun(run)}`;
  return (
    <Link
      href={`/benchmarks/${result.name}/${run.run}`}
      prefetch={false}
      title={says}
      aria-label={`${run.case}. ${says}`}
      className="flex size-7 items-center justify-center rounded transition-colors duration-150 hover:bg-raised"
    >
      <RunMark standing={standingOf(run)} />
    </Link>
  );
}

function Models({ results, group }: { results: Result[]; group: string }) {
  const rows = results.flatMap((result) => {
    const found = result.groups.find((item) => item.group === group);
    return found ? [{ result, arms: found.arms }] : [];
  });
  if (rows.length < 2) return null;
  return (
    <section className="mt-10">
      <h2 className="text-lead font-semibold">The models side by side</h2>
      <ul className="mt-3 border-b border-rule">
        {rows.map(({ result, arms: found }) => (
          <li key={result.name} className="grid gap-x-6 border-t border-rule py-3 sm:grid-cols-[1fr_auto]">
            <Link
              href={`/benchmarks?model=${result.name}&group=${group}`}
              className="underline underline-offset-4"
            >
              {result.model}
            </Link>
            <span className="text-small tabular-nums">
              {found
                .filter(({ arm }) => arm === "told" || arm === "repaired")
                .map(({ arm, passed }) => `${armName[arm]} ${percent(passed.value)}`)
                .join(", ")}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Method({ result, group }: Chosen) {
  const cases = result.cases.filter((item) => item.group === group.group);
  const mine = result.runs.filter((run) => run.arm === "repaired");
  const dots = cases.map((item) => {
    const all = mine.every((run) => run.case !== item.id || run.passed);
    return { id: item.id, state: all ? ("holds" as const) : ("open" as const) };
  });
  const held = dots.filter((dot) => dot.state === "holds").length;
  const runs = result.repeats === 1 ? "their run" : `all ${result.repeats} runs`;
  const said = `${held} of ${dots.length} prompts pass in ${runs}`;
  const rejected = result.repairs_rejected.map(
    ({ rule, count }) => `${ruleWords[rule] ?? rule}, ${count} ${count === 1 ? "time" : "times"}`,
  );
  const lines = [
    ["Model", `${result.model}, ${result.digest?.replace("sha256:", "").slice(0, 12) ?? "no digest"}`],
    ["Runs", `${result.runs.length}, each prompt ${often(result.repeats)} in each of the four ways`],
    ["Finished", result.finished],
    [
      "Written on",
      Object.entries(result.machines)
        .map(([machine, count]) => `${machine}, ${count} answers`)
        .join("; "),
    ],
    [
      "Repairs",
      `${result.repairs} tried. ${rejected.length ? `Rejected: ${rejected.join("; ")}` : "None rejected"}`,
    ],
  ];
  return {
    said,
    drawing: <Kolam small run={result.name} dots={dots} />,
    border: (
      <>
        <div className="py-6 wide:pt-16">
          <Kolam run={result.name} dots={dots} label={said} />
        </div>
        <h2 className="wide text-title">{said}</h2>
        <p className="mt-2 text-small text-muted">
          Each dot is one prompt after Pulli's repairs. The line closes only where every run passed.
        </p>
        <dl className="mt-6 text-small">
          {lines.map(([name, text]) => (
            <div key={name} className="grid grid-cols-[5.5rem_1fr] gap-x-3 border-t border-rule py-2.5">
              <dt className="text-muted">{name}</dt>
              <dd className="wrap-anywhere">{text}</dd>
            </div>
          ))}
        </dl>
        <p className="border-t border-rule pt-3 text-small">
          <a href={result.source} className="underline underline-offset-4">
            Every question and answer, word for word
          </a>
        </p>
        <p className="mt-3 text-small text-muted">
          The judge knows only the controls that Pulli checks. A run that passes here can still be unsafe in a
          way that no check looks for.
        </p>
      </>
    ),
  };
}

export function NotRun() {
  return (
    <Frame
      name="Benchmark"
      strip={{ text: "The benchmark has not been run" }}
      border={<h2 className="wide pt-4 text-title wide:pt-16">There is no result to show</h2>}
    >
      <div className={`${wide} pb-10`}>
        <h1 className="wide text-large sm:text-display">Benchmarks</h1>
        <p className="mt-4 max-w-[60ch]">
          The benchmark has not been run on this version of Pulli. This page shows numbers only from result
          files, and there are none.
        </p>
      </div>
    </Frame>
  );
}

export function Benchmark({
  results,
  model,
  group: asked,
}: {
  results: Result[];
  model: string | undefined;
  group: string | undefined;
}) {
  const result = results.find((item) => item.name === model) ?? results[0];
  const group = result && groupOf(result, asked);
  if (!result || !group) return <NotRun />;
  const { said, drawing, border } = Method({ result, group });
  const to = (name: string, chosen: string) => `/benchmarks?model=${name}&group=${chosen}`;
  return (
    <Frame name="How it was measured" strip={{ drawing, text: said }} border={border}>
      <div className={wide}>
        <h1 className="wide text-large sm:text-display">Benchmarks</h1>
        <p className="mt-3 max-w-[60ch] text-muted">
          The same requests go to the same model in four ways. One judge checks every answer.
        </p>
        <div className="mt-6 flex flex-wrap gap-x-6 gap-y-3">
          {results.length > 1 && (
            <Options
              label="Model"
              items={results.map((item) => ({
                name: item.model,
                href: to(item.name, group.group),
                here: item === result,
              }))}
            />
          )}
          <Options
            label="Prompts"
            items={result.groups.map((item) => ({
              name: `${groupName[item.group] ?? item.group}, ${item.cases}`,
              href: to(result.name, item.group),
              here: item === group,
            }))}
          />
        </div>
        <p className="mt-3 text-small text-muted">{groupSays[group.group]}</p>
        <Shares group={group} />
        <Gains group={group} />
        <Rest group={group} />
        <Models results={results} group={group.group} />
      </div>
      <Runs result={result} group={group} />
    </Frame>
  );
}
