import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from pulli.models.base import Finished, ModelInfo, ModelUnavailable, Prompt, PromptTooLong

OPTIONS: dict[str, int | float] = {"max_tokens": 3072, "temperature": 0.2, "seed": 7}


def closed(schema: Any) -> Any:
    if isinstance(schema, list):
        return [closed(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    inner = {name: closed(value) for name, value in schema.items()}
    return {**inner, "additionalProperties": False} if schema.get("type") == "object" else inner


class OpenAICompatible:
    def __init__(self, url: str, model: str, key: str) -> None:
        self.url = url
        self.model = model
        self._key = key

    async def info(self) -> ModelInfo:
        return ModelInfo(name=self.model, digest=None, options=OPTIONS)

    def body(self, prompt: Prompt, options: dict[str, int | float]) -> dict[str, Any]:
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
        started, text, stopped, usage = time.monotonic(), "", None, {}
        body = {**self.body(prompt, OPTIONS), "stream": True, "stream_options": {"include_usage": True}}
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            async with (
                httpx.AsyncClient(base_url=self.url, timeout=httpx.Timeout(10, read=120), headers=headers) as client,
                client.stream("POST", "/chat/completions", json=body) as response,
            ):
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
