"use client";

import dynamic from "next/dynamic";
import { startTransition, useCallback, useEffect, useMemo, useState } from "react";
import { type Intent, type Library, type Refusal, Refused, type RunEvent, send } from "@/api/client";
import { changedLines, origins } from "@/run/lines";
import { marksFor } from "@/run/marks";
import { type Track, trackOf } from "@/run/replay";
import { useRun } from "@/run/use-run";
import {
  dotsIn,
  examplesIn,
  headline,
  type Loss,
  missingIn,
  type Round,
  type RunView,
  roundName,
  type Shown,
} from "@/run/view";
import { After } from "./after";
import { Button, textual } from "./button";
import { useClosing } from "./closing";
import { type Command, useCommands } from "./commands";
import { Download, kinds } from "./download";
import { Evidence } from "./evidence";
import { Facts } from "./facts";
import { Frame } from "./frame";
import { Keep } from "./keep";
import { Kolam } from "./kolam";
import { MadeWith } from "./made-with";
import { useGo, useMe } from "./me";
import { Notice } from "./notice";
import { Recorded } from "./recorded";
import { RequestBox } from "./request-box";
import { Rounds, type Shows, viewsOf } from "./rounds";
import { Share } from "./share";
import { StateMark } from "./state-mark";
import { Status } from "./status";

const Replay = dynamic(() => import("./replay"), { ssr: false });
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

function explain(view: RunView, dots: Shown[], missing: Loss[], open: number): string {
  if (view.outside) return "Change the request to start a new run.";
  if (view.outcome === "closed" && (open || missing.length))
    return "This is an earlier draft. A later round closed the line.";
  if (view.outcome === "closed" && view.madeUp.length)
    return "Every check holds. Replace the made-up values before you apply it.";
  if (view.outcome === "closed" && view.leftOut.length)
    return "Every check holds. What was left out stands with your request.";
  if (view.outcome === "closed" && view.given)
    return "Every check holds, and the stack still does what it did.";
  if (view.outcome === "closed") return "Every check holds, and nothing you asked for is missing.";
  if (view.outcome === "invalid") return "No check ran, because Terraform never got a plan.";
  if (view.outcome === "open" && view.given && !view.given.repair)
    return "This was only a check. Your code is as you sent it.";
  if (view.outcome === "open") return "Three rounds are used up. The line stays open here.";
  if (missing.length) return "The line closes when nothing is missing.";
  if (dots.length && (open || dots.every((dot) => dot.state === "unproven")))
    return `The line closes when all ${dots.length} hold.`;
  if (view.given) return "The checks are chosen from what your code builds.";
  return "The checks are chosen from your request before any code is written.";
}

function closeWords(open: number, missing: number): string {
  if (!open) return missing === 1 ? "Add the missing part" : `Add the ${missing} missing parts`;
  return open === 1 ? "Close the last one" : `Close the last ${open}`;
}

type Props = {
  id: string;
  home: string;
  log: RunEvent[];
  library: Library;
  kind?: "own" | "shared" | "recorded";
};

