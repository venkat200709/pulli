from urllib.parse import urlsplit

import httpx

from pulli.live.events import StackChecked
from pulli.live.rows import StackRow
from pulli.live.sources import plain

NAMED = 3


def _names(said: StackChecked) -> str:
    titles = {dot.id: f"{dot.title} on {dot.resource}" for dot in said.dots}
    found = [titles.get(name, name) for name in said.opened]
    more = len(found) - NAMED
    return "; ".join(found[:NAMED]) + (f"; and {more} more" if more > 0 else "")


def opened(said: StackChecked, before_valid: bool) -> bool:
    return bool(said.opened) or (said.judged is None and before_valid)


def notice(row: StackRow, said: StackChecked, site: str) -> dict[str, object]:
    link = f"{site.rstrip('/')}/live/{row.id}"
    name = plain(row.name, 120)
    what = f"no longer holds: {_names(said)}" if said.judged else "Terraform no longer accepts the code"
    because = "; ".join(said.because)
    return {
        "text": f"The line of “{name}” is open. {what[0].upper()}{what[1:]}. {because}. {link}",
        "stack": row.id,
        "name": name,
        "opened": list(said.opened),
        "because": list(said.because),
        "link": link,
    }


def host_of(url: str) -> str:
    return urlsplit(url).hostname or "the webhook"


async def send(url: str, body: dict[str, object], transport: httpx.AsyncBaseTransport | None = None) -> None:
    async with httpx.AsyncClient(timeout=10, follow_redirects=False, transport=transport) as client:
        (await client.post(url, json=body)).raise_for_status()
