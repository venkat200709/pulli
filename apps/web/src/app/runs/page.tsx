import type { Metadata } from "next";
import { readRuns } from "@/api/server";
import { RunsPage } from "@/components/runs";
import { type Filter, isFilter, searchFor } from "@/run/listed";

export const metadata: Metadata = { title: "Runs" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function Page({ searchParams }: Props) {
  const { words, found } = await searchParams;
  const filter: Filter = isFilter(found) ? found : "all";
  const asked = typeof words === "string" ? words.slice(0, 200) : "";
  const first = (await readRuns(searchFor(asked, filter))) ?? { runs: [], next: null };
  return <RunsPage first={first} words={asked} filter={filter} />;
}
