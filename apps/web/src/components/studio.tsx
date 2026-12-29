"use client";

import { Tabs } from "@base-ui/react/tabs";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type Intent, type Library, type Refusal, Refused, type RunEvent, send } from "@/api/client";
import { changedLines } from "@/run/lines";
import { marksFor } from "@/run/marks";
import { useRun } from "@/run/use-run";
import { dotsIn, headline, missingIn, type Round, type RunView, roundName, roundNote } from "@/run/view";
import { Button, primary } from "./button";
import { Evidence } from "./evidence";
import { Facts } from "./facts";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { Notice } from "./notice";
import { RequestBox } from "./request-box";
import { StateMark } from "./state-mark";
import { Status } from "./status";

const CodeView = dynamic(() => import("./code-view"), { ssr: false });
const REJECTED_FOR = 1600;

const written = (round: Round) => round.code !== null || round.text !== "";

function useFollowed(view: RunView) {
  const latest = view.rounds.findLast(written);
  const goal = view.ended || latest?.accepted === false ? view.current : (latest?.number ?? 0);
  const [shown, setShown] = useState(goal);
  const [picked, setPicked] = useState<number | null>(null);
  const rejected = view.rounds.find((round) => round.number === shown)?.accepted === false;
  useEffect(() => {
    if (goal === shown) return;
    const timer = setTimeout(() => setShown(goal), rejected ? REJECTED_FOR : 0);
    return () => clearTimeout(timer);
  }, [goal, shown, rejected]);
  return { number: picked ?? shown, pick: setPicked };
}

function useClosing(view: RunView) {
  const live = useRef(!view.ended);
  const [closing, setClosing] = useState(false);
  useEffect(() => {
    if (!live.current || view.outcome !== "closed") return;
    live.current = false;
    setClosing(true);
    const timer = setTimeout(() => setClosing(false), 3200);
    return () => clearTimeout(timer);
  }, [view.outcome]);
  return closing;
}

