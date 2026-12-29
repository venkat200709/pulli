"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { type Health, type Library, type Refusal, Refused, send } from "@/api/client";
import { Button } from "./button";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { Notice } from "./notice";
import { RequestBox } from "./request-box";
import { StateMark } from "./state-mark";

const examples = [
  "A private bucket for app logs, deleted after 90 days",
  "A bucket for customer invoices that keeps old versions and that nobody outside the account can read",
  "Storage in Mumbai for patient scans, and a second bucket for the reports written about them",
];

function useHealth(initial: Health | null) {
  const [health, setHealth] = useState(initial);
  const ready = health?.database && health.model;
  useEffect(() => {
    if (ready) return;
    const timer = setInterval(async () => {
      const response = await fetch("/api/health").catch(() => null);
      if (response?.ok) setHealth(await response.json());
    }, 5000);
    return () => clearInterval(timer);
  }, [ready]);
  return { ready, message: health?.message ?? "Pulli is starting" };
}

export function Composer({ library, health }: { library: Library; health: Health | null }) {
  const router = useRouter();
  const [request, setRequest] = useState("");
  const [benchmark, setBenchmark] = useState(library.default_benchmark);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [sending, setSending] = useState(false);
  const { ready, message } = useHealth(health);
  const box = useRef<HTMLTextAreaElement>(null);
  const controls = library.controls.filter(
    (control) => benchmark in control.numbers && control.applies_to.includes("aws_s3_bucket"),
  );

  useEffect(() => box.current?.focus({ preventScroll: true }), []);

  const start = async () => {
    if (sending || !ready) return;
    setSending(true);
    setRefusal(null);
    try {
      router.push(`/runs/${await send("runs", { request, benchmark })}`);
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setRefusal(error.refusal);
      setSending(false);
      box.current?.focus();
    }
  };

  const dots = controls.map((control) => ({ id: control.slug, state: "unproven" as const }));
  const text = `${controls.length} checks for every bucket`;
  return (
    <Frame
      strip={{ drawing: <Kolam small run="start" dots={dots} />, text }}
      border={
        <>
          <div className="py-6 wide:pt-16">
            <Kolam run="start" dots={dots} label="Dots with no line yet" />
          </div>
          <h2 className="wide text-title">{text}</h2>
          <p className="mt-2 mb-6 text-muted">
            Each dot is one CIS control on one bucket. A dot that holds earns its piece of the line. When all
            of them hold, the line closes.
          </p>
          <ul>
            {controls.map((control) => (
              <li
                key={control.slug}
                className="grid grid-cols-[auto_1fr_auto] gap-x-3 border-t border-rule py-3"
              >
                <span className="pt-1">
                  <StateMark state="unproven" />
                </span>
                <span>
                  <span className="block font-semibold">{control.title}</span>
                  <span className="block text-small text-muted">{control.summary}</span>
                </span>
                <span className="code pt-1 text-[13px] text-muted">{control.numbers[benchmark]}</span>
              </li>
            ))}
          </ul>
        </>
      }
    >
      <div className="flex grow flex-col px-5 pb-16 sm:px-8 wide:px-14">
        <h1 className="mb-3 text-muted">What should AWS store for you?</h1>
        <RequestBox
          ref={box}
          value={request}
          onChange={setRequest}
          onSend={start}
          placeholder="A private bucket for"
        />
        <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-4">
          <Button onClick={start} disabled={sending || !ready || request.trim().length < 8}>
            {sending ? "Starting" : "Write the Terraform"}
          </Button>
          <label className="flex items-center gap-2 text-small text-muted">
            Checked against
            <select
              value={benchmark}
              onChange={(event) => setBenchmark(event.target.value)}
              className="rounded border border-rule bg-body px-2 py-1.5 text-text"
            >
              {Object.entries(library.benchmarks).map(([id, item]) => (
                <option key={id} value={id}>
                  {item.title}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div aria-live="polite" className="mt-6 empty:hidden">
          {refusal && <Notice title={refusal.message}>{refusal.next_step}</Notice>}
          {!ready && <Notice title={message}>New runs can start as soon as this is ready.</Notice>}
        </div>
        <section className="mt-14 max-w-[62ch]">
          <h2 className="mb-1 text-small text-muted">Or start from one of these</h2>
          <ul>
            {examples.map((example) => (
              <li key={example} className="border-t border-rule">
                <button
                  type="button"
                  onClick={() => {
                    setRequest(example);
                    box.current?.focus();
                  }}
                  className="w-full py-3 text-left underline-offset-4 hover:underline"
                >
                  {example}
                </button>
              </li>
            ))}
          </ul>
          <p className="border-t border-rule pt-3 text-small text-muted">
            Pulli builds S3 storage so far. It says so when a request needs more than that.
          </p>
        </section>
      </div>
    </Frame>
  );
}
