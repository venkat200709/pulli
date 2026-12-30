import json
from collections.abc import Callable
from functools import partial
from typing import Any

import httpx
import pytest

from pulli.models import openai
from pulli.models.base import Finished, ModelBusy, ModelUnavailable, Prompt
from pulli.models.openai import OpenAICompatible

QUESTION = Prompt(name="generate", version="1", system="You write Terraform", user="A bucket", answer=None)
CHUNKS = [
    {"choices": [{"delta": {"content": "resource"}}]},
    {"choices": [{"delta": {}, "finish_reason": "stop"}]},
    {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 1}},
]
STREAM = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in CHUNKS) + "data: [DONE]\n\n"
Host = Callable[[list[httpx.Response]], tuple[list[dict[str, Any]], list[float]]]


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> Host:
    def answering(answers: list[httpx.Response]) -> tuple[list[dict[str, Any]], list[float]]:
        asked: list[dict[str, Any]] = []
        slept: list[float] = []

        def answer(request: httpx.Request) -> httpx.Response:
            asked.append(json.loads(request.content))
            return answers.pop(0)

        async def sleep(seconds: float) -> None:
            slept.append(seconds)

        client = partial(httpx.AsyncClient, transport=httpx.MockTransport(answer))
        monkeypatch.setattr(openai.httpx, "AsyncClient", client)
        monkeypatch.setattr(openai.asyncio, "sleep", sleep)
        return asked, slept

    return answering


def busy(seconds: str) -> httpx.Response:
    return httpx.Response(429, headers={"retry-after": seconds})


async def say(effort: str = "") -> list[str | Finished]:
    return [piece async for piece in OpenAICompatible("http://host", "a", "key", effort).stream(QUESTION)]


async def test_a_busy_host_is_asked_again_after_the_time_it_names(host: Host) -> None:
    asked, slept = host([busy("12"), busy("soon"), httpx.Response(200, text=STREAM)])
    first, last = await say()
    assert (first, slept, len(asked)) == ("resource", [12.0, 10.0], 3)
    assert isinstance(last, Finished) and (last.prompt_tokens, last.output_tokens) == (7, 1)


async def test_a_host_that_is_full_for_hours_is_not_waited_for(host: Host) -> None:
    _, slept = host([busy("7200")])
    with pytest.raises(ModelBusy, match="no more work"):
        await say()
    assert slept == []


async def test_any_other_refusal_is_told_at_once(host: Host) -> None:
    _, slept = host([httpx.Response(401, text="who are you")])
    with pytest.raises(ModelUnavailable, match="The model host said 401"):
        await say()
    assert slept == []


async def test_the_effort_is_sent_and_belongs_to_the_recipe(host: Host) -> None:
    asked, _ = host([httpx.Response(200, text=STREAM), httpx.Response(200, text=STREAM)])
    await say("low")
    await say()
    assert [body.get("reasoning_effort") for body in asked] == ["low", None]
    info = await OpenAICompatible("http://host", "a", "key", "low").info()
    assert info.options == openai.options("low") != openai.options("")
