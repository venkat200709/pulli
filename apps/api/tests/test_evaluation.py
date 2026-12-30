import threading
from collections.abc import Iterator
from typing import Any

import pytest
import yaml

from pulli import events as ev
from pulli.benchmark.cases import Case
from pulli.benchmark.judge import Judge
from pulli.library import Library
from pulli.local import MemoryJournal
from pulli.models.ollama import Ollama
from pulli.pipeline import Pipeline, Tools
from pulli.sandbox import DockerSandbox
from pulli.seal import Kolam
from pulli.settings import Settings
from pulli.stages.retrieve import Index
from tests.conftest import ROOT
from tests.recorded.ollama import serve

SET = yaml.safe_load((ROOT / "apps/api/tests/evaluation.yaml").read_text())
FOUND_FIRST = 0.9
FOUND_IN_THREE = 0.95


@pytest.fixture(scope="module")
def recorded() -> Iterator[Ollama]:
    server = serve(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Ollama(f"http://127.0.0.1:{server.server_port}", Settings(_env_file=None).model)
    server.shutdown()


def test_a_search_still_finds_the_right_control(index: Index, library: Library) -> None:
    places = {}
    for item in SET["searches"]:
        found = [match.control for match in index.search(item["query"], item["kind"], library.default_benchmark)]
        places[item["query"]] = found.index(item["finds"]) + 1
    first = sum(place == 1 for place in places.values()) / len(places)
    near = sum(place <= 3 for place in places.values()) / len(places)
    assert first >= FOUND_FIRST and near >= FOUND_IN_THREE, places


@pytest.mark.sandbox
@pytest.mark.parametrize("given", SET["requests"], ids=lambda item: item["id"])
async def test_a_request_still_becomes_what_was_asked_for(
    docker: DockerSandbox, library: Library, index: Index, kolam: Kolam, recorded: Ollama, given: dict[str, Any]
) -> None:
    region, journal = Settings(_env_file=None).default_region, MemoryJournal("run-1")
    tools = Tools(model=recorded, sandbox=docker, library=library, index=index, kolam=kolam, default_region=region)
    await journal.append(ev.RunCreated(request=given["request"], benchmark=library.default_benchmark))
    state = await Pipeline(tools, journal).run()
    assert bool(state.question) is given.get("asks", False)
    if state.question:
        await journal.append(ev.IntentAnswered(question=state.question.id, choice="private"))
        state = await Pipeline(tools, journal).run()
    assert state.failed is None and bool(state.outside) is given.get("outside", False)
    if state.outside:
        return
    case = Case(id=given["id"], service="", request=given["request"], needs=given["needs"])
    verdict = await Judge(docker, library, region).judge(case, state.standing.code or "")
    assert verdict.passed, verdict
