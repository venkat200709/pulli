import base64
import hashlib
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from pulli.shapes import Frozen

TIMEOUT = httpx.Timeout(10)


class GitHubDown(Exception):
    pass


class NotSignedIn(Exception):
    pass


class Profile(Frozen):
    id: int
    login: str
    name: str | None = None


def challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def _profile(said: Any) -> Profile:
    try:
        return Profile(id=int(said["id"]), login=str(said["login"])[:100], name=(said.get("name") or None))
    except (KeyError, TypeError, ValueError) as error:
        raise GitHubDown("GitHub answered in a form that Pulli does not know") from error


class GitHub:
    def __init__(
        self, site: str, api: str, client: str, secret: str, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.site, self.api, self.client, self.secret = site.rstrip("/"), api.rstrip("/"), client, secret
        self.transport = transport

    def door(self, back: str, state: str, verifier: str) -> str:
        asked = {
            "client_id": self.client,
            "redirect_uri": back,
            "state": state,
            "code_challenge": challenge(verifier),
            "code_challenge_method": "S256",
        }
        return f"{self.site}/login/oauth/authorize?{urlencode(asked)}"

    async def _ask(self, method: str, url: str, token: str = "", **given: Any) -> httpx.Response:
        headers = {"Accept": "application/json", "User-Agent": "pulli"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, transport=self.transport) as client:
                return await client.request(method, url, headers=headers, **given)
        except httpx.HTTPError as error:
            raise GitHubDown("GitHub did not answer") from error

    async def _read(self, response: httpx.Response) -> Any:
        if response.status_code != 200:
            raise GitHubDown(f"GitHub answered with status {response.status_code}")
        try:
            return response.json()
        except ValueError as error:
            raise GitHubDown("GitHub answered in a form that Pulli does not know") from error

    async def signed_in(self, code: str, back: str, verifier: str) -> Profile:
        given = {
            "client_id": self.client,
            "client_secret": self.secret,
            "code": code,
            "redirect_uri": back,
            "code_verifier": verifier,
        }
        said = await self._read(await self._ask("POST", f"{self.site}/login/oauth/access_token", data=given))
        token = said.get("access_token") if isinstance(said, dict) else None
        if not token:
            raise NotSignedIn
        return _profile(await self._read(await self._ask("GET", f"{self.api}/user", str(token))))

    async def named(self, login: str, token: str = "") -> Profile | None:
        response = await self._ask("GET", f"{self.api}/users/{quote(login, safe='')}", token)
        return None if response.status_code == 404 else _profile(await self._read(response))
