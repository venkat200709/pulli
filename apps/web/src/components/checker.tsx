"use client";

import { Tabs } from "@base-ui/react/tabs";
import { type DragEvent, useRef, useState } from "react";
import { type Library, type Refusal, Refused, send } from "@/api/client";
import { freeName, type Source } from "@/run/files";
import { Button } from "./button";
import { Frame } from "./frame";
import { useGo, useMe } from "./me";
import { Notice } from "./notice";
import { Trial } from "./trial";

const promises = [
  [
    "Read first, run later",
    "Pulli refuses code that could run programs, reach the internet or switch a check off. It names the line.",
  ],
  [
    "Secrets are masked",
    "Passwords and keys in the code are masked before anything is stored. The model never sees them.",
  ],
  [
    "No account, no cost",
    "Terraform plans the stack in a sealed container without a network. Nothing is created on AWS.",
  ],
  [
    "Your stack keeps its job",
    "Pulli notes what the stack does today. A repair that takes any of it away is rejected.",
  ],
  [
    "What it cannot read",
    "Modules, .tfvars files, .tf.json files and a second AWS provider. Give every variable a default.",
  ],
];

type Props = { library: Library; given: Source[]; benchmark: string | null };

export function Checker({ library, given, benchmark: before }: Props) {
  const go = useGo();
  const { trial } = useMe();
  const [files, setFiles] = useState<Source[]>(given.length ? given : [{ name: "main.tf", text: "" }]);
  const [shown, setShown] = useState(files[0]?.name ?? "");
  const [benchmark, setBenchmark] = useState(before ?? library.default_benchmark);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [sending, setSending] = useState(false);
  const [over, setOver] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const filled = files.filter((file) => file.text.trim());

  const add = async (list: FileList) => {
    const found = [...list];
    const wrong = found.filter((file) => !file.name.endsWith(".tf"));
    const read = await Promise.all(
      found
        .filter((file) => file.name.endsWith(".tf"))
        .map(async (file) => ({ name: file.name, text: await file.text() })),
    );
    setRefusal(
      wrong.length
        ? {
            message: `${wrong.map((file) => file.name).join(", ")} was left out`,
            next_step: "Pulli reads Terraform files that end in .tf.",
          }
        : null,
    );
    if (!read.length) return;
    const names = new Set(read.map((file) => file.name));
    setFiles([...filled.filter((file) => !names.has(file.name)), ...read]);
    setShown(read[0]?.name ?? "");
  };
  const drop = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    add(event.dataTransfer.files);
  };
  const addEmpty = () => {
    const name = freeName(files.map((file) => file.name));
    setFiles([...files, { name, text: "" }]);
    setShown(name);
  };
  const showExample = () => {
    setFiles([{ name: "main.tf", text: library.example }]);
    setShown("main.tf");
    setRefusal(null);
  };
  const remove = (name: string) => {
    const rest = files.filter((file) => file.name !== name);
    setFiles(rest);
    setShown(rest[0]?.name ?? "");
  };
  const start = async (repair: boolean) => {
    setSending(true);
    setRefusal(null);
    try {
      go(`/runs/${await send("runs/check", { files: filled, benchmark, repair })}`);
    } catch (error) {
      if (!(error instanceof Refused)) throw error;
      setRefusal(error.refusal);
      setSending(false);
    }
  };
  const idle = sending || !filled.length || trial?.left === 0;

  return (
    <Frame
      name="What happens to your code"
      strip={{ text: "What happens to your code" }}
      border={
        <>
          <h2 className="wide pt-6 pb-4 text-title wide:pt-16">What happens to your code</h2>
          <dl>
            {promises.map(([title, text]) => (
              <div key={title} className="border-t border-rule py-3">
                <dt className="font-semibold">{title}</dt>
                <dd className="text-small text-muted">{text}</dd>
              </div>
            ))}
          </dl>
        </>
      }
    >
      <div className="flex grow flex-col pb-10">
        <div className="px-5 sm:px-8 wide:px-14">
          <h1 className="wide text-large sm:text-display">Check your own Terraform</h1>
          <p className="mt-2 max-w-[56ch] text-muted">
            Paste the code of one stack, or drop its .tf files here. A check takes under a minute. A repair
            asks the model for up to three rounds.
          </p>
          <Trial />
          <div aria-live="polite" className="mt-6 empty:hidden">
            {refusal && <Notice title={refusal.message}>{refusal.next_step}</Notice>}
          </div>
        </div>
        <Tabs.Root
          value={shown}
          onValueChange={setShown}
          className={`mt-6 flex grow flex-col ${over ? "outline-2 -outline-offset-4 outline-dashed" : ""}`}
          onDragOver={(event) => {
            event.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={drop}
        >
          <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3 px-5 pb-4 text-small sm:px-8 wide:px-14">
            <Tabs.List aria-label="Files" className="flex flex-wrap gap-x-6 gap-y-2">
              {files.map((file) => (
                <Tabs.Tab
                  key={file.name}
                  value={file.name}
                  className="code border-b-3 border-transparent pb-1.5 text-muted data-[active]:border-text data-[active]:text-text"
                >
                  {file.name}
                </Tabs.Tab>
              ))}
            </Tabs.List>
            <div className="flex flex-wrap gap-5">
              {files.length > 1 && (
                <button type="button" onClick={() => remove(shown)} className="underline underline-offset-4">
                  Remove {shown}
                </button>
              )}
              {filled.length ? (
                <button type="button" onClick={addEmpty} className="underline underline-offset-4">
                  Add an empty file
                </button>
              ) : (
                <button type="button" onClick={showExample} className="underline underline-offset-4">
                  Try an example
                </button>
              )}
              <button
                type="button"
                onClick={() => picker.current?.click()}
                className="underline underline-offset-4"
              >
                Choose files
              </button>
              <input
                ref={picker}
                type="file"
                accept=".tf"
                multiple
                hidden
                aria-label="Terraform files"
                onChange={(event) => {
                  if (event.target.files) add(event.target.files);
                  event.target.value = "";
                }}
              />
            </div>
          </div>
          {files.map((file) => (
            <Tabs.Panel
              key={file.name}
              value={file.name}
              tabIndex={-1}
              className="flex grow flex-col bg-deep"
            >
              <textarea
                aria-label={`Code of ${file.name}`}
                value={file.text}
                onChange={(event) =>
                  setFiles(
                    files.map((item) => (item === file ? { ...item, text: event.target.value } : item)),
                  )
                }
                spellCheck={false}
                autoCapitalize="off"
                autoComplete="off"
                wrap="off"
                placeholder={'resource "aws_s3_bucket" "logs" {'}
                className="code min-h-[46dvh] w-full grow resize-none bg-transparent px-5 py-5 text-[15px] leading-[25px] -outline-offset-2 placeholder:text-muted sm:px-8 wide:px-14"
              />
            </Tabs.Panel>
          ))}
        </Tabs.Root>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-4 px-5 pt-6 sm:px-8 wide:px-14">
          <Button onClick={() => start(true)} disabled={idle}>
            {sending ? "Starting" : "Check and repair"}
          </Button>
          <Button look="quiet" onClick={() => start(false)} disabled={idle}>
            Only check
          </Button>
          <label className="flex flex-wrap items-center gap-2 text-small text-muted">
            Checked against
            <select
              value={benchmark}
              onChange={(event) => setBenchmark(event.target.value)}
              className="rounded border border-rule bg-body px-2 py-1.5 text-text"
            >
              {Object.entries(library.benchmarks).map(([id, item]) => (
                <option key={id} value={id}>
                  {item.title}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
    </Frame>
  );
}
