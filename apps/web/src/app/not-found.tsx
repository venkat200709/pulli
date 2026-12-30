import Link from "next/link";
import { primary } from "@/components/button";

export default function NotFound() {
  return (
    <main className="px-5 py-20 sm:px-8 wide:px-14">
      <h1 className="wide text-large">There is no page here</h1>
      <p className="mt-3 mb-8 text-muted">Check the link, or start a new request.</p>
      <Link href="/studio" className={primary}>
        New request
      </Link>
    </main>
  );
}
