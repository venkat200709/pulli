import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";
import { readBenchmarkRun, readResults } from "@/api/server";
import { BenchmarkRunPage } from "@/components/benchmark-run";

type Props = { params: Promise<{ name: string; run: string }> };

const one = cache(readBenchmarkRun);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { name, run } = await params;
  const found = await one(name, run);
  return { title: found ? `Benchmark run ${run}` : "No such run" };
}

export default async function Page({ params }: Props) {
  const { name, run } = await params;
  const [found, results] = await Promise.all([one(name, run), readResults()]);
  const result = results?.find((item) => item.name === name);
  if (!found || !result) notFound();
  return <BenchmarkRunPage result={result} found={found} />;
}
