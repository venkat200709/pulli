"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  checkStack,
  type Library,
  type Refusal,
  Refused,
  read,
  removeStack,
  type StackView,
  send,
  startWatch,
  type WatchEvent,
} from "@/api/client";
import { useWatch } from "@/live/use-watch";
import { watchLine } from "@/live/watch";
import { historyOf, lastChecked, reasonOf, standingOf, toolsOf } from "@/live/words";
import { headline, type Loss, type Shown, withStates } from "@/run/view";
import { Button, textual } from "./button";
import { useCommands } from "./commands";
import { Evidence } from "./evidence";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { Notice } from "./notice";
import { Queries } from "./queries";
import { StateMark } from "./state-mark";
import { Watch } from "./watch";
import { When } from "./when";

const [SOON, LATER] = [2000, 15_000];

type BorderProps = {
  given: StackView;
  library: Library;
  dots: Shown[];
  missing: Loss[];
  said: string;
  note: string;
};

function Border({ given, library, dots, missing, said, note }: BorderProps) {
  const [chosen, setChosen] = useState<string | null>(null);
  return (
    <>
      <div className="py-8 wide:py-10">
        <Kolam run={given.stack.run} dots={dots} label={said} selected={chosen} />
      </div>
      <h2 aria-live="polite" className="wide text-title">
        {said}
      </h2>
      <p className="mt-1 mb-6 text-muted">{note}</p>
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
      <Evidence
        dots={dots}
        advice={[]}
        borrowed={[]}
        library={library}
        benchmark={given.stack.benchmark}
        chosen={chosen}
        onChoose={setChosen}
      />
    </>
  );
}