export function Studio({ id, home, log, library, kind = "own" }: Props) {
  const go = useGo();
  const live = useRun(id, log, home);
  const [track, setTrack] = useState<Track | null>(null);
  const [seen, setSeen] = useState(0);
  const view = track?.views[seen] ?? live.view;
  const { may, trial } = useMe();
  const own = kind === "own";
  const reads = !own || !may("try");
  const locked = reads || track !== null;
  const { number, pick } = useFollowed(view);
  const closing = useClosing(view.outcome);
  const [request, setRequest] = useState(view.request);
  const [chosen, setChosen] = useState<string | null>(null);
  const [line, setLine] = useState<number | null>(null);
  const [place, setPlace] = useState<string | null>(null);
  const [shows, setShows] = useState<Shows>("code");
  const show = (item: Shows) => startTransition(() => setShows(item));
  const [refusal, setRefusal] = useState<Refusal | null>(null);

  const rounds = view.rounds.filter(written);
  const round = rounds.find((item) => item.number === number) ?? rounds.at(-1);
  const dots = useMemo(() => dotsIn(view, round), [view, round]);
  const base = round?.number ? view.rounds.find((item) => item.number === round.base)?.code : null;
  const changed = useMemo(
    () => (base && round?.code ? changedLines(base, round.code) : new Set<number>()),
    [base, round?.code],
  );
  const from = useMemo(() => (round?.code ? origins(view.rounds, round) : []), [view.rounds, round]);
  const missing = missingIn(view, round);
  const examples = examplesIn(view, round);
  const marks = useMemo(() => marksFor(dots, round, view, changed), [dots, round, view, changed]);
  const lit = useMemo(() => {
    if (line) return new Set([line]);
    const lines = (items: { line?: number | null }[] | undefined) =>
      items?.flatMap((item) => (item.line ? [item.line] : []));
    if (round && !round.judged && round.problems.length) return new Set(lines(round.problems));
    return new Set(lines(dots.find((dot) => dot.id === chosen)?.evidence));
  }, [chosen, dots, line, round]);

  const choose = useCallback((dot: string | null) => {
    setLine(null);
    setPlace(null);
    setChosen(dot);
  }, []);
  const seek = useCallback((index: number) => setSeen(index), []);
  const attempt = async (work: () => Promise<string>, leave = true) => {
    setRefusal(null);
    try {
      const run = await work();
      if (leave) go(`/runs/${run}`);
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setRefusal(error.refusal);
    }
  };
  const revise = (intent: Intent) => attempt(() => send(`runs/${id}/revise`, { intent }));
  const rerun = () => attempt(() => send("runs", { request, benchmark: view.benchmark }));
  const repair = () => attempt(() => send(`runs/${id}/repair`));
  const answer = (question: string, choice: string) =>
    attempt(() => send(`runs/${id}/answer`, { question, choice }), false);
  const replay = () => {
    pick(null);
    choose(null);
    setShows("code");
    setSeen(0);
    setTrack(trackOf(id, live.events.current));
  };
  const showLine = (at: number) => {
    setShows("code");
    setLine(at);
  };
  const showPlace = (address: string) => {
    const found = dots.filter((dot) => dot.resource === address);
    choose((found.find((dot) => dot.state === "open") ?? found[0])?.id ?? null);
    setPlace(address);
  };

  const edited = !locked && !view.given && request.trim() !== view.request;
  const said = view.outside ? "No checks to run" : headline(dots, missing);
  const open = dots.filter((dot) => dot.state === "open").length;
  const standing = view.rounds.find((item) => item.number === view.current);
  const left = dotsIn(view, standing).filter((dot) => dot.state === "open").length;
  const lost = missingIn(view, standing).length;
  const repairable = view.outcome === "open" && left + lost > 0;
  const change = locked ? null : `/check?from=${id}`;

  const commands: Command[] = [];
  if (!track && view.ended && rounds.length) commands.push({ name: "Replay this run", run: replay });
  if (track) commands.push({ name: "End the replay", run: () => setTrack(null) });
  if (view.proven && !track)
    for (const { file, name } of kinds)
      commands.push({
        name: `Download ${name.toLowerCase()}`,
        run: () => location.assign(`/api/${home}/${file}`),
      });
  if (repairable && !locked) commands.push({ name: closeWords(left, lost), run: repair });
  for (const item of viewsOf(rounds, round))
    if (item !== shows) commands.push({ name: `Show the ${item}`, run: () => show(item) });
  if (rounds.length > 1)
    for (const item of rounds)
      if (item !== round)
        commands.push({ name: `Show ${roundName(item.number, view.given)}`, run: () => pick(item.number) });
  useCommands(commands);

  const actions = (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
      <Status view={view} connected={live.connected} replayed={track !== null} />
      {!track && repairable && !reads && <Button onClick={repair}>{closeWords(left, lost)}</Button>}
      {!track && view.proven && <Download home={home} look={repairable && !reads ? "quiet" : "primary"} />}
      {!track && view.outcome === "open" && !view.given && !reads && (
        <Button look="quiet" onClick={() => view.intent && revise(view.intent)}>
          Write it again
        </Button>
      )}
      {!track && view.ended && rounds.length > 0 && (
        <button type="button" onClick={replay} className={`${textual} underline`}>
          Replay
        </button>
      )}
      {own && !trial && !track && view.outcome && view.outcome !== "invalid" && <Keep run={id} />}
      {!locked && may("build") && <Share run={id} />}
    </div>
  );

  return (
    <Frame
      note={kind === "shared" ? "A shared run. You can read it, not change it" : undefined}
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
            <span>{round && roundName(round.number, view.given)}</span>
          </p>
          {dots.length > 0 && (
            <div className="py-8 wide:py-10">
              <Kolam run={id} dots={dots} label={said} selected={chosen} closing={closing} />
            </div>
          )}
          <div className={dots.length ? "" : "pt-10"}>
            <h2 aria-live={track ? "off" : "polite"} className="wide text-title">
              {said}
            </h2>
            <p className="mt-1 mb-6 text-muted">{explain(view, dots, missing, open)}</p>
          </div>
          {missing.length > 0 && (
            <ul aria-label="Missing from the stack" className="mb-6 space-y-2">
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
          {round?.scripts.map((server) => (
            <p key={server} className="mb-4 border-l-4 border-text pl-3 text-small">
              <span className="code text-[13px]">{server}</span> runs a script when it starts. Pulli does not
              check scripts, so read it yourself.
            </p>
          ))}
          {examples.map((address) => (
            <p key={address} className="mb-4 border-l-4 border-text pl-3 text-small">
              <span className="code text-[13px]">{address}</span> is an example address that nobody has. Put
              in the range that may really connect, or remove the rule.
            </p>
          ))}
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
              onLine={showLine}
              from={(at) => `from ${roundName(from[at - 1] ?? 0, view.given).toLowerCase()}`}
            />
          )}
          {view.recipe && <MadeWith recipe={view.recipe} digest={view.digest} />}
        </>
      }
    >
      <div className="px-5 sm:px-8 wide:px-14">
        {kind === "recorded" && log[0] && <Recorded log={log} given={view.given !== null} />}
        {locked || view.given ? (
          <h1 className="wide max-w-[24ch] text-large break-words text-balance sm:text-display">
            {view.request}
          </h1>
        ) : (
          <>
            <h1 className="sr-only">{view.request}</h1>
            <RequestBox value={request} onChange={setRequest} onSend={() => edited && rerun()} />
          </>
        )}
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
          {view.intent && (
            <Facts
              intent={view.intent}
              given={view.given}
              leftOut={view.leftOut}
              madeUp={view.madeUp}
              checked={view.outcome ? view.dots.map((dot) => dot.resource.replace(/\[.*$/, "")) : null}
              onRevise={locked ? undefined : revise}
            />
          )}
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
                  disabled={locked}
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
                !locked && (
                  <Button onClick={() => attempt(() => send(`runs/${id}/continue`), false)}>
                    Continue the run
                  </Button>
                )
              }
            >
              {view.failed.next_step} Finished stages are kept.
            </Notice>
          )}
        </div>
      </div>
      {round ? (
        <Rounds
          home={home}
          rounds={rounds}
          round={round}
          given={view.given}
          shows={shows}
          onShow={show}
          onPick={pick}
          marks={marks}
          changed={changed}
          lit={lit}
          dot={chosen}
          onDot={choose}
          place={place ?? dots.find((dot) => dot.id === chosen)?.resource ?? null}
          onPlace={showPlace}
          change={change}
        >
          {actions}
        </Rounds>
      ) : (
        <div className="mt-8 px-5 sm:px-8 wide:px-14">{actions}</div>
      )}
      {own && !trial && view.ended && <After run={id} />}
      {track && <Replay track={track} onSeek={seek} onClose={() => setTrack(null)} />}
    </Frame>
  );
}
