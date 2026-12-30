"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { type Health, type Library, type Refusal, Refused, send } from "@/api/client";
import { Button, quiet } from "./button";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { useGo, useMe } from "./me";
import { Notice } from "./notice";
import { RequestBox } from "./request-box";
import { Section } from "./section";
import { StateMark } from "./state-mark";

const examples = [
  "A private bucket for app logs, deleted after 90 days",
  "A public web server and a Postgres database for orders",
  "Record every API call in this account and keep the records for a year",
];

const services: [string, string[]][] = [
  ["S3 buckets", ["aws_s3_bucket"]],
  ["EC2 servers", ["aws_instance", "aws_ebs_volume", "aws_security_group"]],
  ["RDS databases", ["aws_db_instance"]],
  ["EFS shared folders", ["aws_efs_file_system"]],
  ["VPC networks", ["aws_vpc"]],
  ["IAM rights", ["aws_iam_role", "aws_iam_user", "aws_iam_account_password_policy"]],
  ["KMS keys", ["aws_kms_key"]],
  ["CloudTrail audit trails", ["aws_cloudtrail"]],
];

type Control = Library["controls"][number];

function Checks({ controls, benchmark }: { controls: Control[]; benchmark: string }) {
  return controls.map((control) => (
    <li key={control.slug} className="grid grid-cols-[auto_1fr_auto] gap-x-3 py-3">
      <span className="pt-1">
        <StateMark state="unproven" />
      </span>
      <span>
        <span className="block font-semibold">{control.title}</span>
        <span className="block text-small text-muted">{control.summary}</span>
      </span>
      <span className="code pt-1 text-[13px] text-muted">{control.numbers[benchmark]}</span>
    </li>
  ));
}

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

type Props = { library: Library; health: Health | null; asked: string };

export function Composer({ library, health, asked }: Props) {
  const go = useGo();
  const { trial } = useMe();
  const [request, setRequest] = useState(asked);
  const [benchmark, setBenchmark] = useState(library.default_benchmark);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [sending, setSending] = useState(false);
  const { ready, message } = useHealth(health);
  const spent = trial?.left === 0;
  const box = useRef<HTMLTextAreaElement>(null);
  const controls = library.controls.filter((control) => benchmark in control.numbers);
  const about = (types: string[]) =>
    controls.filter((control) => control.applies_to.some((type) => types.includes(type)));

  useEffect(() => box.current?.focus({ preventScroll: true }), []);

  const start = async () => {
    if (sending || !ready || spent) return;
    setSending(true);
    setRefusal(null);
    try {
      go(`/runs/${await send("runs", { request, benchmark })}`);
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setRefusal(error.refusal);
      setSending(false);
      box.current?.focus();
    }
  };

  const dots = controls.map((control) => ({ id: control.slug, state: "unproven" as const }));
  const text = `${controls.length} CIS controls to check`;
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
            Your request brings the ones that concern what it builds. Each dot is one control on one resource.
            A dot that holds earns its piece of the line. When all of them hold, the line closes.
          </p>
          {services.map(([name, types]) => {
            const found = about(types);
            return found.length ? (
              <Section key={name} title={name} count={found.length}>
                <Checks controls={found} benchmark={benchmark} />
              </Section>
            ) : null;
          })}
        </>
      }
    >
      <div className="flex grow flex-col px-5 pb-16 sm:px-8 wide:px-14">
        <h1 className="mb-3 text-muted">What do you need on AWS?</h1>
        <RequestBox
          ref={box}
          value={request}
          onChange={setRequest}
          onSend={start}
          placeholder="A private bucket for"
        />
        <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-4">
          <Button onClick={start} disabled={sending || !ready || spent || request.trim().length < 8}>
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
        {trial && !spent && (
          <p className="mt-4 text-small text-muted">
            You can start {trial.left} live {trial.left === 1 ? "run" : "runs"} today. Your requests are
            deleted after a day.
          </p>
        )}
        <div aria-live="polite" className="mt-6 empty:hidden">
          {refusal && <Notice title={refusal.message}>{refusal.next_step}</Notice>}
          {spent && (
            <Notice
              title="No live runs are left for today"
              actions={
                <Link href="/recorded" className={quiet}>
                  Look at recorded runs
                </Link>
              }
            >
              Tomorrow there are new ones. The recorded runs are real ones, with their code and evidence.
            </Notice>
          )}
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
            <li className="border-t border-rule">
              <Link href="/check" className="block py-3 underline-offset-4 hover:underline">
                Check Terraform that you already have
              </Link>
            </li>
          </ul>
          <p className="border-t border-rule pt-3 text-small text-muted">
            Pulli builds S3, EC2, RDS, EFS, VPC, IAM, KMS and CloudTrail. It says so when a request needs more
            than that.
          </p>
        </section>
      </div>
    </Frame>
  );
}
