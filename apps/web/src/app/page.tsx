import { builds, readHealth, readLibrary } from "@/api/server";
import { Composer } from "@/components/composer";

export default async function Page() {
  await builds();
  const [library, health] = await Promise.all([readLibrary(), readHealth().catch(() => null)]);
  if (!library) throw new Error("The control library is missing");
  return <Composer library={library} health={health} />;
}