function Problems({ round }: { round: Round }) {
  if (round.accepted === false)
    return (
      <Notice title={`${roundName(round.number)} was rejected`}>
        <ul>
          {round.reasons.slice(0, 4).map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
        {round.reasons.length > 4 && <p>And {round.reasons.length - 4} more reasons</p>}
      </Notice>
    );
  if (!round.problems.length) return null;
  const screened = round.problems.some((problem) => problem.stage === "screen");
  return (
    <Notice
      title={
        screened
          ? "This code was refused before any tool ran it"
          : `${roundName(round.number)} did not validate`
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

function Ending({ view, onAgain }: { view: RunView; onAgain: () => void }) {
  if (!view.outcome) return null;
  const download = (
    <a href={`/api/runs/${view.id}/evidence.zip`} className={primary}>
      Download the evidence
    </a>
  );
  if (view.outcome === "closed") return download;
  return (
    <>
      {download}
      <Button look="quiet" onClick={onAgain}>
        Write it again
      </Button>
    </>
  );
}

export function Studio({ id, log, library }: { id: string; log: RunEvent[]; library: Library }) {
  const router = useRouter();
  const { view, connected } = useRun(id, log);
  const { number, pick } = useFollowed(view);
  const closing = useClosing(view);
  const [request, setRequest] = useState(view.request);
  const [chosen, setChosen] = useState<string | null>(null);
  const [line, setLine] = useState<number | null>(null);
  const [refusal, setRefusal] = useState<Refusal | null>(null);

  const rounds = view.rounds.filter(written);
  const round = rounds.find((item) => item.number === number);
  const dots = useMemo(() => dotsIn(view, round), [view, round]);
  const code = round?.code ?? round?.text ?? "";
  const base = round?.number ? view.rounds.find((item) => item.number === round.base)?.code : null;
  const changed = useMemo(
    () => (base && round?.code ? changedLines(base, round.code) : new Set<number>()),
    [base, round?.code],
  );
  const missing = missingIn(view, round);
  const marks = useMemo(() => marksFor(dots, round, view, changed), [dots, round, view, changed]);
  const lit = useMemo(() => {
    if (line) return new Set([line]);
    const found = dots
      .find((dot) => dot.id === chosen)
      ?.evidence.flatMap((item) => (item.line ? [item.line] : []));
    return new Set(found);
  }, [chosen, dots, line]);

  const choose = useCallback((dot: string | null) => {
    setLine(null);
    setChosen(dot);
  }, []);
  const attempt = async (work: () => Promise<string>, go = true) => {
    setRefusal(null);
    try {
      const run = await work();
      if (go) router.push(`/runs/${run}`);
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setRefusal(error.refusal);
    }
  };
  const revise = (intent: Intent) => attempt(() => send(`runs/${id}/revise`, { intent }));
  const rerun = () => attempt(() => send("runs", { request, benchmark: view.benchmark }));
  const answer = (question: string, choice: string) =>
    attempt(() => send(`runs/${id}/answer`, { question, choice }), false);

  const edited = request.trim() !== view.request;
  const said = view.outside ? "No checks to run" : headline(dots, missing);
  const open = dots.filter((dot) => dot.state === "open").length;
  const waiting = dots.length > 0 && dots.every((dot) => dot.state === "unproven");
  const explained = (() => {
    if (view.outside) return "Change the request to start a new run.";
    if (view.outcome === "closed" && (open || missing.length))
      return "This is an earlier draft. A later round closed the line.";
    if (view.outcome === "closed" && view.intent?.left_out?.length)
      return "Every check holds. What was left out stands with your request.";
    if (view.outcome === "closed") return "Every check holds, and nothing you asked for is missing.";
    if (view.outcome === "open") return "Three rounds are used up. The line stays open here.";
    if (missing.length) return "The line closes when nothing is missing.";
    if (waiting || open) return `The line closes when all ${dots.length} hold.`;
    return "The checks are chosen from your request before any code is written.";
  })();

  return (
    <Frame
      startOver
      closing={closing}
      strip={{
        drawing: dots.length ? <Kolam small run={id} dots={dots} /> : null,
        text: said,
      }}
      border={
        <>
          <p className="flex justify-between gap-4 text-small text-muted max-wide:pt-3">
            <span>
              Run <span className="code text-[14px]">{id}</span>
            </span>
            <span>{round && roundName(round.number)}</span>
          </p>
          {dots.length > 0 && (
            <div className="py-8 wide:py-10">
              <Kolam run={id} dots={dots} label={said} selected={chosen} closing={closing} />
            </div>
          )}
          <div className={dots.length ? "" : "pt-10"}>
            <h2 aria-live="polite" className="wide text-title">
              {said}
            </h2>
            <p className="mt-1 mb-6 text-muted">{explained}</p>
          </div>
          {missing.length > 0 && (
            <ul aria-label="Missing from your request" className="mb-6 space-y-2">
              {missing.map((loss) => (
                <li key={`${loss.resource} ${loss.job}`} className="grid grid-cols-[auto_1fr] gap-x-3">
                  <span className="pt-1">
                    <StateMark state="open" />
                  </span>
                  <span>
                    <span className="code text-[13px]">{loss.resource}</span>{" "}
                    {loss.job === "exists" ? "is missing" : `does not ${loss.does}`}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {round?.joined && <p className="mb-4 text-small">{round.joined}</p>}
          {dots.length > 0 && (
            <Evidence
              dots={dots}
              advice={round?.advice ?? []}
              borrowed={round?.borrowed ?? []}
              library={library}
              benchmark={view.benchmark}
              chosen={chosen}
              onChoose={choose}
              onLine={setLine}
            />
          )}
        </>
      }
    >
      <div className="px-5 sm:px-8 wide:px-14">
        <h1 className="sr-only">{view.request}</h1>
        <RequestBox value={request} onChange={setRequest} onSend={() => edited && rerun()} />
        {edited && (
          <div className="mt-4 flex gap-3">
            <Button onClick={rerun} disabled={request.trim().length < 8}>
              Write this instead
            </Button>
            <Button look="quiet" onClick={() => setRequest(view.request)}>
              Undo
            </Button>
          </div>
        )}
        <div className="mt-6 space-y-6">
          {view.intent && <Facts intent={view.intent} onRevise={revise} />}
          {refusal && (
            <div role="alert">
              <Notice title={refusal.message}>{refusal.next_step}</Notice>
            </div>
          )}
          {view.question && (
            <Notice
              title={view.question.text}
              actions={view.question.choices.map((choice) => (
                <Button
                  key={choice.id}
                  look="quiet"
                  onClick={() => answer(view.question?.id ?? "", choice.id)}
                >
                  {choice.label}
                </Button>
              ))}
            >
              The answer changes how the storage is built.
            </Notice>
          )}
          {view.outside && <Notice title="Nothing was written">{view.outside.message}</Notice>}
          {view.failed && (
            <Notice
              title={view.failed.message}
              actions={
                <Button onClick={() => attempt(() => send(`runs/${id}/continue`), false)}>
                  Continue the run
                </Button>
              }
            >
              {view.failed.next_step} Finished stages are kept.
            </Notice>
          )}
        </div>
      </div>
      {rounds.length > 0 && (
        <Tabs.Root value={number} onValueChange={(value) => pick(value)} className="mt-8 flex grow flex-col">
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-4 px-5 pb-5 sm:px-8 wide:px-14">
            <Tabs.List aria-label="Rounds" className="flex flex-wrap gap-x-7 gap-y-2">
              {rounds.map((item) => (
                <Tabs.Tab
                  key={item.number}
                  value={item.number}
                  className="border-b-3 border-transparent pb-1.5 text-muted data-[active]:border-text data-[active]:font-semibold data-[active]:text-text"
                >
                  {roundName(item.number)}
                  {roundNote(item) && `, ${roundNote(item)}`}
                </Tabs.Tab>
              ))}
            </Tabs.List>
            <div className="flex flex-wrap items-center gap-3">
              <Status view={view} connected={connected} />
              <Ending view={view} onAgain={() => view.intent && revise(view.intent)} />
            </div>
          </div>
          <Tabs.Panel value={number} className="grow bg-deep" tabIndex={-1}>
            {round && (round.problems.length > 0 || round.accepted === false) && (
              <div className="px-5 pt-5 sm:px-8 wide:px-14">
                <Problems round={round} />
              </div>
            )}
            <CodeView
              code={code}
              label={`main.tf, ${roundName(number).toLowerCase()}`}
              marks={marks}
              changed={changed}
              chosen={lit}
              onChoose={choose}
            />
          </Tabs.Panel>
        </Tabs.Root>
      )}
      {!rounds.length && (
        <div className="mt-8 px-5 sm:px-8 wide:px-14">
          <Status view={view} connected={connected} />
        </div>
      )}
    </Frame>
  );
}
