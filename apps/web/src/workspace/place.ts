"use client";

import { tell } from "@/api/client";
import type { Command } from "@/components/commands";
import { useMe } from "@/components/me";

export type { Command };

export async function goTo(workspace: string) {
  await tell("POST", "me/workspace", { workspace });
  location.assign("/studio");
}

async function signOut() {
  await tell("POST", "sign-out", {});
  location.assign("/sign-in");
}

export function usePlace(): { others: Command[]; leave: Command[] } {
  const me = useMe();
  return {
    others: me.workspaces
      .filter((item) => item.id !== me.workspace)
      .map((item) => ({ name: `Go to ${item.name}`, run: () => goTo(item.id) })),
    leave: me.login ? [{ name: "Sign out", run: signOut }] : [],
  };
}
