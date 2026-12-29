import Link from "next/link";
import type { BenchmarkRun, Result, Turn } from "@/api/client";
import { armGets, armName, arms, ruleWords, sayRun, standingOf, whyWords } from "@/benchmark/words";
import { Frame } from "./frame";
import { kindWord } from "./kinds";
import { PlainCode } from "./plain-code";
import { RunMark } from "./run-mark";
import { StateMark } from "./state-mark";

const wide = "px-5 sm:px-8 wide:px-14";
const many = (count: number, one: string, more: string) => `${count} ${count === 1 ? one : more}`;

function Step({ turn }: { turn: Turn }) {
  const says = turn.valid
    ? `${many(turn.open ?? 0, "check", "checks")} open${turn.lost ? `, ${many(turn.lost, "thing", "things")} lost` : ""}`
    : "Does not plan";
  const why = turn.reasons.length ? turn.reasons : turn.problems;
  return (
    <li className="border-t border-rule py-3">
      <span className="flex justify-between gap-4">
        <span className="font-semibold">{turn.number ? `Repair ${turn.number}` : "First draft"}</span>
        {turn.number > 0 && <span className="text-small">{turn.accepted ? "kept" : "rejected"}</span>}
      </span>
      <span className="block text-small text-muted">{says}</span>
      {turn.accepted === false && turn.rules[0] && (
        <span className="block text-small">{ruleWords[turn.rules[0]]}</span>
      )}
      {why.length > 0 && (
        <ul className="mt-1 text-small text-muted">
          {why.slice(0, 3).map((reason) => (
            <li key={reason} className="wrap-anywhere">
              {reason}
            </li>
          ))}
          {why.length > 3 && <li>And {why.length - 3} more</li>}
        </ul>
      )}
    </li>
  );
}

function Findings({ found }: { found: BenchmarkRun }) {
  const { attempt, lacks, titles } = found;
  const { verdict } = attempt;
  if (!verdict.valid)
    return (
      <>
        <p className="font-semibold">{whyWords[verdict.why ?? "not_valid"]}</p>
        <p className="mt-1 text-small text-muted wrap-anywhere">{attempt.refused ?? verdict.says}</p>
      </>
    );
  return (
    <ul>
      {verdict.open.map((item) => (
        <li
          key={`${item.control}${item.resource}`}
          className="grid grid-cols-[auto_1fr_auto] gap-x-3 border-t border-rule py-3"
        >
          <span className="pt-1">
            <StateMark state="open" />
          </span>
          <span>
            <span className="block font-semibold">{titles[item.control] ?? item.control}</span>
            <span className="code block text-[13px] text-muted wrap-anywhere">{item.resource}</span>
          </span>
          <span className="code pt-1 text-[13px] text-muted">{item.number}</span>
        </li>
      ))}
      {lacks.map((item) => (
        <li key={item.need} className="border-t border-rule py-3">
          <span className="font-semibold">The {kindWord(item.kind)}</span> {item.says.join(", ")}
        </li>
      ))}
      {verdict.failed_requirements.map((name) => (
        <li key={name} className="border-t border-rule py-3">
          <span className="font-semibold">IaC-Eval's own check fails</span>{" "}
          <span className="code text-[13px] text-muted wrap-anywhere">{name}</span>
        </li>
      ))}
      {attempt.verdict.open.length + lacks.length + verdict.failed_requirements.length === 0 && (
        <li className="border-t border-rule py-3 text-muted">
          {many(verdict.dots, "check applies and it holds", "checks apply and all hold")}. Nothing that the
          request names is missing.
        </li>
      )}
    </ul>
  );
}

export function BenchmarkRunPage({ result, found }: { result: Result; found: BenchmarkRun }) {
  const { attempt } = found;
  const { verdict } = attempt;
  const others = result.runs.filter((run) => run.case === attempt.case);
  const brief = others.find((run) => run.run === attempt.run);
  const said = brief ? sayRun(brief) : "";
  const notes = [
    attempt.cut_off && "The answer was cut off at the longest length allowed.",
    verdict.holds_a_secret && "The file has a password written into it. The benchmark counts that apart.",
    verdict.stand_ins.length && `Got a value from the judge for: ${verdict.stand_ins.join(", ")}.`,
  ].filter(Boolean);
  const facts = [
    ["Model", attempt.model],
    ["Tokens", `${attempt.prompt_tokens} read, ${attempt.output_tokens} written`],
    ["Model time", `${Math.round(attempt.model_seconds)} seconds`],
    ["Resources", verdict.valid ? String(verdict.resources) : "none planned"],
    ["Run", attempt.run],
  ];
  return (
    <Frame
      name="What the judge found"
      strip={{ drawing: brief && <RunMark standing={standingOf(brief)} />, text: said }}
      border={
        <>
          <h2 className="wide flex items-center gap-3 pt-4 pb-5 text-title wide:pt-16">
            {brief && <RunMark standing={standingOf(brief)} />}
            {said}
          </h2>
          <Findings found={found} />
          {attempt.turns.length > 1 && (
            <>
              <h3 className="mt-8 pb-2 font-semibold">How it got there</h3>
              <ol>
                {attempt.turns.map((turn) => (
                  <Step key={turn.number} turn={turn} />
                ))}
              </ol>
            </>
          )}
          {notes.length > 0 && (
            <ul className="mt-6 space-y-1 text-small text-muted">
              {notes.map((note) => (
                <li key={String(note)}>{note}</li>
              ))}
            </ul>
          )}
          <dl className="mt-6 text-small">
            {facts.map(([name, text]) => (
              <div key={name} className="grid grid-cols-[6rem_1fr] gap-x-3 border-t border-rule py-2">
                <dt className="text-muted">{name}</dt>
                <dd className="wrap-anywhere">{text}</dd>
              </div>
            ))}
          </dl>
        </>
      }
    >
      <div className={wide}>
        <p className="text-small">
          <Link
            href={`/benchmarks?model=${result.name}&group=${attempt.group}`}
            className="underline underline-offset-4"
          >
            All benchmark runs
          </Link>
        </p>
        <h1 className="wide mt-3 text-title sm:text-large">{found.request}</h1>
        <p className="mt-3 max-w-[60ch] text-muted">
          {armName[attempt.arm]}, run {attempt.repeat}. {armGets[attempt.arm]}
        </p>
        <nav aria-label="Runs of this prompt" className="mt-6 flex flex-wrap gap-x-7 gap-y-3">
          {arms.map((arm) => (
            <span key={arm}>
              <span className="block text-small text-muted">{armName[arm]}</span>
              <span className="-mx-1 flex">
                {others
                  .filter((run) => run.arm === arm)
                  .map((run) => (
                    <Link
                      key={run.run}
                      href={`/benchmarks/${result.name}/${run.run}`}
                      aria-current={run.run === attempt.run ? "page" : undefined}
                      aria-label={`${armName[arm]}, run ${run.repeat}: ${sayRun(run)}`}
                      className="flex size-8 items-center justify-center rounded transition-colors duration-150 hover:bg-raised aria-[current]:bg-raised"
                    >
                      <RunMark standing={standingOf(run)} />
                    </Link>
                  ))}
              </span>
            </span>
          ))}
        </nav>
      </div>
      <div className="mt-8 grow bg-deep py-4">
        {attempt.code ? (
          <PlainCode code={attempt.code} label={`Answer of ${attempt.run}`} />
        ) : (
          <p className={`${wide} text-muted`}>There is no code. {attempt.refused}</p>
        )}
      </div>
    </Frame>
  );
}
