"use client";

import { MergeView, unifiedMergeView } from "@codemirror/merge";
import { EditorView } from "@codemirror/view";
import { useEffect, useRef } from "react";
import { readOnly } from "./editor";

const look = EditorView.theme({
  ".cm-lineNumbers": { paddingLeft: "36px" },
  ".cm-changedLine, .cm-insertedLine, .cm-inlineChangedLine": {
    backgroundColor: "var(--body-raised) !important",
  },
  ".cm-changedText, .cm-deletedText, .cm-insertedText": {
    background: "none !important",
    textDecoration: "underline",
    textDecorationColor: "var(--muted)",
    textUnderlineOffset: "4px",
  },
  ".cm-deletedChunk": {
    backgroundColor: "transparent !important",
    color: "var(--muted)",
    padding: "0 24px 0 12px",
  },
  ".cm-deletedChunk .cm-deletedLine, .cm-deletedChunk del, .cm-deletedChunk .cm-deletedText": {
    textDecoration: "line-through",
  },
  ".cm-changeGutter": { width: "3px", padding: "0" },
  ".cm-changedLineGutter": { background: "var(--text) !important" },
  ".cm-deletedLineGutter": { background: "var(--muted) !important" },
  ".cm-collapsedLines": {
    background: "var(--body) !important",
    color: "var(--text) !important",
    fontFamily: "var(--font-sans)",
    padding: "4px 24px",
  },
});

const plain = EditorView.theme({ ".cm-changedText, .cm-deletedText": { textDecoration: "none" } });

type Props = { before: string; after: string; names: [string, string]; split?: boolean };

const collapseUnchanged = { margin: 3, minSize: 6 };

export default function ChangesView({ before, after, names, split }: Props) {
  const home = useRef<HTMLDivElement>(null);
  const [first, second] = names;

  useEffect(() => {
    const parent = home.current;
    if (!parent) return;
    if (split && parent.clientWidth >= 860) {
      const sides = [before, after].map((doc, side) => ({
        doc,
        extensions: [readOnly(side ? second : first), EditorView.lineWrapping, plain, look],
      }));
      const made = new MergeView({ a: sides[0] ?? {}, b: sides[1] ?? {}, parent, collapseUnchanged });
      return () => made.destroy();
    }
    const merge = unifiedMergeView({
      original: before,
      mergeControls: false,
      collapseUnchanged,
      gutter: true,
    });
    const extensions = [readOnly(`Changes from ${first} to ${second}`), merge, look];
    const made = new EditorView({ doc: after, extensions, parent });
    return () => made.destroy();
  }, [before, after, first, second, split]);

  if (before === after)
    return <p className="px-5 py-6 sm:px-8 wide:px-14">The code is the same in both, line for line.</p>;
  return <div ref={home} />;
}
