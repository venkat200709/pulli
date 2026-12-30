"use client";

import { Autocomplete } from "@base-ui/react/autocomplete";
import { Dialog } from "@base-ui/react/dialog";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { startTransition, useDeferredValue, useState } from "react";
import { type RunList, read } from "@/api/client";
import { usePlace } from "@/workspace/place";
import { type Command, useOffered } from "./commands";
import { useMe } from "./me";
import { pages } from "./more";
import { Queries } from "./queries";
import { useTheme } from "./theme";

type Group = { label: string; items: Command[] };
type Props = { open: boolean; onOpenChange: (open: boolean) => void };

function Search({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const theme = useTheme();
  const offered = useOffered();
  const { may, trial } = useMe();
  const member = trial === null;
  const place = usePlace();
  const [words, setWords] = useState("");
  const asked = words.trim();
  const sent = useDeferredValue(asked);
  const runs = useQuery({
    queryKey: ["runs", "palette", sent],
    queryFn: () => read<RunList>(`runs?${new URLSearchParams({ words: sent, limit: "6" })}`),
    placeholderData: (before) => before,
    enabled: may("read"),
  });

  const go = (name: string, href: string): Command => ({ name, run: () => router.push(href) });
  const groups: Group[] = [
    { label: "This page", items: offered },
    {
      label: "Go to",
      items: [
        ...(may("try") ? [go("New request", "/studio"), go("Check your own Terraform", "/check")] : []),
        ...(member ? [go("Live", "/live")] : []),
        ...(may("read") ? [go("Runs", "/runs")] : []),
        go("Controls", "/controls"),
        go("Benchmarks", "/benchmarks"),
        ...pages(member).map(({ name, href }) => go(name, href)),
        ...place.others,
        { name: theme.name, run: theme.change },
        ...place.leave,
      ],
    },
  ];
  const wanted = asked.toLowerCase().split(/\s+/);
  groups.push({
    label: asked ? "Runs that match" : "Latest runs",
    items: (runs.data?.runs ?? []).map((run) => go(`${run.request} (${run.id})`, `/runs/${run.id}`)),
  });
  const named = groups.map(({ label, items }) => ({
    label,
    items: items.filter(({ name }) => wanted.every((word) => name.toLowerCase().includes(word))),
  }));
  if (asked) {
    const search = new URLSearchParams({ words: asked });
    named.push({
      label: "Search",
      items: [
        ...(may("read") ? [go(`All runs with “${asked}”`, `/runs?${search}`)] : []),
        go(`Controls with “${asked}”`, `/controls?${search}`),
      ],
    });
  }
  const pick = (command: Command) => {
    onClose();
    startTransition(command.run);
  };
  return (
    <Autocomplete.Root
      inline
      open
      items={named.filter((group) => group.items.length)}
      mode="none"
      autoHighlight="always"
      keepHighlight
      value={words}
      onValueChange={(value, { reason }) => reason !== "item-press" && setWords(value)}
      itemToStringValue={(command: Command) => command.name}
    >
      <Autocomplete.Input
        aria-label="Search runs, controls and actions"
        placeholder="Search runs, controls and actions"
        className="block w-full border-b border-rule bg-transparent px-5 py-4 text-lead outline-none placeholder:text-muted"
      />
      <Autocomplete.List className="max-h-[56dvh] overflow-y-auto overscroll-contain py-2">
        {(group: Group) => (
          <Autocomplete.Group key={group.label} items={group.items}>
            <Autocomplete.GroupLabel className="px-5 pt-3 pb-1 text-small text-muted">
              {group.label}
            </Autocomplete.GroupLabel>
            <Autocomplete.Collection>
              {(command: Command) => (
                <Autocomplete.Item
                  key={command.name}
                  value={command}
                  onClick={() => pick(command)}
                  className="cursor-pointer truncate px-5 py-2 data-highlighted:bg-raised"
                >
                  {command.name}
                </Autocomplete.Item>
              )}
            </Autocomplete.Collection>
          </Autocomplete.Group>
        )}
      </Autocomplete.List>
    </Autocomplete.Root>
  );
}

export default function Palette({ open, onOpenChange }: Props) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-30 bg-[#24070f]/60" />
        <Dialog.Popup className="fixed inset-x-4 top-[10dvh] z-40 mx-auto max-w-xl overflow-hidden rounded border border-text bg-body text-text">
          <Dialog.Title className="sr-only">Search</Dialog.Title>
          <Queries>
            <Search onClose={() => onOpenChange(false)} />
          </Queries>
          <Dialog.Close className="w-full border-t border-rule px-5 py-3 text-left text-small text-muted">
            Close
          </Dialog.Close>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
