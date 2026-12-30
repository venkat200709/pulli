"use client";

import { Button } from "@/components/button";

export default function Failed({ reset }: { reset: () => void }) {
  return (
    <main className="px-5 py-20 sm:px-8 wide:px-14">
      <h1 className="wide text-large">Pulli is not answering</h1>
      <p className="mt-3 mb-8 text-muted">
        The API did not reply. The{" "}
        <a href="/status" className="underline underline-offset-4">
          status page
        </a>{" "}
        says which part it is.
      </p>
      <Button onClick={reset}>Try again</Button>
    </main>
  );
}
