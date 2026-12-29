"use client";

import { type ReactNode, useMemo, useState } from "react";
import type { Library } from "@/api/client";
import { Choices } from "./choices";
import { Frame } from "./frame";
import { kindWord } from "./kinds";
import { Kolam } from "./kolam";
import { SearchBox } from "./search-box";
import { StateMark } from "./state-mark";

const groups = { checked: "Checked", hidden: "Not visible from code", waiting: "Not covered yet" };
type Group = keyof typeof groups;
export type Version = string;

const tools: Record<string, string> = {
  checkov: "Checkov",
  opa: "Pulli's own rule",
  security_hub: "AWS Security Hub",
  prowler: "Prowler",
};

type Checked = Library["controls"][number];
type Unchecked = Library["not_visible"][number];
type Item = (Checked | Unchecked) & { group: Group };

const isChecked = (item: Item): item is Checked & { group: Group } => "checks" in item;

function order(one: string, other: string): number {
  const [a, b] = [one.split(".").map(Number), other.split(".").map(Number)];
  const at = a.findIndex((part, index) => part !== b[index]);
  return at < 0 ? a.length - b.length : (a[at] ?? 0) - (b[at] ?? 0);
}

function wordsOf(item: Item): string {
  const more = isChecked(item)
    ? [item.summary, ...item.checks.map((check) => check.id), ...Object.values(item.seen_in).flat()]
    : [item.why];
  const kinds = item.applies_to.flatMap((type) => [type, kindWord(type)]);
  return [item.title, ...Object.values(item.numbers), ...kinds, ...more].join(" ").toLowerCase();
}

