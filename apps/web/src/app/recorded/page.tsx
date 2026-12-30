import type { Metadata } from "next";
import { readRecorded } from "@/api/server";
import { Frame } from "@/components/frame";
import { Kolam } from "@/components/kolam";
import { RecordedRuns } from "@/components/recorded";

export const metadata: Metadata = { title: "Recorded runs" };

export default async function Page() {
  const runs = await readRecorded();
  const checks = runs.reduce((sum, run) => sum + run.states.length, 0);
  const said = `${runs.length} real ${runs.length === 1 ? "run" : "runs"}, ${checks} checks`;
  const [first] = runs;
  return (
    <Frame
      name="About these runs"
      strip={{ text: said }}
      border={
        <>
          {first && (
            <div className="py-6 wide:pt-16">
              <Kolam
                run={first.id}
                dots={first.states.map((state, at) => ({ id: String(at), state }))}
                label={`The line of the first run, ${first.request}`}
              />
            </div>
          )}
          <h2 className="wide text-title">{said}</h2>
          <p className="mt-2 text-muted">
            Pulli keeps every step of a run. These were made with the free model that comes with it, and
            nothing in them was changed afterwards. Open one to read its code, its evidence and its map, or to
            play it again.
          </p>
        </>
      }
    >
      <div className="px-5 pb-16 sm:px-8 wide:px-14">
        <h1 className="wide mb-8 text-large sm:text-display">Recorded runs</h1>
        <RecordedRuns runs={runs} />
      </div>
    </Frame>
  );
}
