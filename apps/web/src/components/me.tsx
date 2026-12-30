"use client";

import { useRouter } from "next/navigation";
import { createContext, type ReactNode, useCallback, useContext } from "react";
import { type Me, nobody, type Right } from "@/api/client";

const Known = createContext(nobody);

export function MeProvider({ me, children }: { me: Me; children: ReactNode }) {
  return <Known value={me}>{children}</Known>;
}

export function useMe() {
  const me = useContext(Known);
  return { ...me, may: (right: Right) => me.rights.includes(right) };
}

export function useGo() {
  const router = useRouter();
  const { trial } = useMe();
  const visiting = trial !== null;
  return useCallback(
    (path: string) => (visiting ? location.assign(path) : router.push(path)),
    [visiting, router],
  );
}
