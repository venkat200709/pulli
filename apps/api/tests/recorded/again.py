import asyncio
import json
import sys
import threading
import time
from collections.abc import AsyncIterator
from dataclasses import replace

from pulli import events as ev
from pulli.assembly import tools
from pulli.journal import MemoryJournal
from pulli.models.base import Finished, Prompt
from pulli.models.ollama import OPTIONS, Ollama
from pulli.pipeline import Pipeline, Tools
from pulli.settings import Settings
from tests.recorded.ollama import ANSWERS, Recorded, key_of, serve

LOGS = "A private bucket for app logs, deleted after 90 days"
WEAK = "A private bucket for build files, deleted after 30 days"
REQUESTS = (
    LOGS,
    WEAK,
    "Photos anyone can open",
    "A bucket for customer invoices that keeps old versions and that nobody outside the account can read",
    "Storage in Mumbai for patient scans, and a second bucket for the reports written about them",
    "Keep our scanned contracts in Frankfurt. Old versions must stay, and nothing is ever deleted",
    "A private bucket for app logs, a web server, and a Postgres database for orders",
    "hello, how are you?",
)
BY_HAND = "A weak draft in place of the model answer, so that a repair round runs. The repair answer is recorded."


class Weakened(Ollama):
    async def stream(self, prompt: Prompt) -> AsyncIterator[str | Finished]:
        if prompt.name == "generate" and WEAK in prompt.user:
            self._keep_the_weak_draft(prompt)
        async for piece in super().stream(prompt):
            yield piece

    def _keep_the_weak_draft(self, prompt: Prompt) -> None:
        asked = {"model": self.model, "system": prompt.system, "prompt": prompt.user, "options": OPTIONS}
        draft = (ANSWERS.parent / "weak_draft.tf").read_text()
        answer = {"model": self.model, "digest": "", "prompt": prompt.user, "response": f"```hcl\n{draft}```"}
        counts = {"done_reason": "stop", "prompt_eval_count": 0, "eval_count": 0, "total_duration": 0}
        text = json.dumps({"written_by_hand": BY_HAND, **answer, **counts}, indent=2)
        (ANSWERS / f"{key_of(asked)}.json").write_text(text + "\n")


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
    given = replace(tools(settings), model=Weakened(f"http://127.0.0.1:{server.server_port}", settings.model))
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
    for path in ANSWERS.glob("*.json"):
        if path.name not in Recorded.used:
            path.unlink()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
