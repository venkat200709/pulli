import type { Metadata } from "next";
import { readHealth, readLibrary, tries } from "@/api/server";
import { Composer } from "@/components/composer";

export const metadata: Metadata = { title: "New request" };

type Props = { searchParams: Promise<{ request?: string | string[] }> };

export default async function Page({ searchParams }: Props) {
  await tries();
  const [library, health, { request }] = await Promise.all([
    readLibrary(),
    readHealth().catch(() => null),
    searchParams,
  ]);
  if (!library) throw new Error("The control library is missing");
  const asked = typeof request === "string" ? request.slice(0, 1000) : "";
  return <Composer library={library} health={health} asked={asked} />;
}
