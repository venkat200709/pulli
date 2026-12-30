import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";
import { readLibrary, readStack, readWatch } from "@/api/server";
import { StackPage } from "@/components/stack-page";

type Props = { params: Promise<{ stack: string }> };

const found = cache(readStack);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const view = await found((await params).stack);
  return { title: view ? view.stack.name : "No such stack" };
}

export default async function Page({ params }: Props) {
  const { stack } = await params;
  const [first, library] = await Promise.all([found(stack), readLibrary()]);
  if (!first || !library) notFound();
  const id = first.stack.watch;
  const log = id ? await readWatch(id) : null;
  return <StackPage key={stack} first={first} library={library} watch={id && log ? { id, log } : null} />;
}
