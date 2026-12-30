import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";
import { readLibrary, readShared } from "@/api/server";
import { Studio } from "@/components/studio";

type Props = { params: Promise<{ token: string }> };

const log = cache(readShared);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const events = await log((await params).token);
  const first = events?.[0]?.payload;
  const title = first?.type === "run.created" ? first.request : "No such run";
  return { title, robots: { index: false, follow: false }, referrer: "no-referrer" };
}

export default async function Page({ params }: Props) {
  const { token } = await params;
  const [events, library] = await Promise.all([log(token), readLibrary()]);
  const id = events?.[0]?.run;
  if (!events || !id || !library) notFound();
  return <Studio kind="shared" id={id} home={`shared/${token}`} log={events} library={library} />;
}
