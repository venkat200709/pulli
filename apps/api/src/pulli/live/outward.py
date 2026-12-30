import asyncio
import socket
from ipaddress import IPv4Address, IPv6Address, IPv6Network, ip_address
from urllib.parse import urlsplit

import httpx

TRANSLATED = IPv6Network("64:ff9b::/96")
MOST_LETTERS = 500


class NotAllowed(Exception):
    pass


class NotDelivered(Exception):
    pass


def host_of(url: str) -> str:
    return urlsplit(url).hostname or "the webhook"


def readable(url: str, inside: bool) -> str:
    try:
        parts = urlsplit(url.strip())
        host, _ = parts.hostname, parts.port
    except ValueError as error:
        raise NotAllowed("This is not an address") from error
    if not host or len(url) > MOST_LETTERS or any(letter.isspace() for letter in url.strip()):
        raise NotAllowed("This is not an address")
    if parts.username or parts.password:
        raise NotAllowed("An address with a password in it is not kept")
    if parts.scheme != "https" and not (inside and parts.scheme == "http"):
        raise NotAllowed("The address has to start with https://")
    return url.strip()


def public(address: IPv4Address | IPv6Address) -> bool:
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:
            return public(address.ipv4_mapped)
        if address in TRANSLATED or address.sixtofour or address.teredo:
            return False
    return address.is_global and not address.is_multicast


async def _public_address(host: str, port: int) -> str:
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise NotDelivered(f"{host} has no address") from error
    addresses = [ip_address(str(item[4][0]).split("%")[0]) for item in found]
    if not addresses or not all(public(item) for item in addresses):
        raise NotAllowed(f"{host} is not a public address")
    return str(addresses[0])


async def send(
    url: str, body: dict[str, object], inside: bool, transport: httpx.AsyncBaseTransport | None = None
) -> None:
    parts = urlsplit(readable(url, inside))
    given: dict[str, object] = {}
    headers = {"User-Agent": "pulli"}
    target = httpx.URL(url)
    if not inside:
        host = parts.hostname or ""
        target = target.copy_with(host=await _public_address(host, parts.port or 443))
        headers["Host"] = parts.netloc
        given = {"sni_hostname": host}
    try:
        async with httpx.AsyncClient(
            timeout=10, follow_redirects=False, transport=transport, trust_env=inside
        ) as client:
            response = await client.post(target, json=body, headers=headers, extensions=given)
    except httpx.HTTPError as error:
        raise NotDelivered(f"{parts.hostname} did not answer") from error
    if response.status_code >= 300:
        raise NotDelivered(f"{parts.hostname} answered with status {response.status_code}")
