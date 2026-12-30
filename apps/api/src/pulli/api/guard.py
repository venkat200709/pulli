import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse

MAX_BYTES = 64_000
MAX_CODE_BYTES = 400_000
CODE = "/api/runs/check"
MAX_TOLD_BYTES = 1_000_000
TOLD = "/api/github/"
LOOPBACK = ("localhost", "127.0.0.1", "::1")
CHANGES = {"POST", "PUT", "PATCH", "DELETE"}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}

Next = Callable[[Request], Awaitable[Response]]


class Limit:
    def __init__(self, per_minute: int, remembered: int = 10_000) -> None:
        self.per_minute = per_minute
        self.remembered = remembered
        self._left: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def allows(self, who: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        left, seen = self._left.pop(who, (float(self.per_minute), now))
        left = min(self.per_minute, left + (now - seen) * self.per_minute / 60)
        allowed = left >= 1
        self._left[who] = (left - allowed, now)
        while len(self._left) > self.remembered:
            self._left.popitem(last=False)
        return allowed


def refused(status: int, message: str, next_step: str) -> JSONResponse:
    return JSONResponse({"message": message, "next_step": next_step}, status)


def _from_another_site(request: Request) -> bool:
    if (fetched := request.headers.get("sec-fetch-site")) and fetched not in {"same-origin", "none"}:
        return True
    origin = request.headers.get("origin")
    hosts = {request.headers.get("host"), request.headers.get("x-forwarded-host")}
    return origin is not None and urlsplit(origin).netloc not in hosts


def known_host(host: str, public: str) -> bool:
    name = urlsplit(f"//{host}").hostname or ""
    return name in {*LOOPBACK, public} or "." not in name


async def guard(request: Request, call_next: Next) -> Response:
    asked = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    if not known_host(asked, request.app.state.services.settings.public_host):
        return refused(421, "Pulli does not answer under this name", "Open it at the address you were given.")
    if request.method in CHANGES:
        size = request.headers.get("content-length")
        if size is None or not size.isdigit():
            return refused(411, "The request did not say how large it is", "Send it again from the Studio.")
        most = MAX_CODE_BYTES if request.url.path == CODE else MAX_BYTES
        most = MAX_TOLD_BYTES if request.url.path.startswith(TOLD) else most
        if int(size) > most:
            return refused(413, f"This is larger than {most // 1000} KB", "Shorten it and send it again.")
        if int(size) and not request.headers.get("content-type", "").startswith("application/json"):
            return refused(415, "Only JSON is accepted", "Send it again from the Studio.")
        if _from_another_site(request):
            return refused(403, "This request came from another site", "Open Pulli and send it from there.")
    response = await call_next(request)
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)
    return response
