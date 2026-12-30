import type { Recipe } from "@/api/client";
import { Section } from "./section";

export function MadeWith({ recipe, digest }: { recipe: Recipe; digest: string | null }) {
  const rows = [
    ["Pulli", recipe.pulli],
    ["Model", digest ? `${recipe.model}, ${digest.replace("sha256:", "").slice(0, 12)}` : recipe.model],
    ["Prompts", recipe.prompts],
    ["Control library", recipe.library],
    ["Search index", recipe.index],
    ["All of it together", recipe.id],
  ];
  return (
    <Section title="What made this run">
      {rows.map(([name, value]) => (
        <li key={name} className="flex justify-between gap-x-4 py-1 text-small">
          {name}
          <span className="code text-right text-[13px] text-muted">{value}</span>
        </li>
      ))}
    </Section>
  );
}
