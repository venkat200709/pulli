import type { ReactNode } from "react";
import { primary } from "./button";
import { Frame } from "./frame";
import { Kolam } from "./kolam";
import { Notice } from "./notice";

const problems: Record<string, [string, ReactNode]> = {
  "not-invited": [
    "Your GitHub account is in no workspace here",
    "Ask an Owner to add your GitHub name on the Workspace page. Then sign in again.",
  ],
  "no-owner": [
    "This Pulli has no Owner yet",
    <>
      If it is yours, add the line{" "}
      <code className="code text-[14px] break-words">PULLI_OWNERS=your-github-name</code> to the file{" "}
      <code className="code text-[14px]">.env</code>, with the name of the account you just used. Run{" "}
      <code className="code text-[14px]">docker compose up --detach</code> and sign in again.
    </>,
  ],
  "no-workspace": [
    "You are in no workspace any more",
    "Ask an Owner to add your GitHub name on the Workspace page. Then sign in again.",
  ],
  refused: ["GitHub did not confirm who you are", "Try again, and press Authorize on GitHub's page."],
  old: ["This sign-in was started too long ago, or in another browser", "Start again from here."],
  down: ["GitHub is not answering", "Nothing is wrong with your account. Try again in a few minutes."],
  busy: ["That were many sign-ins from one address", "Wait a minute, then try again."],
};

const example = ["one", "two", "three", "four"].map((id) => ({ id, state: "holds" as const }));

export function SignIn({ then, problem }: { then: string; problem: string | null }) {
  const [title, step] = problems[problem ?? ""] ?? [];
  const text = "Every check that holds earns its piece of the line";
  return (
    <Frame
      note=""
      name="What Pulli does"
      strip={{ drawing: <Kolam small run="start" dots={example} />, text }}
      border={
        <>
          <div className="py-8 wide:pt-16">
            <Kolam run="start" dots={example} label="A closed line around four dots" />
          </div>
          <h2 className="wide text-title">{text}</h2>
          <p className="mt-2 text-muted">
            Pulli writes AWS Terraform from a plain request, checks it against the CIS benchmark and repairs
            what is open. When every check holds, the line closes.
          </p>
        </>
      }
    >
      <div className="max-w-xl px-5 pb-16 sm:px-8 wide:px-14 wide:pt-16">
        <h1 className="wide text-large sm:text-display">Sign in</h1>
        <p className="mt-3 mb-8 text-muted">
          Pulli asks GitHub who you are, and nothing else. It cannot see your repositories or your e-mail
          address.
        </p>
        {title && (
          <div role="alert" className="mb-8">
            <Notice title={title}>{step}</Notice>
          </div>
        )}
        <a href={`/api/sign-in?${new URLSearchParams({ then })}`} className={primary}>
          Continue with GitHub
        </a>
        <p className="mt-8 text-small text-muted">
          Something does not answer? The{" "}
          <a href="/status" className="underline underline-offset-4">
            status page
          </a>{" "}
          is open to everybody.
        </p>
      </div>
    </Frame>
  );
}
