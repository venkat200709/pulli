export type Word = { at: number; text: string; kind: "word" | "string" | "value" | "comment" | null };

const kinds = ["comment", "string", "value", "word"] as const;
const known =
  /((?:#|\/\/).*)|("(?:[^"\\]|\\.)*"?)|\b(\d+(?:\.\d+)?|true|false|null)\b|\b(resource|data|locals|variable|output|provider|terraform|module)\b/g;

export function wordsOf(line: string): Word[] {
  const words: Word[] = [];
  let end = 0;
  for (const found of line.matchAll(known)) {
    if (found.index > end) words.push({ at: end, text: line.slice(end, found.index), kind: null });
    const kind = kinds.find((_, group) => found[group + 1] !== undefined) ?? null;
    words.push({ at: found.index, text: found[0], kind });
    end = found.index + found[0].length;
  }
  if (end < line.length) words.push({ at: end, text: line.slice(end), kind: null });
  return words;
}
