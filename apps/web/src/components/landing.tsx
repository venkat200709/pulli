import Link from "next/link";
import type { ReactNode } from "react";
import type { Library, Me, Recording, Result } from "@/api/client";
import { armName, percent } from "@/benchmark/words";
import type { Film } from "@/run/film";
import { primary, textual } from "./button";
import { Mark } from "./mark";
import { Playback } from "./playback";
import { RecordedRuns } from "./recorded";

const inset = "px-5 sm:px-8 wide:px-14";
const asked: Record<string, string> = {
  new_public: "requests that others wrote, from the public IaC-Eval set, and that nobody read before",
  open_own: "requests of our own, used to improve Pulli",
  held_out: "requests of our own, kept aside while Pulli was improved",
  iac_eval: "requests that others wrote, from the public IaC-Eval set",
};

export const places = [
  { href: "/recorded", name: "Recorded runs" },
  { href: "/benchmarks", name: "Benchmarks" },
  { href: "/about", name: "About" },
];

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-16 max-w-[64ch]">
      <h2 className="wide mb-4 text-title">{title}</h2>
      {children}
    </section>
  );
}

function Steps({ film }: { film: Film }) {
  const { dots, opened, rounds, outcome, given } = film;
  const steps = [
    given
      ? `Pulli read the code as data and chose the ${dots.length} security checks that concern it.`
      : `Pulli chose ${dots.length} security checks from the request, before any code was written.`,
    `Terraform planned the ${given ? "code" : "first draft"} in a sealed container, and Checkov and our own rules tested it. ${
      opened
        ? `${opened} of ${dots.length} checks ${opened === 1 ? "was" : "were"} open.`
        : "Every check held."
    }`,
    rounds
      ? `${rounds === 1 ? "One round" : `${rounds} rounds`} of repair ${outcome === "closed" ? "closed what was open" : "could not close everything"}. A repair that opens another check, or drops something from the request, is thrown away.`
      : "Nothing had to be repaired. When a check is open, Pulli repairs it, at most three times.",
    "Each dot is a check, and a check that holds earns its piece of the line. The model writes the code. It never decides that a check holds.",
  ];
  return (
    <ol className="border-b border-rule">
      {steps.map((step, at) => (
        <li key={step} className="grid grid-cols-[2rem_1fr] border-t border-rule py-3">
          <span aria-hidden="true" className="text-muted tabular-nums">
            {at + 1}
          </span>
          {step}
        </li>
      ))}
    </ol>
  );
}

function Numbers({ result }: { result: Result }) {
  const groups = result.groups.filter(({ group }) => group in asked);
  return (
    <table className="w-full border-b border-rule text-left">
      <caption className="mb-4 text-left text-muted">
        How often {result.model} writes a stack that is secure and holds everything asked for. The same model
        and the same requests, each {result.repeats} times.
      </caption>
      <thead className="text-small text-muted">
        <tr>
          <th scope="col" className="pb-2 font-normal">
            Asked for
          </th>
          {(["plain", "repaired"] as const).map((arm) => (
            <th key={arm} scope="col" className="pb-2 pl-6 text-right font-normal">
              {arm === "plain" ? armName.plain : "With Pulli"}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {groups.map(({ group, cases, arms }) => (
          <tr key={group} className="border-t border-rule">
            <th scope="row" className="py-3 font-normal">
              {cases} {asked[group]}
            </th>
            {(["plain", "repaired"] as const).map((name) => (
              <td key={name} className="wide pl-6 text-right text-title whitespace-nowrap tabular-nums">
                {percent(arms.find(({ arm }) => arm === name)?.passed.value ?? 0)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type Props = {
  film: Film;
  recordings: Recording[];
  result: Result | undefined;
  library: Library;
  me: Me;
  source: string | undefined;
};

export function Landing({ film, recordings, result, library, me, source }: Props) {
  const controls = library.controls.filter((control) => library.default_benchmark in control.numbers);
  const limits = [
    "It has tested files for S3, EC2, RDS, EFS, VPC, IAM, KMS and CloudTrail. It adds other parts around them, and says which ones no check looks at and what it left out.",
    "It never connects to an AWS account. You get the code and the evidence, and you decide where it runs.",
    `It checks what code can show, which is ${controls.length} controls of the ${library.benchmarks[library.default_benchmark]?.title}. The others need a look at the account, and every run lists them.`,
    "A closed line is not an audit and not a certificate. Read the code before you use it.",
  ];
  return (
    <Playback
      film={film}
      top={
        <header className={`flex items-center justify-between gap-4 pt-6 pb-5 wide:py-7 ${inset}`}>
          <Mark />
          <nav aria-label="Main" className="flex gap-4 text-small max-sm:dense sm:gap-7">
            {places.map(({ href, name }) => (
              <Link key={href} href={href} className={textual}>
                {name}
              </Link>
            ))}
          </nav>
        </header>
      }
      lead={
        <div className={`pt-8 wide:pt-4 ${inset}`}>
          <h1 className="wide max-w-[23ch] text-large text-balance sm:text-display">
            Pulli writes AWS Terraform from a plain request, and proves which security checks it passes.
          </h1>
          <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Link href="/studio" className={primary}>
              Open the Studio
            </Link>
            {me.trial && <p className="text-small text-muted">No account needed</p>}
          </div>
        </div>
      }
    >
      <div className={`pb-20 ${inset}`}>
        <Part title="What happened in this run">
          <Steps film={film} />
        </Part>
        {result && (
          <Part title="Does it help">
            <Numbers result={result} />
            <p className="mt-3 text-small text-muted">
              The second row is weak because Pulli leaves out parts that it cannot build.{" "}
              <Link href="/benchmarks" className="underline underline-offset-4">
                Every run, and how it was measured
              </Link>
            </p>
          </Part>
        )}
        <Part title="Other recorded runs">
          <RecordedRuns runs={recordings.filter(({ id }) => id !== film.run)} />
        </Part>
        <Part title="What it does not do">
          <ul className="border-b border-rule">
            {limits.map((limit) => (
              <li key={limit} className="border-t border-rule py-3">
                {limit}
              </li>
            ))}
          </ul>
        </Part>
        <footer className="mt-16 flex flex-wrap gap-x-7 gap-y-2 text-small text-muted">
          <Link href="/about" className={textual}>
            Why dots and a line
          </Link>
          <Link href="/status" className={textual}>
            Status
          </Link>
          {source && (
            <a href={source} className={textual}>
              Source code
            </a>
          )}
        </footer>
      </div>
    </Playback>
  );
}
