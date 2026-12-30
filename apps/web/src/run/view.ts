import type {
  Advice,
  Dot,
  DotResult,
  Given,
  Intent,
  Judged,
  NotAdded,
  Outside,
  Payload,
  Problem,
  Question,
  Recipe,
  RunEvent,
} from "@/api/client";

type Of<T extends Payload["type"]> = Extract<Payload, { type: T }>;

export type Borrowed = { kind: "key" | "bucket"; name: string };

export type Round = {
  number: number;
  base: number;
  text: string;
  code: string | null;
  problems: Problem[];
  judged: Judged | null;
  joining: DotResult[];
  advice: Advice[];
  borrowed: Borrowed[];
  scripts: string[];
  accepted: boolean | null;
  reasons: string[];
  joined: string | null;
  adds: string[];
};

export type RunView = {
  id: string;
  seq: number;
  request: string;
  benchmark: string;
  given: Given | null;
  parent: string | null;
  intent: Intent | null;
  question: Question | null;
  outside: Outside | null;
  dots: Dot[];
  rounds: Round[];
  current: number;
  stage: { name: Of<"stage.started">["stage"]; round: number; at: string } | null;
  recipe: Recipe | null;
  digest: string | null;
  proven: boolean;
  leftOut: NotAdded[];
  madeUp: string[];
  outcome: Of<"run.finished">["outcome"] | null;
  failed: Of<"run.failed"> | null;
  started: string;
  ended: string | null;
};

export function empty(id: string): RunView {
  return {
    id,
    seq: 0,
    request: "",
    benchmark: "",
    given: null,
    parent: null,
    intent: null,
    question: null,
    outside: null,
    dots: [],
    recipe: null,
    digest: null,
    rounds: [],
    current: 0,
    stage: null,
    proven: false,
    leftOut: [],
    madeUp: [],
    outcome: null,
    failed: null,
    started: "",
    ended: null,
  };
}

function inRound(view: RunView, number: number, change: (round: Round) => Partial<Round>): RunView {
  const rounds = view.rounds.map((round) =>
    round.number === number ? { ...round, ...change(round) } : round,
  );
  return { ...view, rounds };
}

function begin(view: RunView, number: number, adds: string[] = []): RunView {
  const fresh: Round = {
    number,
    base: view.current,
    text: "",
    code: null,
    problems: [],
    judged: null,
    joining: [],
    advice: [],
    borrowed: [],
    scripts: [],
    accepted: null,
    reasons: [],
    joined: null,
    adds,
  };
  return { ...view, rounds: [...view.rounds.filter((round) => round.number !== number), fresh] };
}

const before = (intent: Intent | null): NotAdded[] =>
  (intent?.left_out ?? []).map((what) => ({ what, why: "" }));

function join(view: RunView, payload: Of<"dots.joined">): RunView {
  const next = inRound(view, payload.round, ({ judged, joining }) => ({
    judged: judged && { ...judged, dots: [...judged.dots, ...joining] },
    joining: [],
    joined: payload.reason,
  }));
  return { ...next, dots: [...view.dots, ...payload.dots] };
}

function settle(view: RunView, payload: Of<"round.settled">): RunView {
  const next = inRound(view, payload.round, () => ({
    accepted: payload.accepted,
    reasons: payload.reasons.map((reason) => reason.message),
  }));
  return payload.accepted ? { ...next, current: payload.round } : next;
}

function apply(view: RunView, payload: Payload, at: string): RunView {
  switch (payload.type) {
    case "run.created": {
      const { request, benchmark, intent, given, parent } = payload;
      const created = {
        ...view,
        request,
        benchmark,
        given: given ?? null,
        parent: parent ?? null,
        intent: intent ?? null,
        started: at,
      };
      return given ? inRound(begin(created, 0), 0, () => ({ code: given.code })) : created;
    }
    case "stage.started":
      return { ...view, stage: { name: payload.stage, round: payload.round, at } };
    case "stage.finished":
      return { ...view, stage: null };
    case "intent.read":
      return { ...view, intent: payload.intent };
    case "intent.asked":
      return { ...view, question: payload.question };
    case "intent.answered":
      return { ...view, question: null };
    case "intent.outside":
      return { ...view, outside: payload.outside, stage: null, ended: at };
    case "controls.found":
      return { ...view, dots: payload.dots, recipe: payload.recipe ?? null };
    case "dots.joined":
      return join(view, payload);
    case "code.started":
      return begin(view, payload.round, payload.adds);
    case "code.delta":
      return inRound(view, payload.round, ({ text }) => ({ text: text + payload.text }));
    case "code.written":
      return {
        ...inRound(view, payload.round, () => ({ code: payload.code })),
        digest: payload.use.digest ?? null,
      };
    case "code.screened":
      return inRound(view, payload.round, () => ({ problems: payload.problems }));
    case "code.validated":
      return inRound(view, payload.round, () => ({ code: payload.code, problems: payload.problems }));
    case "code.checked": {
      const { judged, advice, newcomer_results } = payload;
      const { keys_from_outside, buckets_from_outside, scripts_unread } = payload;
      return inRound(view, payload.round, () => ({
        judged,
        advice,
        joining: newcomer_results,
        borrowed: [
          ...(keys_from_outside ?? []).map((name) => ({ kind: "key" as const, name })),
          ...(buckets_from_outside ?? []).map((name) => ({ kind: "bucket" as const, name })),
        ],
        scripts: scripts_unread ?? [],
      }));
    }
    case "round.settled":
      return settle(view, payload);
    case "proof.built":
      return {
        ...view,
        proven: true,
        leftOut: payload.left_out ?? before(view.intent),
        madeUp: payload.made_up ?? [],
      };
    case "run.finished":
      return { ...view, outcome: payload.outcome, stage: null, ended: at };
    case "run.failed":
      return { ...view, failed: payload, stage: null };
    default:
      return view;
  }
}

