import json
import re

from pulli.live.sources import Item, plain
from pulli.models.base import Model, PromptTooLong
from pulli.prompting import ask, prompt, quoted

ANSWER = {
    "type": "object",
    "properties": {"sentence": {"type": "string", "maxLength": 240}},
    "required": ["sentence"],
    "additionalProperties": False,
}
MOST = 240
JUDGES = re.compile(
    r"\b(critical|severe|severity|serious|urgent|urgently|immediately|high[- ]risk|low[- ]risk|dangerous"
    r"|you are|you should|you must|your)\b",
    re.IGNORECASE,
)
LEADS_AWAY = re.compile(r"https?:|www\.|[`<>{}\[\]*#|]|\w@\w", re.IGNORECASE)


def usable(text: str) -> str | None:
    said = plain(text, MOST + 1)
    one = len(re.findall(r"[.!?](?:\s|$)", said)) <= 1
    if not 20 <= len(said) <= MOST or not one or JUDGES.search(said) or LEADS_AWAY.search(said):
        return None
    return said if said.endswith(".") else f"{said}."


async def summarise(model: Model, item: Item, kinds: tuple[str, ...]) -> tuple[str, str] | None:
    lines = [line for line in item.text.splitlines() if not kinds or any(kind in line for kind in kinds)]
    notice = quoted("\n".join(lines or item.text.splitlines())[:3000])
    asked = prompt("signal", f"<notice>\n{quoted(item.title)}\n\n{notice}\n</notice>", ANSWER)
    try:
        said, use = await ask(model, asked)
        sentence = usable(str(json.loads(said.text)["sentence"]))
    except (PromptTooLong, ValueError, KeyError, TypeError):
        return None
    return (sentence, use.model) if sentence else None
