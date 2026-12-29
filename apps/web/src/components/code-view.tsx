"use client";

import { HighlightStyle, StreamLanguage, syntaxHighlighting } from "@codemirror/language";
import { type Extension, RangeSetBuilder, StateEffect, StateField } from "@codemirror/state";
import {
  Decoration,
  type DecorationSet,
  EditorView,
  GutterMarker,
  gutter,
  lineNumbers,
  WidgetType,
} from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { useEffect, useRef } from "react";
import type { LineMark } from "@/run/marks";

type Marks = {
  marks: LineMark[];
  changed: Set<number>;
  chosen: Set<number>;
  onChoose: (dot: string) => void;
};

const setMarks = StateEffect.define<Marks>();
const none: Marks = { marks: [], changed: new Set(), chosen: new Set(), onChoose: () => {} };
const marksField = StateField.define<Marks>({
  create: () => none,
  update: (value, change) => change.effects.find((effect) => effect.is(setMarks))?.value ?? value,
});

const hcl = StreamLanguage.define<{ block: boolean }>({
  startState: () => ({ block: false }),
  token(stream, state) {
    if (state.block) {
      if (stream.skipTo("*/")) {
        stream.match("*/");
        state.block = false;
      } else stream.skipToEnd();
      return "comment";
    }
    if (stream.eatSpace()) return null;
    if (stream.match("/*")) {
      state.block = true;
      return "comment";
    }
    if (stream.match(/^(#|\/\/).*/)) return "comment";
    if (stream.match(/^"(?:[^"\\]|\\.)*"?/)) return "string";
    if (stream.match(/^\d+(\.\d+)?\b/)) return "number";
    if (stream.match(/^(true|false|null)\b/)) return "atom";
    if (stream.match(/^(resource|data|locals|variable|output|provider|terraform|module)\b/)) return "keyword";
    if (stream.match(/^[A-Za-z_][\w-]*/)) return "variableName";
    stream.next();
    return null;
  },
});

const colours = HighlightStyle.define([
  { tag: tags.keyword, color: "var(--code-word)" },
  { tag: tags.string, color: "var(--code-string)" },
  { tag: [tags.number, tags.atom], color: "var(--code-value)" },
  { tag: tags.comment, color: "var(--muted)" },
]);

const look = EditorView.theme({
  "&": { backgroundColor: "transparent", color: "var(--text)", fontSize: "15px" },
  "&.cm-focused": { outline: "2px solid var(--text)", outlineOffset: "-2px" },
  ".cm-scroller": { fontFamily: "var(--font-mono)", fontStretch: "87%", lineHeight: "25px" },
  ".cm-content": { padding: "24px 0" },
  ".cm-line": { padding: "0 24px 0 12px" },
  ".cm-gutters": { backgroundColor: "var(--body-deep)", color: "var(--muted)", border: "none" },
  ".cm-lineNumbers .cm-gutterElement": { padding: "0 4px 0 0", minWidth: "36px" },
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
      const first = this.mark.dots[0];
      if (first) view.state.field(marksField).onChoose(first);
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

export default function CodeView({ code, label, marks, changed, chosen, onChoose }: Props) {
  const home = useRef<HTMLDivElement>(null);
  const editor = useRef<EditorView>(null);

  useEffect(() => {
    const extensions: Extension[] = [
      EditorView.cspNonce.of(document.querySelector<HTMLScriptElement>("script[nonce]")?.nonce ?? ""),
      EditorView.editable.of(false),
      EditorView.contentAttributes.of({
        tabindex: "0",
        role: "textbox",
        "aria-readonly": "true",
        "aria-multiline": "true",
      }),
      marksField,
      dotGutter,
      lineNumbers(),
      hcl,
      syntaxHighlighting(colours),
      decorations,
      look,
    ];
    if (!home.current) return;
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
    editor.current?.dispatch({ effects: setMarks.of({ marks, changed, chosen, onChoose }) });
  }, [marks, changed, chosen, onChoose]);

  useEffect(() => {
    const view = editor.current;
    const first = Math.min(...chosen);
    if (!view || !Number.isFinite(first) || first > view.state.doc.lines) return;
    const line = view.lineBlockAt(view.state.doc.line(first).from);
    const top = view.documentTop + line.top;
    if (top < 120 || top > innerHeight - 80) scrollBy({ top: top - innerHeight / 2, behavior: "smooth" });
  }, [chosen]);

  return <div ref={home} />;
}
