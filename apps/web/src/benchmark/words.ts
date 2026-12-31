import type { ArmNumbers, Brief, Result } from "@/api/client";

export type Arm = ArmNumbers["arm"];
export const arms: Arm[] = ["plain", "told", "retrieved", "repaired"];

export const armName: Record<Arm, string> = {
  plain: "Model alone",
  told: "Told to follow CIS",
  retrieved: "Pulli's first draft",
  repaired: "Pulli's finished code",
};

export const armShort: Record<Arm, string> = {
  plain: "Alone",
  told: "Told",
  retrieved: "Draft",
  repaired: "Finished",
};

export const inside = (name: string) =>
  /^(Model|Told)/.test(name) ? name[0]?.toLowerCase() + name.slice(1) : name;

export const armGets: Record<Arm, string> = {
  plain: "The model gets the request and the rules for one Terraform file.",
  told: "The model also gets the instruction to follow the CIS benchmark.",
  retrieved: "The model gets Pulli's controls and tested Terraform. Nothing is repaired.",
  repaired:
    "What Pulli hands over: the first draft, repaired where a check was open, and with what else the request asks for.",
};

export const groupName: Record<string, string> = {
  new_public: "New, public",
  open_public: "Known, public",
  open_own: "Known, our own",
  held_out: "Held out",
  open: "Open",
  iac_eval: "IaC-Eval",
};

export const groupSays: Record<string, string> = {
  new_public:
    "Drawn from the public IaC-Eval data set, each with its authors' own check of what the request needs. Nobody read them before Pulli was measured.",
  open_public: "From the same data set, but used to improve Pulli, so they flatter it.",
  open_own:
    "Written for this benchmark. All of them have been used to improve Pulli by now, so they flatter it.",
  held_out: "Written for this benchmark and kept aside. Nobody used their results to improve Pulli.",
  open: "Written for this benchmark and used to improve Pulli, so they flatter it.",
  iac_eval: "From the public IaC-Eval data set, each with its authors' own check of what the request needs.",
};

export const whyWords: Record<string, string> = {
  no_code: "The answer holds no Terraform",
  not_allowed: "The code would run programs, load modules or read from an account",
  not_valid: "Terraform refuses this code",
  needs_lookup: "The code can only be planned with a real AWS account",
  tool_fault: "A tool stopped before it had a result",
};

export const ruleWords: Record<string, string> = {
  valid: "The repaired code did not plan",
  intact: "The repair removed something that the request needs",
  held: "The repair opened a check that held before",
};

export type Standing = "passed" | "short" | "broken";
export const standingOf = (run: Brief): Standing => (run.passed ? "passed" : run.valid ? "short" : "broken");

export function sayRun(run: Brief): string {
  if (run.passed) return "Passed";
  if (!run.valid) return "Not valid";
  const parts = [
    run.open && `${run.open} open ${run.open === 1 ? "check" : "checks"}`,
    run.missing && `${run.missing} ${run.missing === 1 ? "thing" : "things"} missing`,
  ].filter(Boolean);
  return parts.join(", ");
}

export const points = (value: number) => {
  const whole = Math.round(value * 100);
  return whole > 0 ? `+${whole}` : whole < 0 ? `−${-whole}` : "0";
};

const day = new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" });
export const onDay = (date: string) => day.format(new Date(`${date}T00:00:00Z`));

export function machinesOf(counts: Result["machines"]): string {
  const names = Object.keys(counts);
  const answers = Object.values(counts).reduce((sum, count) => sum + count, 0);
  return `${answers} answers, on ${names.length === 1 ? names[0] : `${names.length} kinds of processor`}`;
}

const thinking = { off: "asked not to think first", low: "asked to think only a little" };

export function modelOf({ model, digest, thinking: asked }: Result): string {
  const version = digest ? digest.replace("sha256:", "").slice(0, 12) : "hosted, so its version is not known";
  return [model, version, ...(asked ? [thinking[asked]] : [])].join(", ");
}

export function shortOf(result: Result, results: Result[]): string {
  const name = result.model.replace(/^.*\//, "");
  const others = results.filter((item) => item !== result && item.model === result.model);
  if (!others.length) return name;
  const version = `${name}, ${result.pulli ? `Pulli ${result.pulli}` : "first measurement"}`;
  return others.some((item) => item.pulli === result.pulli)
    ? `${version}, ${result.cases.length} prompts`
    : version;
}

export const lasting = (seconds: number) =>
  seconds < 60 ? `${Math.round(seconds)} s` : `${(seconds / 60).toFixed(1)} min`;

export const often = (count: number) => (count === 1 ? "once" : `${count} times`);

export const percent = (value: number) => `${Math.round(value * 100)} %`;

export function groupOf(result: Result, asked: string | undefined) {
  return result.groups.find((item) => item.group === asked) ?? result.groups[0];
}
