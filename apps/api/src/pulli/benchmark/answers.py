import hashlib
import json
from collections.abc import AsyncIterator, Iterable
from pathlib import Path
from typing import Any

from pulli.models import ollama, openai
from pulli.models.base import Finished, ModelInfo, ModelUnavailable, Prompt, PromptTooLong

CHARACTERS_PER_TOKEN = 3.4
READS, WRITES = 35.0, 5.0
WROTE = {"understand": 130, "plain": 650, "told": 900}


def question_id(body: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]


def expected_seconds(prompt: Prompt) -> float:
    given = (len(prompt.system) + len(prompt.user)) / CHARACTERS_PER_TOKEN
    written = WROTE.get(prompt.name, given * 0.7)
    return round(given / READS + written / WRITES, 1)


def read_lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


class NotAnswered(Exception):
    pass


class Answers:
    def __init__(self, batches: Path) -> None:
        self.batches = batches
        self.known: dict[str, dict[str, Any]] = {}
        self.asked: set[str] = set()
        self.open: dict[str, dict[str, Any]] = {}
        for batch in sorted(batches.iterdir()):
            self.asked |= {item["id"] for item in read_lines(batch / "questions.jsonl")}
            self.known |= {item["id"]: item for item in read_lines(batch / "answers.jsonl")}

    def ask(self, prompt: Prompt, body: dict[str, Any]) -> dict[str, Any] | None:
        name = question_id(body)
        if name in self.known:
            return self.known[name]
        if name not in self.asked:
            self.open[name] = {"id": name, "expected_seconds": expected_seconds(prompt), "body": body}
        return None

    def write_batch(self, name: str) -> int:
        if self.open:
            home = self.batches / name
            home.mkdir()
            lines = [json.dumps(self.open[key], sort_keys=True) + "\n" for key in sorted(self.open)]
            (home / "questions.jsonl").write_text("".join(lines))
        return len(self.open)


class AnsweredModel:
    def __init__(
        self, answers: Answers, model: str, seed: int, extra: Iterable[tuple[str, Any]] = (), hosted: bool = False
    ) -> None:
        self.answers = answers
        self.hosted = hosted
        self.options = {**(openai.OPTIONS if hosted else ollama.OPTIONS), "seed": seed}
        self.host = openai.OpenAICompatible("", model, "") if hosted else ollama.Ollama("", model)
        self.extra = dict(extra)
        self.used: list[str] = []

    def body(self, prompt: Prompt) -> dict[str, Any]:
        return {**self.host.body(prompt, self.options), **self.extra}

    def prepare(self, prompt: Prompt) -> None:
        self.answers.ask(prompt, self.body(prompt))

    async def info(self) -> ModelInfo:
        known = (item["digest"] for item in self.answers.known.values() if item["model"] == self.host.model)
        digest = None if self.hosted else next(known, None)
        return ModelInfo(name=self.host.model, digest=digest, options=self.options)

    async def stream(self, prompt: Prompt) -> AsyncIterator[str | Finished]:
        said = self.answers.ask(prompt, self.body(prompt))
        if said is None:
            raise NotAnswered
        self.used.append(said["id"])
        if "refused" in said:
            raise PromptTooLong(said["refused"])
        if not said["response"] and not said.get("eval_count"):
            raise ModelUnavailable("The model returned an empty answer")
        yield said["response"]
        yield Finished(
            text=said["response"],
            cut_off=said["done_reason"] == "length",
            prompt_tokens=said.get("prompt_eval_count", 0),
            output_tokens=said.get("eval_count", 0),
            seconds=said["seconds"],
        )
