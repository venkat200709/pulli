import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { readMe } from "@/api/server";
import { SignIn } from "@/components/sign-in";

export const metadata: Metadata = { title: "Sign in" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function Page({ searchParams }: Props) {
  const { then, problem } = await searchParams;
  const me = await readMe();
  if (!me.sign_in || me.workspace) redirect("/");
  return (
    <SignIn
      then={typeof then === "string" ? then : "/"}
      problem={typeof problem === "string" ? problem : null}
    />
  );
}
