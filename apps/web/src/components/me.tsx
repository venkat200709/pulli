"use client";

import { createContext, type ReactNode, useContext } from "react";
import { type Me, nobody, type Right } from "@/api/client";

const Known = createContext(nobody);

export function MeProvider({ me, children }: { me: Me; children: ReactNode }) {
  return <Known value={me}>{children}</Known>;
}

export function useMe() {
  const me = useContext(Known);
  return { ...me, may: (right: Right) => me.rights.includes(right) };
}
