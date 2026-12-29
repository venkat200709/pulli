type Props<T extends string> = {
  label: string;
  options: Record<T, string>;
  chosen: T;
  onChoose: (option: T) => void;
};

export function Choices<T extends string>({ label, options, chosen, onChoose }: Props<T>) {
  return (
    <fieldset className="flex w-fit flex-wrap rounded border border-rule text-small">
      <legend className="sr-only">{label}</legend>
      {(Object.entries(options) as [T, string][]).map(([option, name]) => (
        <button
          key={option}
          type="button"
          aria-pressed={option === chosen}
          onClick={() => onChoose(option)}
          className="px-3.5 py-1.5 text-muted transition-colors duration-150 hover:text-text aria-pressed:bg-raised aria-pressed:font-semibold aria-pressed:text-text"
        >
          {name}
        </button>
      ))}
    </fieldset>
  );
}
