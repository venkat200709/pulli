import type { Payload, RunEvent } from "@/api/client";
import { changedLines } from "./lines";
import { type LineMark, marksFor } from "./marks";
import { began } from "./replay";
import { dotsIn, empty, next, type Round, type RunView, roundName, type State } from "./view";

type Stage = Extract<Payload, { type: "stage.started" }>["stage"];
export type Scene = {
  name: string;
  code: string;
  marks: Pick<LineMark, "line" | "state" | "title">[];
  changed: number[];
};
export type Beat = {
  at: number;
  scene: number;
  shown: number;
  says: string;
  states: State[];
  marked: boolean;
  works: boolean;
};
export type Film = {
  run: string;
  request: string;
  model: string;
  day: string;
  seconds: number;
  total: number;
  dots: { id: string; title: string; number: string; resource: string }[];
  scenes: Scene[];
  beats: Beat[];
  rounds: number;
  opened: number;
  outcome: RunView["outcome"];
  given: boolean;
};

const LASTS: Record<Stage, number> = {
  understand: 1500,
  retrieve: 1500,
  generate: 8500,
  screen: 400,
  validate: 1300,
  check: 1300,
  repair: 2600,
  prove: 700,
};
const LOOK = 1700;
const STEP = 120;

const sayings: Record<Stage, (round: number, given: boolean) => string> = {
  understand: (_, given) => (given ? "Reading the code" : "Reading the request"),
  retrieve: (_, given) =>
    given ? "Choosing the checks that concern it" : "Choosing the checks, before any code is written",
  generate: () => "Writing the first draft",
  screen: () => "Looking for code that must not run",
  validate: () => "Planning it with Terraform, without a network",
  check: () => "Checking it with Checkov and our own rules",
  repair: (round) => `Repairing what is open, round ${round}`,
  prove: () => "Building the evidence",
};

function lengthsOf(events: RunEvent[]): Map<number, number> {
  const found = new Map<number, number>();
  let start: RunEvent | null = null;
  for (const event of events) {
    if (event.payload.type === "stage.started") start = event;
    if (event.payload.type === "stage.finished" && start)
      found.set(start.seq, Math.max(1, Date.parse(event.at) - Date.parse(start.at)));
  }
  return found;
}

function sceneOf(view: RunView, round: Round): Scene {
  const base = round.number ? view.rounds.find((item) => item.number === round.base)?.code : null;
  const changed = base && round.code ? changedLines(base, round.code) : new Set<number>();
  const marks = marksFor(dotsIn(view, round), round, view, changed);
  return {
    name: roundName(round.number, view.given),
    code: round.code ?? "",
    marks: marks.map(({ line, state, title }) => ({ line, state, title })),
    changed: [...changed],
  };
}

const openIn = (round: Round) => round.judged?.dots.filter((dot) => dot.state === "open").length ?? 0;

function told(payload: Payload, round: Round | undefined): string | null {
  if (payload.type === "code.checked" && round) {
    if (openIn(round)) return "What is open goes back for repair";
  }
  if (payload.type === "round.settled" && !payload.accepted)
    return `Round ${payload.round} is thrown away. ${payload.reasons[0]?.message ?? ""}`;
  if (payload.type === "run.finished")
    return payload.outcome === "closed" ? "The line is closed" : "The line stays open";
  return null;
}

export function filmOf(run: string, events: RunEvent[]): Film | null {
  const whole = events.reduce(next, empty(run));
  const written = whole.rounds.filter((round) => round.code !== null);
  if (!whole.recipe || !whole.ended || !written.length) return null;
  const lengths = lengthsOf(events);
  const ids = new Set(whole.dots.map((dot) => dot.id));
  const beats: Beat[] = [];
  let view = empty(run);
  let says = "Starting";
  let clock = { real: 0, long: 1, from: 0, lasts: 0 };
  let now = 0;
  let writes = false;

  for (const event of events) {
    const { payload } = event;
    view = next(view, event);
    if (payload.type === "stage.started") {
      const long = lengths.get(event.seq) ?? 1;
      clock = { real: Date.parse(event.at), long, from: now, lasts: LASTS[payload.stage] };
      says = sayings[payload.stage](payload.round, view.given !== null);
    } else if (payload.type === "code.delta" && !writes) {
      const at = Date.parse(event.at);
      clock = { ...clock, real: at, long: Math.max(1, clock.real + clock.long - at), from: now };
    } else
      now = Math.max(
        now,
        clock.from + clock.lasts * Math.min(1, (Date.parse(event.at) - clock.real) / clock.long),
      );
    writes = payload.type === "code.delta";
    const latest = view.rounds.at(-1);
    const news = told(payload, latest);
    says = news ?? says;
    const seen = latest?.code && latest.accepted !== false ? latest : view.rounds[view.current];
    const scene = Math.max(
      0,
      written.findIndex((round) => round.number === seen?.number),
    );
    const final = written[scene]?.code ?? "";
    const said = whole.rounds[seen?.number ?? 0]?.text.length || 1;
    const states = new Map(dotsIn(view, seen).map((dot) => [dot.id, dot.state]));
    const beat: Beat = {
      at: Math.round(now),
      scene,
      shown: seen?.code ? final.length : Math.floor((final.length * (seen?.text.length ?? 0)) / said),
      says,
      states: [...ids].map((id) => states.get(id) ?? "unproven"),
      marked: seen?.judged != null,
      works: !view.ended,
    };
    const before = beats.at(-1);
    if (payload.type === "code.delta" && before && beat.at - before.at < STEP) continue;
    if (before?.at === beat.at) beats.pop();
    beats.push(beat);
    if (news && payload.type !== "run.finished") {
      now += LOOK;
      clock = { ...clock, from: now, lasts: 0 };
    }
  }
  const [first, last] = [began(events), events.at(-1)?.at ?? ""];
  return {
    run,
    request: whole.request,
    model: whole.recipe.model,
    day: first,
    seconds: Math.round((Date.parse(last) - Date.parse(first)) / 1000),
    total: beats.at(-1)?.at ?? 0,
    dots: whole.dots.map(({ id, title, number, resource }) => ({ id, title, number, resource })),
    scenes: written.map((round) => sceneOf(whole, round)),
    beats,
    rounds: whole.rounds.filter((round) => round.number && !round.adds.length).length,
    opened: whole.rounds[0] ? openIn(whole.rounds[0]) : 0,
    outcome: whole.outcome,
    given: whole.given !== null,
  };
}
