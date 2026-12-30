"use client";

import { Tabs } from "@base-ui/react/tabs";
import dynamic from "next/dynamic";
import { type ReactNode, useState } from "react";
import type { Given } from "@/api/client";
import type { LineMark } from "@/run/marks";
import { type Round, roundName, roundNote } from "@/run/view";
import { Choices } from "./choices";
import { Problems } from "./problems";

const CodeView = dynamic(() => import("./code-view"), { ssr: false });
const ChangesView = dynamic(() => import("./changes-view"), { ssr: false });
const MapView = dynamic(() => import("./map-view"), { ssr: false });

export type Shows = "code" | "changes" | "map";
const LINE = 25;
const words: Record<Shows, string> = { code: "Code", changes: "Changes", map: "Map" };

type Props = {
  home: string;
  rounds: Round[];
  round: Round;
  given: Given | null;
  shows: Shows;
  onShow: (shows: Shows) => void;
  onPick: (number: number) => void;
  marks: LineMark[];
  changed: Set<number>;
  lit: Set<number>;
  dot: string | null;
  onDot: (dot: string) => void;
  place: string | null;
  onPlace: (address: string) => void;
  change: string | null;
  children: ReactNode;
};

const textOf = (round: Round | undefined) => round?.code ?? round?.text ?? "";

export function viewsOf(rounds: Round[], round: Round | undefined): Shows[] {
  if (!round?.code) return ["code"];
  const others = rounds.some((item) => item.code !== null && item !== round);
  return ["code", ...(others ? (["changes"] as const) : []), ...(round.judged ? (["map"] as const) : [])];
}

function Changes({ rounds, round, given }: Pick<Props, "rounds" | "round" | "given">) {
  const others = rounds.filter((item) => item.code !== null && item !== round);
  const usual = others.find((item) => round.number && item.number === round.base) ?? others[0];
  const [picked, setPicked] = useState<number | null>(null);
  const from = others.find((item) => item.number === picked) ?? usual;
  if (!from) return null;
  return (
    <>
      <label className="flex items-center gap-2 px-5 pt-4 pb-4 text-small sm:px-8 wide:px-14">
        Changes since
        <select
          value={from.number}
          onChange={(event) => setPicked(Number(event.target.value))}
          className="rounded border border-rule bg-body px-2 py-1.5"
        >
          {others.map((item) => (
            <option key={item.number} value={item.number}>
              {roundName(item.number, given)}
            </option>
          ))}
        </select>
      </label>
      <ChangesView
        before={textOf(from)}
        after={textOf(round)}
        names={[roundName(from.number, given), roundName(round.number, given)]}
      />
    </>
  );
}

export function Rounds({ rounds, round, given, shows, onShow, onPick, children, ...rest }: Props) {
  const views = viewsOf(rounds, round);
  const view = views.includes(shows) ? shows : "code";
  const name = roundName(round.number, given);
  return (
    <Tabs.Root value={round.number} onValueChange={onPick} className="mt-8 flex grow flex-col">
      <div className="px-5 sm:px-8 wide:px-14">{children}</div>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4 px-5 pt-6 pb-5 sm:px-8 wide:px-14">
        <Tabs.List aria-label="Rounds" className="flex flex-wrap gap-x-7 gap-y-2">
          {rounds.map((item) => (
            <Tabs.Tab
              key={item.number}
              value={item.number}
              className="border-b-3 border-transparent pb-1.5 text-muted data-[active]:border-text data-[active]:font-semibold data-[active]:text-text"
            >
              {roundName(item.number, given)}
              {roundNote(item) && `, ${roundNote(item)}`}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        {views.length > 1 && (
          <Choices
            label="Show"
            options={Object.fromEntries(views.map((item) => [item, words[item]])) as Record<Shows, string>}
            chosen={view}
            onChoose={onShow}
          />
        )}
      </div>
      <Tabs.Panel
        value={round.number}
        className="grow bg-deep"
        style={view === "code" ? { minHeight: textOf(round).split("\n").length * LINE } : undefined}
        tabIndex={-1}
      >
        {(round.problems.length > 0 || round.accepted === false) && (
          <div className="px-5 pt-5 sm:px-8 wide:px-14">
            <Problems round={round} given={given} change={rest.change} />
          </div>
        )}
        {view === "code" && (
          <CodeView
            code={textOf(round)}
            label={`main.tf, ${name.toLowerCase()}`}
            marks={rest.marks}
            changed={rest.changed}
            chosen={rest.lit}
            current={rest.dot}
            onChoose={rest.onDot}
          />
        )}
        {view === "changes" && <Changes rounds={rounds} round={round} given={given} />}
        {view === "map" && (
          <MapView home={rest.home} round={round.number} chosen={rest.place} onChoose={rest.onPlace} />
        )}
      </Tabs.Panel>
    </Tabs.Root>
  );
}
