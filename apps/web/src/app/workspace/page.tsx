import type { Metadata } from "next";
import { readAudit, readExceptions, readFeedback, readMe, readWork, readWorkspace } from "@/api/server";
import { WorkspacePage } from "@/components/workspace";

export const metadata: Metadata = { title: "Workspace" };

export default async function Page() {
  const { rights } = await readMe();
  const [judges, owns] = [rights.includes("review"), rights.includes("own")];
  const [view, exceptions, audit, feedback, work] = await Promise.all([
    readWorkspace(),
    readExceptions(),
    judges ? readAudit() : null,
    judges ? readFeedback() : null,
    owns ? readWork() : null,
  ]);
  return <WorkspacePage first={{ view, exceptions, audit, feedback, work }} />;
}