function History({ given }: { given: StackView }) {
  return (
    <section aria-labelledby="history">
      <h2 id="history" className="text-lead font-semibold">
        Checks of this stack
      </h2>
      <ol className="mt-3 border-b border-rule">
        {historyOf(given.log).map((line) => (
          <li key={line.seq} className="grid gap-x-6 border-t border-rule py-3 sm:grid-cols-[9rem_1fr]">
            <span className="dense text-small text-muted">
              <When at={line.at} />
            </span>
            <span>
              <span className="block font-semibold">{line.title}</span>
              {line.more.map((text) => (
                <span key={text} className="block text-small break-words text-muted">
                  {text}
                </span>
              ))}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

type Props = { first: StackView; watch: { id: string; log: WatchEvent[] } | null; library: Library };
type PageProps = Omit<Props, "watch"> & { live: ReturnType<typeof useWatch> | null; watch: string | null };

function Page({ first, library, live, watch, onWatch }: PageProps & { onWatch: (watch: string) => void }) {
  const router = useRouter();
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [asked, setAsked] = useState(0);
  const { data: given, refetch } = useQuery({
    queryKey: ["stack", first.stack.id],
    queryFn: () => read<StackView>(`stacks/${first.stack.id}`),
    initialData: first,
    refetchInterval: ({ state }) =>
      state.data?.stack.last.type === "stack.checking" || (state.data?.log.length ?? 0) <= asked
        ? SOON
        : LATER,
  });
  const { stack } = given;
  const checked = lastChecked(given.log);
  const watching = live !== null && !live.view.ended;
  const deployed = watching ? live.view.judged : null;
  const dots = deployed
    ? withStates(live?.view.dots ?? [], deployed)
    : withStates(checked?.dots ?? [], checked?.judged ?? null);
  const missing = (deployed ?? checked?.judged)?.losses ?? [];
  const said = deployed
    ? watchLine(dots, missing)
    : stack.valid
      ? headline(dots, missing)
      : standingOf(stack);
  const checking = stack.last.type === "stack.checking" || given.log.length <= asked;

  const attempt = async (work: () => Promise<unknown>) => {
    setRefusal(null);
    try {
      await work();
      await refetch();
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setRefusal(error.refusal);
    }
  };
  const begin = () => attempt(async () => onWatch(await startWatch(stack.id)));
  const again = () =>
    attempt(async () => {
      await checkStack(stack.id);
      setAsked(given.log.length);
    });
  const close = () => attempt(async () => router.push(`/runs/${await send(`stacks/${stack.id}/repair`)}`));
  const remove = () =>
    attempt(async () => {
      await removeStack(stack.id);
      router.push("/live");
    });
  useCommands([
    { name: "Check this stack again", run: again },
    ...(watching ? [] : [{ name: "Watch this stack", run: begin }]),
  ]);

  return (
    <Frame
      strip={{ drawing: <Kolam small run={stack.run} dots={dots} />, text: said }}
      border={
        <Border
          given={given}
          library={library}
          dots={dots}
          missing={missing}
          said={said}
          note={
            deployed
              ? "This is what runs on the emulator now."
              : "This is what the last check of the code found."
          }
        />
      }
    >
      <div className="space-y-8 px-5 pb-10 sm:px-8 wide:px-14">
        <div>
          <h1 className="wide max-w-[24ch] text-large break-words text-balance sm:text-display">
            {stack.name}
          </h1>
          <p className="dense mt-3 flex flex-wrap gap-x-5 text-small text-muted">
            <Link href={`/runs/${stack.run}`} className="underline underline-offset-4">
              The run it comes from
            </Link>
            <span>
              Checked <When at={stack.checked_at} /> with {toolsOf(stack.tools)}
            </span>
          </p>
          {reasonOf(stack) && <p className="mt-2">{reasonOf(stack)}.</p>}
          <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-3">
            {!stack.closed && <Button onClick={close}>Close its line in a new run</Button>}
            <Button look="quiet" onClick={again} disabled={checking}>
              {checking ? "Checking it now" : "Check it again"}
            </Button>
            <button type="button" onClick={remove} className={`${textual} underline`}>
              Remove it from Live
            </button>
          </div>
        </div>
        {refusal && (
          <div role="alert">
            <Notice title={refusal.message}>{refusal.next_step}</Notice>
          </div>
        )}
        <section aria-labelledby="watch" className="border-t border-rule pt-6">
          <h2 id="watch" className="mb-3 text-lead font-semibold">
            Watch it run
          </h2>
          {live && watch ? (
            <Watch key={watch} id={watch} live={live} given={given} onAgain={begin} />
          ) : (
            <Before given={given} onStart={begin} />
          )}
        </section>
        <History given={given} />
      </div>
    </Frame>
  );
}

function Before({ given, onStart }: { given: StackView; onStart: () => void }) {
  return (
    <>
      <p className="max-w-[60ch]">
        Pulli deploys this stack to {given.emulator} on this computer and looks at it about every 15 seconds
        while this page is open. When somebody changes it, the line opens. No AWS account is involved.
      </p>
      {given.untried.length > 0 && (
        <p className="mt-2 max-w-[60ch] text-small text-muted">
          Nobody has tried these on the emulator yet, so it may leave them out:{" "}
          <span className="code text-[13px]">{given.untried.join(", ")}</span>
        </p>
      )}
      <div className="mt-4">
        <Button onClick={onStart} disabled={!given.stack.valid}>
          Watch this stack
        </Button>
      </div>
    </>
  );
}

function Watching({
  watch,
  ...rest
}: PageProps & { watch: string; log: WatchEvent[]; onWatch: (id: string) => void }) {
  const live = useWatch(watch, rest.log);
  return <Page {...rest} watch={watch} live={live} />;
}

function Known({ first, watch: given, library }: Props) {
  const [watch, setWatch] = useState(given);
  const onWatch = (id: string) => setWatch({ id, log: [] });
  if (!watch) return <Page first={first} library={library} live={null} watch={null} onWatch={onWatch} />;
  return (
    <Watching
      key={watch.id}
      first={first}
      library={library}
      live={null}
      watch={watch.id}
      log={watch.log}
      onWatch={onWatch}
    />
  );
}

export function StackPage(props: Props) {
  return (
    <Queries>
      <Known {...props} />
    </Queries>
  );
}
