"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { type Listed, Refused, type RunList, read } from "@/api/client";
import { type Filter, filters, searchFor, standing } from "@/run/listed";
import { primary } from "./button";
import { Choices } from "./choices";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { useMe } from "./me";
import { Notice } from "./notice";
import { Queries } from "./queries";
import { SearchBox } from "./search-box";
import { When } from "./when";

const LIVE_EVERY = 4000;
const dotsOf = (run: Listed) => run.states.map((state, at) => ({ id: String(at), state }));

type RowProps = { run: Listed; picked: boolean; full: boolean; onPick: () => void; onPoint: () => void };

function Row({ run, picked, full, onPick, onPoint }: RowProps) {
  return (
    <li
      onPointerEnter={onPoint}
      onFocus={onPoint}
      className="relative flex items-center gap-4 border-t border-rule px-5 py-3 transition-colors duration-150 focus-within:bg-raised hover:bg-raised sm:px-8 wide:px-14"
    >
      <span className="on-border flex size-14 shrink-0 items-center justify-center rounded bg-border">
        {run.states.length > 0 && <Kolam small run={run.id} dots={dotsOf(run)} />}
      </span>
      <span className="min-w-0 grow">
        <Link href={`/runs/${run.id}`} className="line-clamp-2 font-semibold after:absolute after:inset-0">
          {run.request}
        </Link>
        <span className="dense flex flex-wrap gap-x-4 text-small text-muted">
          <span>{standing(run)}</span>
          <span className="code text-[13px] leading-[21px]">{run.id}</span>
          <When at={run.created_at} />
        </span>
      </span>
      <label className="relative z-1 flex shrink-0 items-center gap-2 py-2 pl-2 text-small">
        <input
          type="checkbox"
          checked={picked}
          disabled={full && !picked}
          onChange={onPick}
          aria-label={`Compare ${run.request}, ${run.id}`}
          className="tick size-5"
        />
        <span aria-hidden="true" className="max-sm:hidden">
          Compare
        </span>
      </label>
    </li>
  );
}

function Tray({ picked, onDrop }: { picked: Listed[]; onDrop: (run: Listed) => void }) {
  const [one, other] = picked;
  return (
    <>
      <ul aria-label="Picked to compare" className="grid grid-cols-2 gap-5">
        {picked.map((run) => (
          <li key={run.id} className="min-w-0">
            <Kolam run={run.id} dots={dotsOf(run)} />
            <p className="mt-3 line-clamp-3 text-small">{run.request}</p>
            <button
              type="button"
              onClick={() => onDrop(run)}
              className="mt-1 text-small underline underline-offset-4"
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      {one && other ? (
        <Link href={`/runs/compare?one=${one.id}&other=${other.id}`} className={`mt-8 ${primary}`}>
          Compare these two
        </Link>
      ) : (
        <p className="mt-6 text-muted">Pick one more run.</p>
      )}
    </>
  );
}

type Props = { first: RunList; words: string; filter: Filter };

function Runs({ first, words: givenWords, filter: givenFilter }: Props) {
  const [words, setWords] = useState(givenWords);
  const [filter, setFilter] = useState(givenFilter);
  const [picked, setPicked] = useState<Listed[]>([]);
  const [pointed, setPointed] = useState<string | null>(null);
  const untouched = words === givenWords && filter === givenFilter;
  const found = useInfiniteQuery({
    queryKey: ["runs", words, filter],
    queryFn: ({ pageParam }) => read<RunList>(`runs?${searchFor(words, filter, pageParam)}`),
    initialPageParam: "",
    getNextPageParam: (last) => last.next ?? undefined,
    placeholderData: (before) => before,
    ...(untouched ? { initialData: { pages: [first], pageParams: [""] } } : {}),
    refetchInterval: ({ state }) =>
      state.data?.pages.some((page) => page.runs.some((run) => run.status === "running"))
        ? LIVE_EVERY
        : false,
  });
  const runs = found.data?.pages.flatMap((page) => page.runs) ?? [];
  const show = runs.find((run) => run.id === pointed) ?? runs.find((run) => run.states.length > 0);
  const go = (nextWords: string, nextFilter: Filter) => {
    setWords(nextWords);
    setFilter(nextFilter);
    const search = searchFor(nextWords, nextFilter);
    history.replaceState(null, "", search ? `/runs?${search}` : "/runs");
  };
  const toggle = (run: Listed) =>
    setPicked(
      picked.some((item) => item.id === run.id)
        ? picked.filter((item) => item.id !== run.id)
        : [...picked, run].slice(0, 2),
    );
  const { may } = useMe();
  const searching = words !== "" || filter !== "all";
  const said = picked.length ? `${picked.length} of 2 runs picked` : "Pick two runs to compare them";

  return (
    <Frame
      name="Compare"
      strip={{ text: said }}
      border={
        <>
          <h2 aria-live="polite" className="wide pt-4 pb-6 text-title wide:pt-16">
            {said}
          </h2>
          {picked.length > 0 ? (
            <Tray picked={picked} onDrop={toggle} />
          ) : (
            show && (
              <div aria-hidden="true">
                {show.states.length > 0 && <Kolam run={show.id} dots={dotsOf(show)} />}
                <p className="mt-6 font-semibold">{show.request}</p>
                <p className="text-small text-muted">{standing(show)}</p>
              </div>
            )
          )}
        </>
      }
    >
      <div className="px-5 pb-6 sm:px-8 wide:px-14">
        <h1 className="wide text-large sm:text-display">Runs</h1>
        <div className="mt-6 flex flex-wrap items-end gap-x-6 gap-y-4">
          <div className="min-w-60 grow">
            <SearchBox
              label="Search requests and run numbers"
              value={words}
              onSearch={(next) => go(next, filter)}
            />
          </div>
          <Choices
            label="Which runs"
            options={filters}
            chosen={filter}
            onChoose={(next) => go(words, next)}
          />
        </div>
      </div>
      {found.error && (
        <div className="px-5 pb-6 sm:px-8 wide:px-14">
          <Notice title={found.error.message}>
            {found.error instanceof Refused ? found.error.refusal.next_step : "Try again in a moment."}
          </Notice>
        </div>
      )}
      <ul aria-label="Runs" aria-busy={found.isPlaceholderData} className="border-b border-rule">
        {runs.map((run) => (
          <Row
            key={run.id}
            run={run}
            picked={picked.some((item) => item.id === run.id)}
            full={picked.length === 2}
            onPick={() => toggle(run)}
            onPoint={() => setPointed(run.id)}
          />
        ))}
      </ul>
      <div className="px-5 py-6 sm:px-8 wide:px-14">
        <p role="status" className="empty:hidden">
          {!runs.length &&
            !found.isFetching &&
            (searching ? "No run matches this search." : "There are no runs yet.")}
        </p>
        {!runs.length && !searching && may("try") && (
          <Link href="/studio" className={`mt-4 ${primary}`}>
            Start the first one
          </Link>
        )}
        {found.hasNextPage && (
          <button
            type="button"
            disabled={found.isFetchingNextPage}
            onClick={() => found.fetchNextPage()}
            className="underline underline-offset-4"
          >
            {found.isFetchingNextPage ? "Loading" : "Show older runs"}
          </button>
        )}
      </div>
    </Frame>
  );
}

export function RunsPage(props: Props) {
  return (
    <Queries>
      <Runs {...props} />
    </Queries>
  );
}
