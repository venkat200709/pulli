import secrets
from html import escape
from typing import Annotated, Any
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from pulli.accounts.github import challenge

CLIENT, SECRET = "stand-in", "stand-in-only"
PEOPLE = {
    "olive": {"id": 101, "login": "olive", "name": "Olive Owner"},
    "eshan": {"id": 102, "login": "eshan", "name": "Eshan Engineer"},
    "rosa": {"id": 103, "login": "rosa", "name": "Rosa Reviewer"},
    "vik": {"id": 104, "login": "vik", "name": None},
    "sam": {"id": 105, "login": "sam", "name": "Sam Stranger"},
}


def github() -> FastAPI:
    app = FastAPI()
    codes: dict[str, dict[str, str]] = {}
    tokens: dict[str, str] = {}

    @app.get("/login/oauth/authorize")
    async def authorize(request: Request, login: str = "") -> Any:
        asked = dict(request.query_params)
        if asked["client_id"] != CLIENT or asked["code_challenge_method"] != "S256":
            raise HTTPException(400)
        if login not in PEOPLE:
            links = "".join(
                f'<li><a href="?{escape(urlencode({**asked, "login": name}))}">Continue as {name}</a></li>'
                for name in PEOPLE
            )
            return HTMLResponse(f"<title>Stand-in for GitHub</title><h1>Stand-in for GitHub</h1><ul>{links}</ul>")
        code = secrets.token_hex(10)
        codes[code] = {**asked, "login": login}
        back = urlencode({"code": code, "state": asked["state"]})
        return RedirectResponse(f"{asked['redirect_uri']}?{back}", 302)

    @app.post("/login/oauth/access_token")
    async def token(request: Request) -> dict[str, str]:
        said = {name: values[0] for name, values in parse_qs((await request.body()).decode()).items()}
        kept = codes.pop(said.get("code", ""), None)
        fits = (
            kept
            and (said["client_id"], said["client_secret"]) == (CLIENT, SECRET)
            and said["redirect_uri"] == kept["redirect_uri"]
            and challenge(said["code_verifier"]) == kept["code_challenge"]
        )
        if not kept or not fits:
            return {"error": "bad_verification_code"}
        given = secrets.token_hex(20)
        tokens[given] = kept["login"]
        return {"access_token": given, "scope": "", "token_type": "bearer"}

    @app.get("/user")
    async def user(authorization: Annotated[str, Header()]) -> dict[str, Any]:
        login = tokens.get(authorization.removeprefix("Bearer "))
        if login is None:
            raise HTTPException(401)
        return PEOPLE[login]

    @app.get("/users/{login}")
    async def named(login: str) -> dict[str, Any]:
        found = PEOPLE.get(login.lower())
        if found is None:
            raise HTTPException(404)
        return found

    return app
