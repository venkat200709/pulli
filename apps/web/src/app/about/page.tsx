import type { Metadata } from "next";
import Link from "next/link";
import { Frame } from "@/components/frame";
import { Kolam } from "@/components/kolam";

export const metadata: Metadata = { title: "About" };

const drawn = Array.from({ length: 13 }, (_, at) => ({ id: String(at), state: "holds" as const }));

export default function Page() {
  const said = "One line around every dot";
  return (
    <Frame
      name="The drawing"
      strip={{ drawing: <Kolam small run="about" dots={drawn} />, text: said }}
      border={
        <>
          <div className="py-8 wide:pt-16">
            <Kolam run="about" dots={drawn} label="A closed line around thirteen dots" />
          </div>
          <h2 className="wide text-title">{said}</h2>
          <p className="mt-2 text-muted">
            Pulli draws a different one for each run, from the number of its checks and its run ID.
          </p>
        </>
      }
    >
      <div className="max-w-[72ch] space-y-5 px-5 pb-16 sm:px-8 wide:px-14">
        <h1 className="wide text-large sm:text-display">
          Pulli, <span lang="ta">புள்ளி</span>, is Tamil for dot
        </h1>
        <p className="pt-3 text-lead">
          A sikku kolam begins as a grid of dots. One line then loops around every dot and ends where it
          began. It is drawn on the doorstep, the threshold of the house.
        </p>
        <p>
          Kolam is a living art. It is drawn mostly by women, at doorsteps across Tamil Nadu, often each
          morning and with rice flour. Pulli borrows only its logic of dots and a line.
        </p>
        <p>
          Here a dot is one security check on one part of a cloud stack. A check that holds earns its piece of
          the line, and the line closes when all of them hold. A stack stands at a threshold too, between code
          and the cloud where it will run.
        </p>
        <h2 className="wide pt-6 text-title">Who made it</h2>
        <p>
          N. Venkatesan and Neethivendhan.T made Pulli as their course project on generative AI and language
          models at Chennai Institute of Technology. The code was written with Claude.
        </p>
        <p>
          The checks follow the CIS AWS Foundations Benchmark by its numbers. Pulli is not made, tested or
          endorsed by the Center for Internet Security or by Amazon Web Services.
        </p>
        <p className="pt-4">
          <Link href="/recorded" className="underline underline-offset-4">
            Look at recorded runs
          </Link>
        </p>
      </div>
    </Frame>
  );
}
