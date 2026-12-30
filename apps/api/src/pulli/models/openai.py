import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from pulli.models.base import Finished, ModelBusy, ModelInfo, ModelUnavailable, Prompt, PromptTooLong
from pulli.shapes import Options

OPTIONS: Options = {"max_tokens": 3072, "temperature": 0.2, "seed": 7}
PATIENCE = 120.0
BUSY = {429, 503}


def closed(schema: Any) -> Any:
    if isinstance(schema, list):
        return [closed(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    inner = {name: closed(value) for name, value in schema.items()}
    return {**inner, "additionalProperties": False} if schema.get("type") == "object" else inner


def options(effort: str) -> Options:
    return {**OPTIONS, "reasoning_effort": effort} if effort else OPTIONS


def _seconds(wait: str) -> float:
    try:
        return min(max(float(wait), 1.0), 86_400.0)
    except ValueError:
        return 10.0


class OpenAICompatible:
    def __init__(self, url: str, model: str, key: str, effort: str = "") -> None:
        self.url = url
        self.model = model
        self._key = key
        self.options = options(effort)

    async def info(self) -> ModelInfo:
        return ModelInfo(name=self.model, digest=None, options=self.options)

    def body(self, prompt: Prompt, options: Options) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": prompt.system}, {"role": "user", "content": prompt.user}],
            **options,
        }
        if prompt.answer:
            schema = {"name": prompt.name, "schema": closed(prompt.answer), "strict": True}
            body["response_format"] = {"type": "json_schema", "json_schema": schema}
        return body

    async def stream(self, prompt: Prompt) -> AsyncIterator[str | Finished]:
        until = time.monotonic() + PATIENCE
        while True:
            try:
                async for piece in self._answer(prompt):
                    yield piece
                return
            except ModelBusy as busy:
                if time.monotonic() + busy.seconds > until:
                    raise
                await asyncio.sleep(busy.seconds)

    async def _answer(self, prompt: Prompt) -> AsyncIterator[str | Finished]:
        started, text, stopped, usage = time.monotonic(), "", None, {}
        body = {**self.body(prompt, self.options), "stream": True, "stream_options": {"include_usage": True}}
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            async with (
                httpx.AsyncClient(base_url=self.url, timeout=httpx.Timeout(10, read=120), headers=headers) as client,
                client.stream("POST", "/chat/completions", json=body) as response,
            ):
                if response.status_code in BUSY:
                    raise ModelBusy(_seconds(response.headers.get("retry-after", "")))
                if response.is_error:
                    said = (await response.aread()).decode(errors="replace")[:300]
                    too_long = response.status_code == 400 and "context" in said.lower()
                    raise (
                        PromptTooLong(said)
                        if too_long
                        else ModelUnavailable(f"The model host said {response.status_code}")
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:") or line.endswith("[DONE]"):
                        continue
                    event = json.loads(line.removeprefix("data:"))
                    usage = event.get("usage") or usage
                    for choice in event.get("choices", [])[:1]:
                        stopped = choice.get("finish_reason") or stopped
                        if piece := (choice.get("delta") or {}).get("content"):
                            text += piece
                            yield piece
        except httpx.HTTPError as error:
            raise ModelUnavailable("The model host stopped answering") from error
        if stopped is None:
            raise ModelUnavailable("The model host closed the connection before it finished")
        yield Finished(
            text=text,
            cut_off=stopped == "length",
            prompt_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            seconds=round(time.monotonic() - started, 2),
        )
