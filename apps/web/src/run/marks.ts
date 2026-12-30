import { closedBy, type Round, type RunView, type Shown } from "./view";

export type LineMark = { line: number; state: "holds" | "open"; dots: string[]; title: string; note: string };

const within = (title: string) => title.charAt(0).toLowerCase() + title.slice(1);

export function marksFor(
  dots: Shown[],
  round: Round | undefined,
  view: RunView,
  changed: Set<number>,
): LineMark[] {
  if (!round?.judged) return [];
  const closed = closedBy(view, round);
  const marks = new Map<number, LineMark>();
  for (const { id, title, evidence } of dots) {
    const lines = evidence.flatMap(({ line, result }) => (line ? [{ line, open: result !== "pass" }] : []));
    for (const { line, open } of lines) {
      const mark = marks.get(line) ?? { line, state: "holds", dots: [], title: "", note: "" };
      if (open) mark.state = "open";
      if (!mark.dots.includes(id)) {
        mark.dots.push(id);
        mark.title = mark.title ? `${mark.title}, ${title}` : title;
      }
      marks.set(line, mark);
    }
    if (!closed.has(id)) continue;
    const at = lines.map(({ line }) => line).sort((one, other) => one - other);
    const noted = marks.get(at.find((line) => changed.has(line)) ?? at[0] ?? 0);
    if (noted)
      noted.note = noted.note
        ? `${noted.note}, ${within(title)}`
        : `Closed by round ${round.number}: ${within(title)}`;
  }
  return [...marks.values()].sort((one, other) => one.line - other.line);
}
