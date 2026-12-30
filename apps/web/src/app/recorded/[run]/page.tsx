import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";
import { readLibrary, readRecording } from "@/api/server";
import { Studio } from "@/components/studio";

type Props = { params: Promise<{ run: string }> };

const log = cache(readRecording);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const events = await log((await params).run);
  const first = events?.[0]?.payload;
  return { title: first?.type === "run.created" ? first.request : "No such run" };
}

export default async function Page({ params }: Props) {
  const { run } = await params;
  const [events, library] = await Promise.all([log(run), readLibrary()]);
  if (!events?.length || !library) notFound();
  return <Studio kind="recorded" id={run} home={`recorded/${run}`} log={events} library={library} />;
}
