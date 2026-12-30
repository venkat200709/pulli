import type { Status } from "@/api/client";
import type { State } from "@/run/view";

export type PartState = Status["parts"][number];
export type Tick = { day: string; held: number | null };

export const SHOWN = 90;
const DAY = 86_400_000;

type Words = { name: string; down: string; still: string };
const parts: Record<PartState["part"], Words> = {
  website: {
    name: "Pages",
    down: "Some pages do not open",
    still: "Runs that have started go on.",
  },
  database: {
    name: "Runs and files",
    down: "Runs and files cannot be read",
    still: "Nothing can start until they are back.",
  },
  worker: {
    name: "Work in the background",
    down: "Nothing works in the background",
    still: "New runs wait, and start by themselves.",
  },
  model: {
    name: "The model",
    down: "The model does not answer",
    still: "Checking your own Terraform still works. New requests have to wait.",
  },
  sandbox: {
    name: "The sandbox",
    down: "The sandbox does not answer",
    still: "Finished runs stay as they are. New checks have to wait.",
  },
  news: {
    name: "Live signals",
    down: "Some live signals arrive late",
    still: "Everything else works.",
  },
  backup: {
    name: "Backups",
    down: "There is no fresh backup",
    still: "Nothing is lost, and everything else works.",
  },
};

export const silent: Status = {
  at: "",
  parts: [{ part: "database", works: false, at: null, days: [] }],
};

export const nameOf = ({ part }: PartState) => parts[part].name;

export const stateOf = ({ works }: PartState): State =>
  works === null ? "unproven" : works ? "holds" : "open";

export const wordOf = ({ works }: PartState) =>
  works === null ? "Not known" : works ? "Works" : "Does not work";

export function lineOf(part: PartState): string {
  if (part.works === null) return "Nobody has looked in the last minutes.";
  const { down, still } = parts[part.part];
  return part.works ? "Works." : `${down}. ${still}`;
}

export function headline({ parts: all }: Status): string {
  const down = all.filter(({ works }) => works === false);
  const [first] = down;
  if (first && down.length === 1) return parts[first.part].down;
  if (first) return `${down.length} of ${all.length} parts do not work`;
  const unknown = all.filter(({ works }) => works === null).length;
  if (unknown) return `${unknown} of ${all.length} parts are not known`;
  return "Everything works";
}

export function ticksOf({ days }: PartState, today: Date): Tick[] {
  const held = new Map(days.map((item) => [item.day, item.held]));
  return Array.from({ length: SHOWN }, (_, at) => {
    const day = new Date(today.getTime() - (SHOWN - 1 - at) * DAY).toISOString().slice(0, 10);
    return { day, held: held.get(day) ?? null };
  });
}

export function shareOf({ days }: PartState): string | null {
  if (!days.length) return null;
  const share = days.reduce((sum, { held }) => sum + held, 0) / days.length;
  const percent = Math.floor(share * 1000) / 10;
  return `Worked ${percent}% of the time ${days.length === 1 ? "today" : `over ${days.length} days`}`;
}
