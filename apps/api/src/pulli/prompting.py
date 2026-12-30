import hashlib
import json
import re
from collections.abc import Awaitable, Callable, Sequence
from importlib.resources import files
from typing import Any

from opentelemetry import trace

from pulli import measures
from pulli.events import ModelUse
from pulli.models.base import Finished, Model, Prompt

FENCE = re.compile(r"^```[a-z]*[ \t]*\n(.*?)(?:^```|\Z)", re.DOTALL | re.MULTILINE)


def prompt(name: str, user: str, answer: dict[str, Any] | None = None) -> Prompt:
    system = files("pulli.prompts").joinpath(f"{name}.md").read_text().strip()
    version = hashlib.sha256((system + json.dumps(answer, sort_keys=True)).encode()).hexdigest()[:12]
    return Prompt(name=name, version=version, system=system, user=user, answer=answer)


def quoted(text: str) -> str:
    return text.replace("<", "‹").replace(">", "›")


def code_in(text: str) -> str:
    found = FENCE.findall(text)
    return ("\n".join(found) if found else text).strip() + "\n"


class CodeStream:
    def __init__(self) -> None:
        self._text = ""
        self._sent = 0

    def take(self, piece: str) -> str:
        self._text += piece
        start = self._text.lstrip()
        if not start or (start[0] == "`" and "\n" not in start):
            return ""
        visible = code_in(self._text) if "```" in self._text else self._text
        visible = visible.rstrip("`\n ")
        fresh = visible[self._sent :]
        self._sent = max(self._sent, len(visible))
        return fresh


def total(used: Sequence[ModelUse]) -> ModelUse:
    return used[0].model_copy(
        update={
            "prompt_tokens": sum(item.prompt_tokens for item in used),
            "output_tokens": sum(item.output_tokens for item in used),
            "seconds": round(sum(item.seconds for item in used), 2),
        }
    )


async def unused(model: Model) -> ModelUse:
    info = await model.info()
    return ModelUse(
        model=info.name,
        digest=info.digest,
        prompt="none",
        options=info.options,
        prompt_tokens=0,
        output_tokens=0,
        seconds=0,
    )


async def ask(
    model: Model, given: Prompt, show: Callable[[str], Awaitable[None]] | None = None
) -> tuple[Finished, ModelUse]:
    info = await model.info()
    current = trace.get_current_span()
    async for piece in model.stream(given):
        if isinstance(piece, Finished):
            use = ModelUse(
                model=info.name,
                digest=info.digest,
                prompt=f"{given.name}@{given.version}",
                options=info.options,
                prompt_tokens=piece.prompt_tokens,
                output_tokens=piece.output_tokens,
                seconds=piece.seconds,
            )
            measures.tokens.add(piece.prompt_tokens, {"kind": "prompt", "model": info.name})
            measures.tokens.add(piece.output_tokens, {"kind": "answer", "model": info.name})
            current.set_attributes(
                {
                    "gen_ai.request.model": info.name,
                    "gen_ai.usage.input_tokens": piece.prompt_tokens,
                    "gen_ai.usage.output_tokens": piece.output_tokens,
                }
            )
            return piece, use
        if show:
            await show(piece)
    raise RuntimeError("the model ended without a result")