function Line({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="grid gap-x-4 sm:grid-cols-[11rem_1fr]">
      <dt className="text-muted">{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function Entry({ item, version, library }: { item: Item; version: Version; library: Library }) {
  const others = Object.entries(item.numbers).filter(([id]) => id !== version);
  return (
    <li className="border-t border-rule">
      <details className="group">
        <summary className="grid list-none grid-cols-[3.5rem_1fr_auto] items-baseline sm:grid-cols-[3.5rem_1fr_11rem_auto] gap-x-3 px-5 py-3 transition-colors duration-150 hover:bg-raised sm:px-8 wide:px-14">
          <span className="code text-[13px] text-muted">{item.numbers[version]}</span>
          <span>
            <span className="font-semibold">{item.title}</span>
            <span className="block text-small text-muted">{isChecked(item) ? item.summary : item.why}</span>
          </span>
          <span className="flex items-center gap-2 text-small max-sm:order-1 max-sm:col-start-2">
            {item.group !== "waiting" && (
              <StateMark state={item.group === "checked" ? "unproven" : "hidden"} />
            )}
            {groups[item.group]}
          </span>
          <span
            aria-hidden="true"
            className="text-muted transition-transform duration-150 group-open:rotate-45"
          >
            +
          </span>
        </summary>
        <dl className="space-y-2 px-5 pt-1 pb-5 text-small sm:px-8 sm:pl-[calc(2rem+4.25rem)] wide:pr-14 wide:pl-[calc(3.5rem+4.25rem)]">
          {isChecked(item) && (
            <>
              <Line name="When it is open">{item.when_open}</Line>
              <Line name="What proves it">
                <ul>
                  {item.checks.map((check) => (
                    <li key={check.id} className="wrap-anywhere">
                      <span className="code text-[13px]">{check.id}</span>, {tools[check.tool] ?? check.tool}
                    </li>
                  ))}
                </ul>
              </Line>
              {Object.entries(item.seen_in).map(([tool, ids]) => (
                <Line key={tool} name={`In ${tools[tool] ?? tool}`}>
                  <span className="code text-[13px] wrap-anywhere">{ids.join(", ")}</span>
                </Line>
              ))}
            </>
          )}
          <Line name="Concerns">
            {item.applies_to.length ? item.applies_to.map(kindWord).join(", ") : "the whole AWS account"}
          </Line>
          {others.map(([id, number]) => (
            <Line key={id} name={`In ${library.benchmarks[id]?.title.split(" ").at(-1)}`}>
              <span className="code text-[13px]">{number}</span>
            </Line>
          ))}
          {isChecked(item) && (
            <Line name="Mapping">
              {item.reviewed_by
                ? `Proposed by ${item.proposed_by}, reviewed by ${item.reviewed_by}`
                : `Proposed by ${item.proposed_by}. No person has reviewed it yet`}
            </Line>
          )}
        </dl>
      </details>
    </li>
  );
}

type Props = { library: Library; words: string };

export function Controls({ library, words: given }: Props) {
  const [version, setVersion] = useState<Version>(library.default_benchmark);
  const [group, setGroup] = useState<Group | "all">("all");
  const [words, setWords] = useState(given);
  const items = useMemo(() => {
    const marked = (list: (Checked | Unchecked)[], name: Group) =>
      list.map((item) => ({ ...item, group: name }));
    return [
      ...marked(library.controls, "checked"),
      ...marked(library.not_visible, "hidden"),
      ...marked(library.not_covered, "waiting"),
    ]
      .filter((item) => version in item.numbers)
      .sort((one, other) => order(one.numbers[version] ?? "", other.numbers[version] ?? ""));
  }, [library, version]);
  const counted = (name: Group) => items.filter((item) => item.group === name);
  const checked = counted("checked").filter(isChecked);
  const reviewed = checked.filter((item) => item.reviewed_by).length;
  const wanted = words.toLowerCase().split(/\s+/).filter(Boolean);
  const found = items.filter((item) => {
    const text = wanted.length ? wordsOf(item) : "";
    return wanted.every((word) => text.includes(word)) && (group === "all" || item.group === group);
  });
  const said = `Pulli checks ${checked.length} of ${items.length} controls`;
  const dots = checked.map((item) => ({ id: item.slug, state: "unproven" as const }));
  const search = (next: string) => {
    setWords(next);
    history.replaceState(null, "", next ? `/controls?${new URLSearchParams({ words: next })}` : "/controls");
  };
  return (
    <Frame
      name="What Pulli covers"
      strip={{ drawing: <Kolam small run="start" dots={dots} />, text: said }}
      border={
        <>
          <div className="py-6 wide:pt-16">
            <Kolam
              run="start"
              dots={dots}
              label={`${checked.length} dots, one for each control that is checked`}
            />
          </div>
          <h2 className="wide text-title">{said}</h2>
          <dl className="mt-6">
            <div className="grid grid-cols-[auto_1fr] gap-x-3 border-t border-rule py-3">
              <dt className="contents">
                <span className="pt-1">
                  <StateMark state="unproven" />
                </span>
                <span className="font-semibold">Checked, {checked.length}</span>
              </dt>
              <dd className="col-start-2 text-small text-muted">
                A tool looks at the Terraform plan and gives a result with the line that decides it.
              </dd>
            </div>
            <div className="grid grid-cols-[auto_1fr] gap-x-3 border-t border-rule py-3">
              <dt className="contents">
                <span className="pt-1">
                  <StateMark state="hidden" />
                </span>
                <span className="font-semibold">Not visible from code, {counted("hidden").length}</span>
              </dt>
              <dd className="col-start-2 text-small text-muted">
                Only the AWS account itself can show these, such as who has a second sign-in step. No closed
                line speaks for them.
              </dd>
            </div>
            <div className="grid grid-cols-[auto_1fr] gap-x-3 border-t border-rule py-3">
              <dt className="contents">
                <span className="size-4" />
                <span className="font-semibold">Not covered yet, {counted("waiting").length}</span>
              </dt>
              <dd className="col-start-2 text-small text-muted">
                Code could show these, but Pulli has no check for them today.
              </dd>
            </div>
          </dl>
          <p className="border-t border-rule pt-3 text-small text-muted">
            {reviewed === checked.length
              ? "A person has reviewed every mapping."
              : reviewed
                ? `${checked.length - reviewed} of ${checked.length} mappings still wait for a person to review them.`
                : `No person has reviewed these ${checked.length} mappings yet.`}
          </p>
        </>
      }
    >
      <div className="px-5 pb-6 sm:px-8 wide:px-14">
        <h1 className="wide text-large sm:text-display">Controls</h1>
        <div className="mt-6 flex flex-wrap items-end gap-x-6 gap-y-4">
          <div className="min-w-60 grow">
            <SearchBox label="Search names, numbers and checks" value={words} onSearch={search} />
          </div>
          <label className="text-small text-muted">
            Version
            <select
              value={version}
              onChange={(event) => setVersion(event.target.value)}
              className="mt-1 block rounded border border-rule bg-body h-11 px-3 text-base text-text"
            >
              {Object.entries(library.benchmarks).map(([id, item]) => (
                <option key={id} value={id}>
                  {item.title}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-3">
          <Choices
            label="Which controls"
            options={{ all: "All", ...groups }}
            chosen={group}
            onChoose={setGroup}
          />
          <p role="status" className="text-small text-muted">
            {found.length === items.length
              ? `${items.length} controls`
              : `${found.length} of ${items.length} controls`}
          </p>
        </div>
      </div>
      <ul aria-label="Controls" className="mb-10 border-b border-rule">
        {found.map((item) => (
          <Entry key={item.slug} item={item} version={version} library={library} />
        ))}
      </ul>
    </Frame>
  );
}
