import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";
import { readLibrary, readLog } from "@/api/server";
import { Studio } from "@/components/studio";

type Props = { params: Promise<{ id: string }> };

const log = cache(readLog);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const events = await log((await params).id);
  const first = events?.[0]?.payload;
  return { title: first?.type === "run.created" ? first.request : "No such run" };
}

export default async function Page({ params }: Props) {
  const { id } = await params;
  const [events, library] = await Promise.all([log(id), readLibrary()]);
  if (!events || !library) notFound();
  return <Studio key={id} id={id} home={`runs/${id}`} log={events} library={library} />;
}
