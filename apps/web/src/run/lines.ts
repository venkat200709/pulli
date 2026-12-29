export function changedLines(before: string, after: string): Set<number> {
  const old = before.split("\n");
  const fresh = after.split("\n");
  const width = fresh.length + 1;
  const common = new Uint16Array((old.length + 1) * width);
  const at = (i: number, j: number) => common[i * width + j] ?? 0;
  for (let i = old.length - 1; i >= 0; i--)
    for (let j = fresh.length - 1; j >= 0; j--)
      common[i * width + j] =
        old[i] === fresh[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
  const changed = new Set<number>();
  for (let i = 0, j = 0; j < fresh.length; ) {
    if (i < old.length && old[i] === fresh[j]) {
      i++;
      j++;
    } else if (i < old.length && at(i + 1, j) >= at(i, j + 1)) {
      i++;
    } else {
      if (fresh[j]?.trim()) changed.add(j + 1);
      j++;
    }
  }
  return changed;
}
