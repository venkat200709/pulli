import gzip
import json
import math
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from difflib import SequenceMatcher
from functools import cached_property
from itertools import pairwise
from pathlib import Path
from typing import Any

SAME = {
    "alarm": "metric alarm",
    "balancer": "lb",
    "cdn": "cloudfront distribution",
    "cloudwatch": "cloudwatch",
    "container": "ecs",
    "containers": "ecs",
    "cron": "scheduler schedule",
    "database": "db",
    "databases": "db",
    "elasticache": "elasticache",
    "eventbridge": "cloudwatch event",
    "function": "lambda function",
    "functions": "lambda function",
    "hostname": "dns hostname",
    "kubernetes": "eks cluster",
    "loadbalancer": "lb",
    "log": "logging log",
    "logs": "logging log",
    "nosql": "dynamodb table",
    "postgres": "db instance",
    "queue": "sqs queue",
    "queues": "sqs queue",
    "redis": "elasticache",
    "registry": "ecr repository",
    "rds": "db instance",
    "secret": "secretsmanager secret",
    "secrets": "secretsmanager secret",
    "server": "instance",
    "servers": "instance",
    "topic": "sns topic",
    "topics": "sns topic",
}
WEAK = {
    *("allow", "arn", "association", "attachment", "aws", "config", "configuration", "enable", "enabled", "id"),
    *("identifier", "name", "resource", "type"),
}
EVERYDAY = {
    *("account", "app", "backup", "batch", "billing", "config", "connect", "customer", "db", "default", "detective"),
    *("directory", "egress", "elastic", "flow", "glue", "inspector", "instance", "internet", "invoicing", "key"),
    *("launch", "load", "location", "main", "network", "notifications", "organizations", "pipes", "placement"),
    *("proxy", "route", "schemas", "security", "service", "shield", "signer", "snapshot", "spot", "subnet"),
    *("transfer", "volume", "vpc"),
}
WEAKLY = 0.25
ENDINGS = (("ies", "y"), ("sses", "ss"), ("ing", ""), ("ed", ""), ("s", ""))
NEAR = 0.87
SHORTEST_NEAR = 6


def _stem(word: str) -> str:
    for ending, instead in ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 3 and not word.endswith("ss"):
            left = word.removesuffix(ending) + instead
            doubled = ending in ("ing", "ed") and left[-1] == left[-2] and left[-1] not in "aeiouls"
            return left[:-1] if doubled else _stem(left)
    return word.removesuffix("e") if len(word) > 4 else word


def said_in(request: str) -> set[str]:
    words = [word for word in re.findall(r"[a-z0-9]+", request.lower()) if word != "v2"]
    joined = [f"{one}{two}" for one, two in pairwise(words)]
    known = [part for word in (*words, *joined) for part in SAME.get(word, word).split()]
    return {_stem(word) for word in (*known, *words)}


def heard(word: str, said: set[str]) -> float:
    if word in said:
        return 1
    if len(word) < SHORTEST_NEAR:
        return 0
    close = (item for item in said if item[0] == word[0] and abs(len(item) - len(word)) < 3)
    return NEAR if any(SequenceMatcher(None, item, word).ratio() > NEAR for item in close) else 0


def _words(name: str) -> list[str]:
    return [_stem(word.removesuffix("v2")) for word in re.split(r"[._]", name.removeprefix("aws_")) if word]


def distinctive(name: str) -> list[str]:
    weak = {_stem(word) for word in WEAK}
    return [word for word in _words(name) if word not in weak] or _words(name)


def unsaid(name: str, text: str) -> set[str]:
    said = said_in(text)
    return {word for word in distinctive(name) if not heard(word, said)}


OFTEN_LEFT_OUT = {
    _stem(word)
    for word in (
        *("application", "cluster", "delivery", "distribution", "function", "group", "repository", "request", "s3"),
        *("stream", "table", "topic"),
    )
}


class _Ranking:
    def __init__(self, names: Iterable[str]) -> None:
        self.words = {name: _words(name) for name in names}
        counted = Counter(word for words in self.words.values() for word in set(words))
        weak = {_stem(word) for word in WEAK}
        self.weight = {
            word: math.log(1 + len(self.words) / many) * (WEAKLY if word in weak else 1)
            for word, many in counted.items()
        }

    def of(self, request: str) -> dict[str, tuple[float, float]]:
        said = said_in(request)
        clear = {word: heard(word, said) for word in self.weight}
        found: dict[str, tuple[float, float]] = {}
        for name, words in self.words.items():
            got = sum(self.weight[word] * clear[word] for word in words)
            if got:
                share = got / sum(self.weight[word] for word in words)
                found[name] = (share, share * math.sqrt(got))
        return found


class Provider:
    def __init__(self, place: Path) -> None:
        self.place = place

    @cached_property
    def _kept(self) -> dict[str, Any]:
        return json.loads(gzip.decompress(self.place.read_bytes()))

    @property
    def version(self) -> str:
        return self._kept["version"]

    @property
    def kinds(self) -> dict[str, dict[str, Any]]:
        return self._kept["kinds"]

    @cached_property
    def _ranked(self) -> _Ranking:
        return _Ranking(self.kinds)

    def named_in(self, request: str, share: float = 0) -> list[str]:
        found = {name: scores for name, scores in self._ranked.of(request).items() if scores[0] >= share}
        return sorted(found, key=lambda name: (-found[name][1], name))

    def top(self, kind: str) -> dict[str, str]:
        shape = self.kinds.get(kind, {})
        return {name: item.removeprefix("!") if isinstance(item, str) else "block" for name, item in shape.items()}

    def old(self, kind: str) -> dict[str, str]:
        return self._kept["old"].get(kind, {})

    @cached_property
    def services(self) -> set[str]:
        return {kind.split("_")[1] for kind in self.kinds} - EVERYDAY

    def settings_in(self, kind: str, request: str, share: float = 0) -> list[str]:
        found = {name: scores for name, scores in _Ranking(self.top(kind)).of(request).items() if scores[0] >= share}
        return sorted(found, key=lambda name: (-found[name][1], name))

    def sketch(self, kind: str, request: str, only: str | None = None) -> str:
        shape = self.kinds[kind]
        lines = self._lines({only: shape[only]} if only else shape, said_in(request), "" if only else "  ")
        return "\n".join(lines if only else [f'resource "{kind}" "NAME" {{', *lines, "}"])

    def _lines(self, shape: dict[str, Any], said: set[str], space: str) -> Iterator[str]:
        others: list[str] = []
        for name, item in shape.items():
            needed = item.startswith("!") if isinstance(item, str) else item[0]
            named = any(word in said for word in _words(name))
            if not needed and not named and len(shape) > 12:
                others.append(name)
            elif isinstance(item, str):
                yield f"{space}{name} = {item.removeprefix('!')}{' (needed)' if needed else ''}"
            elif len(space) > 8:
                others.append(name)
            else:
                yield f"{space}{name} {{{' (needed)' if needed else ''}"
                yield from self._lines(item[1], said, f"{space}  ")
                yield f"{space}}}"
        if others:
            yield f"{space}(it may also set {', '.join(others[:20])})"
