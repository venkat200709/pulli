import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from pulli.models.base import Finished, ModelInfo, ModelUnavailable, Prompt, PromptTooLong
from pulli.shapes import Options

OPTIONS: Options = {"num_ctx": 8192, "num_predict": 3072, "temperature": 0.2, "seed": 7}


class Ollama:
    def __init__(self, url: str, model: str) -> None:
        self.url = url
        self.model = model

    def body(self, prompt: Prompt, options: Options) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "system": prompt.system,
            "prompt": prompt.user,
            "truncate": False,
            "options": options,
        }
        return {**body, "format": prompt.answer} if prompt.answer else body

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, timeout=httpx.Timeout(10, read=600), trust_env=False)

    async def info(self) -> ModelInfo:
        try:
            async with self._client() as client:
                models = (await client.get("/api/tags")).raise_for_status().json()["models"]
        except httpx.HTTPError as error:
            raise ModelUnavailable("Ollama is not answering") from error
        digest = next((item["digest"] for item in models if item["name"] == self.model), None)
        if digest is None:
            raise ModelUnavailable(f"The model {self.model} is not downloaded yet")
        return ModelInfo(name=self.model, digest=digest, options=OPTIONS)

    async def stream(self, prompt: Prompt) -> AsyncIterator[str | Finished]:
        body = self.body(prompt, OPTIONS)
        started, text = time.monotonic(), ""
        try:
            async with self._client() as client, client.stream("POST", "/api/generate", json=body) as response:
                if response.is_error:
                    said = json.loads(await response.aread()).get("error", "")
                    raise PromptTooLong(said) if response.status_code == 400 else ModelUnavailable(said)
                async for line in response.aiter_lines():
                    event = json.loads(line)
                    if "error" in event:
                        raise ModelUnavailable(event["error"])
                    text += event["response"]
                    if event["response"]:
                        yield event["response"]
                    if event["done"]:
                        yield Finished(
                            text=text,
                            cut_off=event["done_reason"] == "length",
                            prompt_tokens=event.get("prompt_eval_count", 0),
                            output_tokens=event.get("eval_count", 0),
                            seconds=round(time.monotonic() - started, 2),
                        )
                        return
        except httpx.HTTPError as error:
            raise ModelUnavailable("Ollama stopped answering") from error
        raise ModelUnavailable("Ollama closed the connection before it finished")
