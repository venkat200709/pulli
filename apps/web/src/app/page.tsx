import { redirect } from "next/navigation";
import { readLibrary, readMe, readRecorded, readRecording, readResults } from "@/api/server";
import { Landing } from "@/components/landing";
import { filmOf } from "@/run/film";

export default async function Page() {
  const [me, library, recordings, results] = await Promise.all([
    readMe(),
    readLibrary(),
    readRecorded(),
    readResults(),
  ]);
  const chosen = recordings[0];
  const film = chosen && filmOf(chosen.id, (await readRecording(chosen.id)) ?? []);
  if (!film || !library) redirect("/studio");
  return (
    <Landing
      film={film}
      recordings={recordings}
      result={results?.find(({ model }) => model === film.model) ?? results?.[0]}
      library={library}
      me={me}
      source={process.env.PULLI_SOURCE_URL || undefined}
    />
  );
}
