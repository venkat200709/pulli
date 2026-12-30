import type { Metadata } from "next";
import { readStatus } from "@/api/server";
import { StatusPage } from "@/components/status-page";
import { silent } from "@/status/words";

export const metadata: Metadata = { title: "Status" };
export const dynamic = "force-dynamic";

export default async function Page() {
  return <StatusPage first={(await readStatus().catch(() => null)) ?? silent} />;
}
