import type { Metadata } from "next";
import { readLive } from "@/api/server";
import { LivePage } from "@/components/live";

export const metadata: Metadata = { title: "Live" };
export const dynamic = "force-dynamic";

export default async function Page() {
  const first = await readLive();
  if (!first) throw new Error("The saved stacks could not be read");
  return <LivePage first={first} />;
}
