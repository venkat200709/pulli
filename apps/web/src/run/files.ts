export type Source = { name: string; text: string };

const MAIN = "main.tf";
const NAME = "[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}";
const MARKER = new RegExp(
  `^# file: ((?:\\.\\./){0,8}(?:${NAME}/)*${NAME}\\.tf|(?:terraform|${NAME}\\.auto)\\.tfvars)[ \\t]*$`,
  "m",
);

export function filesIn(code: string, settings = ""): Source[] {
  const pieces = code.split(MARKER);
  const files = pieces[0]?.trim() ? [{ name: MAIN, text: pieces[0].trim() }] : [];
  for (let at = 1; at < pieces.length; at += 2)
    files.push({ name: pieces[at] ?? MAIN, text: pieces[at + 1]?.trim() ?? "" });
  const [first] = files;
  if (first && settings) first.text = `${settings}\n\n${first.text}`;
  return files;
}

export function freeName(taken: string[]): string {
  if (!taken.includes(MAIN)) return MAIN;
  let number = 2;
  while (taken.includes(`more_${number}.tf`)) number++;
  return `more_${number}.tf`;
}
