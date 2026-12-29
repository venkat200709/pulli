import type { Metadata } from "next";
import { readLibrary } from "@/api/server";
import { Controls } from "@/components/controls";

export const metadata: Metadata = { title: "Controls" };

type Props = { searchParams: Promise<{ words?: string | string[] }> };

export default async function Page({ searchParams }: Props) {
  const [library, { words }] = await Promise.all([readLibrary(), searchParams]);
  if (!library) throw new Error("The control library is missing");
  return <Controls library={library} words={typeof words === "string" ? words.slice(0, 200) : ""} />;
}
