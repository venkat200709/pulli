import type { Metadata } from "next";
import { readResults } from "@/api/server";
import { Benchmark } from "@/components/benchmark";

export const metadata: Metadata = { title: "Benchmarks" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function Page({ searchParams }: Props) {
  const [results, { model, group }] = await Promise.all([readResults(), searchParams]);
  const text = (value: typeof model) => (typeof value === "string" ? value : undefined);
  return <Benchmark results={results ?? []} model={text(model)} group={text(group)} />;
}
