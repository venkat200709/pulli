import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { readLog } from "@/api/server";
import { Compare } from "@/components/compare";

export const metadata: Metadata = { title: "Two runs side by side" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function Page({ searchParams }: Props) {
  const { one, other } = await searchParams;
  if (typeof one !== "string" || typeof other !== "string") notFound();
  const [first, second] = await Promise.all([readLog(one), readLog(other)]);
  if (!first || !second) notFound();
  return <Compare logs={[first, second]} />;
}
