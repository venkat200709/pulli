const MOST = 4_000_000;

export function carried(before: string, after: string): (number | null)[] {
  const old = before.split("\n");
  const fresh = after.split("\n");
  const from: (number | null)[] = fresh.map(() => null);
  let top = 0;
  while (top < old.length && top < fresh.length && old[top] === fresh[top]) from[top] = top++;
  let end = 0;
  while (end < old.length - top && end < fresh.length - top && old.at(-1 - end) === fresh.at(-1 - end)) {
    from[fresh.length - 1 - end] = old.length - 1 - end;
    end++;
  }
  const [rows, columns] = [old.length - top - end, fresh.length - top - end];
  if (!rows || !columns || rows * columns > MOST) return from;
  const width = columns + 1;
  const common = new Uint16Array((rows + 1) * width);
  const at = (i: number, j: number) => common[i * width + j] ?? 0;
  for (let i = rows - 1; i >= 0; i--)
    for (let j = columns - 1; j >= 0; j--)
      common[i * width + j] =
        old[top + i] === fresh[top + j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
  for (let i = 0, j = 0; i < rows && j < columns; ) {
    if (old[top + i] === fresh[top + j]) from[top + j++] = top + i++;
    else if (at(i + 1, j) >= at(i, j + 1)) i++;
    else j++;
  }
  return from;
}

export function changedLines(before: string, after: string): Set<number> {
  const fresh = after.split("\n");
  return new Set(
    carried(before, after).flatMap((from, at) => (from === null && fresh[at]?.trim() ? [at + 1] : [])),
  );
}

type Written = { number: number; base: number; code: string | null };

export function origins(rounds: Written[], round: Written): number[] {
  const code = round.code ?? "";
  const base = round.number ? rounds.find((item) => item.number === round.base) : undefined;
  if (!base?.code) return code.split("\n").map(() => round.number);
  const earlier = origins(rounds, base);
  return carried(base.code, code).map((from) => (from === null ? round.number : (earlier[from] ?? 0)));
}
