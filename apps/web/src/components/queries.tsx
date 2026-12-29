"use client";

import { isServer, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Refused } from "@/api/client";

const fresh = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 5000,
        retry: (count, error) => !(error instanceof Refused) && count < 2,
      },
    },
  });

let kept: QueryClient | undefined;

function client() {
  if (isServer) return fresh();
  kept ??= fresh();
  return kept;
}

export function Queries({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={client()}>{children}</QueryClientProvider>;
}
