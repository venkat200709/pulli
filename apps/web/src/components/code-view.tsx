"use client";

import { RangeSetBuilder, StateEffect, StateField } from "@codemirror/state";
import {
  Decoration,
  type DecorationSet,
  EditorView,
  GutterMarker,
  gutter,
  WidgetType,
} from "@codemirror/view";
import { useEffect, useRef } from "react";
import type { LineMark } from "@/run/marks";
import { readOnly } from "./editor";

type Marks = {
  marks: LineMark[];
  changed: Set<number>;
  chosen: Set<number>;
  current: string | null;
  onChoose: (dot: string) => void;
};

const setMarks = StateEffect.define<Marks>();
const none: Marks = { marks: [], changed: new Set(), chosen: new Set(), current: null, onChoose: () => {} };
const marksField = StateField.define<Marks>({
  create: () => none,
  update: (value, change) => change.effects.find((effect) => effect.is(setMarks))?.value ?? value,
});

const look = EditorView.theme({
  ".cm-dots": { width: "36px" },
  ".cm-dots .cm-gutterElement": {
    display: "flex",
    alignItems: "center",
    justifyContent: "flex-end",
    paddingRight: "8px",
  },
  ".cm-changed": { backgroundColor: "var(--body-raised)" },
  ".cm-chosen": { boxShadow: "inset 3px 0 0 var(--text)", backgroundColor: "var(--body-raised)" },
  ".cm-note": {
    fontFamily: "var(--font-sans)",
    fontStretch: "88%",
    color: "var(--holds)",
    paddingLeft: "24px",
  },
});

class Dot extends GutterMarker {
  constructor(readonly mark: LineMark) {
    super();
  }
  override eq(other: Dot) {
    return JSON.stringify(other.mark) === JSON.stringify(this.mark);
  }
  override toDOM(view: EditorView) {
    const dot = document.createElement("span");
    dot.title = this.mark.title;
    dot.dataset.state = this.mark.state;
    const holds = this.mark.state === "holds";
    dot.style.cssText = `width:${holds ? 9 : 12}px;height:${holds ? 9 : 12}px;border-radius:50%;cursor:pointer;${
      holds ? "background:var(--holds)" : "border:2px solid var(--open)"
    }`;
    dot.addEventListener("click", () => {
      const { onChoose, current } = view.state.field(marksField);
      const { dots } = this.mark;
      const following = dots[(dots.indexOf(current ?? "") + 1) % dots.length];
      if (following) onChoose(following);
    });
    return dot;
  }
}

class Note extends WidgetType {
  constructor(readonly text: string) {
    super();
  }
  override eq(other: Note) {
    return other.text === this.text;
  }
  override toDOM() {
    const note = document.createElement("span");
    note.className = "cm-note";
    note.textContent = this.text;
    return note;
  }
}

const dotGutter = gutter({
  class: "cm-dots",
  markers(view) {
    const builder = new RangeSetBuilder<GutterMarker>();
    const { marks } = view.state.field(marksField);
    for (const mark of [...marks].sort((one, other) => one.line - other.line))
      if (mark.line <= view.state.doc.lines) {
        const { from } = view.state.doc.line(mark.line);
        builder.add(from, from, new Dot(mark));
      }
    return builder.finish();
  },
  lineMarkerChange: (update) =>
    update.transactions.some((change) => change.effects.some((effect) => effect.is(setMarks))),
});

const decorations = EditorView.decorations.compute([marksField, "doc"], (state): DecorationSet => {
  const { marks, changed, chosen } = state.field(marksField);
  const builder = new RangeSetBuilder<Decoration>();
  for (let number = 1; number <= state.doc.lines; number++) {
    const line = state.doc.line(number);
    const kind = chosen.has(number) ? "cm-chosen" : changed.has(number) ? "cm-changed" : null;
    if (kind) builder.add(line.from, line.from, Decoration.line({ class: kind }));
    const note = marks.find((mark) => mark.line === number)?.note;
    if (note) builder.add(line.to, line.to, Decoration.widget({ widget: new Note(note), side: 1 }));
  }
  return builder.finish();
});

type Props = { code: string; label: string } & Marks;

export default function CodeView({ code, label, marks, changed, chosen, current, onChoose }: Props) {
  const home = useRef<HTMLDivElement>(null);
  const editor = useRef<EditorView>(null);

  useEffect(() => {
    if (!home.current) return;
    const extensions = [marksField, dotGutter, readOnly("main.tf"), decorations, look];
    const made = new EditorView({ extensions, parent: home.current });
    editor.current = made;
    return () => made.destroy();
  }, []);

  useEffect(() => {
    const view = editor.current;
    if (!view) return;
    const before = view.state.doc.toString();
    if (before === code) return;
    const grows = before && code.startsWith(before);
    view.dispatch({
      changes: grows
        ? { from: before.length, insert: code.slice(before.length) }
        : { from: 0, to: before.length, insert: code },
    });
  }, [code]);

  useEffect(() => {
    editor.current?.contentDOM.setAttribute("aria-label", label);
  }, [label]);

  useEffect(() => {
    editor.current?.dispatch({ effects: setMarks.of({ marks, changed, chosen, current, onChoose }) });
  }, [marks, changed, chosen, current, onChoose]);

  useEffect(() => {
    const view = editor.current;
    const first = Math.min(...chosen);
    if (!view || !Number.isFinite(first) || first > view.state.doc.lines) return;
    const line = view.lineBlockAt(view.state.doc.line(first).from);
    const top = view.documentTop + line.top;
    const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";
    if (top < 120 || top > innerHeight - 80) scrollBy({ top: top - innerHeight / 2, behavior });
  }, [chosen]);

  return <div ref={home} />;
}
