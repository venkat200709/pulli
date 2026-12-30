import type { Metadata } from "next";
import { builds, readLibrary, readLog } from "@/api/server";
import { Checker } from "@/components/checker";
import { filesIn } from "@/run/files";

export const metadata: Metadata = { title: "Check your own Terraform" };

type Props = { searchParams: Promise<{ from?: string | string[] }> };

export default async function Page({ searchParams }: Props) {
  await builds();
  const { from } = await searchParams;
  const [library, log] = await Promise.all([readLibrary(), typeof from === "string" ? readLog(from) : null]);
  if (!library) throw new Error("The control library is missing");
  const first = log?.[0]?.payload;
  const run = first?.type === "run.created" ? first : null;
  return (
    <Checker
      library={library}
      given={run?.given ? filesIn(run.given.code, run.given.settings) : []}
      benchmark={run?.benchmark ?? null}
    />
  );
}
