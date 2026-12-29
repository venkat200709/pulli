import asyncio
import sys
import threading
import time
from dataclasses import replace

from pulli import events as ev
from pulli.assembly import tools
from pulli.intake import File, named, take_in
from pulli.models.ollama import Ollama
from pulli.pipeline import Pipeline, Tools
from pulli.settings import Settings
from tests.journal import MemoryJournal
from tests.recorded.ollama import ANSWERS, Recorded, serve

LOGS = "A private bucket for app logs, deleted after 90 days"
REQUESTS = (
    LOGS,
    "Photos anyone can open",
    "A bucket for customer invoices that keeps old versions and that nobody outside the account can read",
    "Storage in Mumbai for patient scans, and a second bucket for the reports written about them",
    "Keep our scanned contracts in Frankfurt. Old versions must stay, and nothing is ever deleted",
    "A private bucket for press photos, encrypted with AES256",
    "A public web server and a Postgres database for orders",
    "A public web server that keeps customer uploads in a private bucket",
    "Record every API call in this account and keep the records for a year",
    "A private bucket for app logs, and a Lambda function that reads them",
    "hello, how are you?",
)


async def run(given: Tools, first: ev.RunCreated) -> MemoryJournal:
    started, journal = time.monotonic(), MemoryJournal("run-1")
    await journal.append(first)
    state = await Pipeline(given, journal).run()
    if state.question:
        await journal.append(ev.IntentAnswered(question=state.question.id, choice="private"))
        state = await Pipeline(given, journal).run()
    rounds = [f"{len(item.judged.open_dots)} open" if item.judged else "not valid" for item in state.rounds]
    said = state.outcome or (state.failed.message if state.failed else "outside")
    print(f"{time.monotonic() - started:5.0f} s  {said}  {', '.join(rounds)}  {first.request}", flush=True)
    return journal


async def main(upstream: str) -> None:
    server = serve(0, upstream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings = Settings()
    given = replace(tools(settings), model=Ollama(f"http://127.0.0.1:{server.server_port}", settings.model))
    benchmark = given.library.default_benchmark
    for request in REQUESTS:
        journal = await run(given, ev.RunCreated(request=request, benchmark=benchmark))
        if request == LOGS:
            read = next(item.payload for item in await journal.events() if item.payload.type == "intent.read")
            changed = read.intent.model_copy(
                update={
                    "resources": tuple(
                        item.model_copy(update={"expires_after_days": 30}) for item in read.intent.resources
                    )
                }
            )
            await run(given, ev.RunCreated(request=request, benchmark=benchmark, intent=changed))
    example = take_in([File(name="main.tf", text=given.library.example)], repair=True)
    await run(given, ev.RunCreated(request=named(example), benchmark=benchmark, given=example))
    for path in ANSWERS.glob("*.json"):
        if path.name not in Recorded.used:
            path.unlink()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