export function next(view: RunView, event: RunEvent): RunView {
  if (event.seq <= view.seq) return view;
  return { ...apply({ ...view, failed: null }, event.payload, event.at), seq: event.seq };
}

export function project(id: string, events: RunEvent[]): RunView {
  return events.reduce(next, empty(id));
}

export type State = "holds" | "open" | "excepted" | "unproven";
export type Shown = Dot & { state: State; evidence: DotResult["evidence"] };

function judgedFor(view: RunView, round: Round | undefined): Judged | null {
  if (!round || round.judged) return round?.judged ?? null;
  if (round.number === round.base) return null;
  return view.rounds.find((item) => item.number === round.base)?.judged ?? null;
}

export function withStates(dots: Dot[], judged: Judged | null, accepted?: ReadonlySet<string>): Shown[] {
  const results = new Map(judged?.dots.map((result) => [result.dot, result]));
  return dots.map((dot) => {
    const result = results.get(dot.id);
    const state = result?.state ?? "unproven";
    const excepted = state === "open" && accepted?.has(dot.id);
    return { ...dot, state: excepted ? "excepted" : state, evidence: result?.evidence ?? [] };
  });
}

export const dotsIn = (view: RunView, round: Round | undefined): Shown[] =>
  withStates(view.dots, judgedFor(view, round));

export type Loss = Judged["losses"][number];

export function missingIn(view: RunView, round: Round | undefined): Loss[] {
  return judgedFor(view, round)?.losses ?? [];
}

const EXAMPLES = /203\.0\.113\.0\/24|2001:db8::\/32/gi;

export function examplesIn(view: RunView, round: Round | undefined): string[] {
  const before = new Set<string>(view.given?.code.match(EXAMPLES));
  return [...new Set(round?.code?.match(EXAMPLES))].filter((address) => !before.has(address)).sort();
}

const parts = (count: number) => (count === 1 ? "1 part" : `${count} parts`);

export const acceptedLine = (many: number) =>
  many === 1 ? "1 accepted risk keeps the line open" : `${many} accepted risks keep the line open`;

export function headline(dots: Pick<Shown, "state">[], missing: Loss[]): string {
  const total = dots.length;
  const count = (state: State) => dots.filter((dot) => dot.state === state).length;
  if (!total) return "No checks yet";
  if (count("unproven") === total) return `${total} checks to pass`;
  if (!count("open") && !missing.length && count("excepted")) return acceptedLine(count("excepted"));
  if (!count("open") && missing.length)
    return `The checks hold, but ${parts(missing.length)} of your request ${missing.length === 1 ? "is" : "are"} missing`;
  if (!count("open")) return `All ${total} checks hold`;
  const accepted = count("excepted");
  const risks = accepted ? `, and ${accepted === 1 ? "1 risk is" : `${accepted} risks are`} accepted` : "";
  return `${count("open")} of ${total} checks ${count("open") === 1 ? "is" : "are"} open${risks}`;
}

export function roundName(number: number, given?: Given | null): string {
  if (number) return `Round ${number}`;
  return given ? "As given" : "First draft";
}

export function roundNote(round: Round): string {
  const note = resultOf(round);
  return round.adds.length ? ["additions", note].filter(Boolean).join(", ") : note;
}

function resultOf(round: Round): string {
  if (round.accepted === false) return "rejected";
  if (refused(round)) return "refused";
  if (round.problems.length) return "did not validate";
  if (!round.judged) return "";
  const open = round.judged.dots.filter((dot) => dot.state === "open").length;
  if (open) return `${open} open`;
  return round.judged.losses.length ? `${parts(round.judged.losses.length)} missing` : "all hold";
}

export const refused = (round: Round | undefined) =>
  round?.problems.some((problem) => problem.stage === "screen") ?? false;

export function closedBy(view: RunView, round: Round): Set<string> {
  if (!round.number || !round.judged || round.accepted === false) return new Set();
  const holding = (judged: Judged | null | undefined) =>
    (judged?.dots ?? []).filter((dot) => dot.state === "holds").map((dot) => dot.dot);
  const before = new Set(holding(view.rounds.find((item) => item.number === round.base)?.judged));
  return new Set(holding(round.judged).filter((dot) => !before.has(dot)));
}
