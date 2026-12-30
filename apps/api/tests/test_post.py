import base64
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from pulli.gate.comment import MARK
from pulli.gate.post import BOT, answer
from pulli.gate.result import GateResult
from pulli.library import Library
from pulli.seal import Kolam
from tests.test_gate import check, result_of

HEAD = "c" * 40


class FakeGitHub:
    def __init__(self) -> None:
        self.comments: list[dict[str, Any]] = []
        self.pictures: dict[str, str] = {}
        self.branch = False
        self.head = HEAD
        self.refuses: set[str] = set()
        self.files = [{"filename": "main.tf"}]
        self.asked: list[tuple[str, str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/shop/infra/")
        self.asked.append((request.method, path))
        assert request.headers["authorization"] == "Bearer token"
        given = json.loads(request.content) if request.content else {}
        if any(path.startswith(name) and request.method != "GET" for name in self.refuses):
            return httpx.Response(403, json={"message": "Resource not accessible by integration"})
        match request.method, path.split("/")[0]:
            case "GET", "pulls" if path == "pulls/7/files":
                return httpx.Response(200, json=self.files)
            case "GET", "pulls":
                assert request.url.params["head"] == "stranger:fix"
                return httpx.Response(200, json=[{"number": 7, "head": {"sha": self.head}}])
            case "GET", "git":
                return httpx.Response(200 if self.branch else 404, json={})
            case "POST", "git":
                self.branch = self.branch or path == "git/refs"
                return httpx.Response(201, json={"sha": "1"})
            case "PUT", "contents":
                assert given["branch"] == "pulli-seals"
                self.pictures[path.removeprefix("contents/")] = base64.b64decode(given["content"]).decode()
                return httpx.Response(201, json={})
            case "GET", "issues":
                return httpx.Response(200, json=self.comments)
            case "POST", "issues":
                self.comments.append({"id": len(self.comments) + 1, "user": {"login": BOT}, "body": given["body"]})
                return httpx.Response(201, json={"html_url": "https://github.com/new"})
            case "PATCH", "issues":
                next(item for item in self.comments if str(item["id"]) == path.split("/")[-1])["body"] = given["body"]
                return httpx.Response(200, json={"html_url": "https://github.com/old"})
        return httpx.Response(500)


def event(conclusion: str = "failure", kind: str = "pull_request") -> dict[str, Any]:
    run = {
        "event": kind,
        "conclusion": conclusion,
        "head_sha": HEAD,
        "head_branch": "main" if kind == "push" else "fix",
        "head_repository": {"owner": {"login": "stranger"}},
        "html_url": "https://github.com/shop/infra/actions/runs/1",
    }
    return {"workflow_run": run, "repository": {"default_branch": "main"}}


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeGitHub:
    monkeypatch.setenv("GITHUB_REPOSITORY", "shop/infra")
    monkeypatch.setenv("GITHUB_TOKEN", "token")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    for name in ("GITHUB_SERVER_URL", "GITHUB_API_URL"):
        monkeypatch.delenv(name, raising=False)
    return FakeGitHub()


OPEN = result_of(check("aws_s3_bucket.logs"), check("aws_s3_bucket.more", "holds"))
SHUT = result_of(check("aws_s3_bucket.logs", "holds"))


@pytest.fixture
def say(library: Library, kolam: Kolam, github: FakeGitHub, tmp_path: Path) -> Any:
    async def say(result: GateResult | str | None, told: dict[str, Any] | None = None) -> str:
        path = tmp_path / "gate.json"
        path.unlink(missing_ok=True)
        if result is not None:
            path.write_text(result if isinstance(result, str) else result.model_dump_json())
        return await answer(library, kolam, tmp_path, told or event(), httpx.MockTransport(github))

    return say


async def test_a_blocked_pull_request_gets_one_comment_that_changes(github: FakeGitHub, say: Any) -> None:
    await say(OPEN)
    (first,) = github.comments
    assert first["body"].startswith(MARK) and "1 of 2 checks is open" in first["body"]
    assert "https://github.com/shop/infra/raw/pulli-seals/abcd-2345.svg" in first["body"]
    assert "1 of 2 checks hold" in first["body"]
    assert github.pictures["abcd-2345.svg"].startswith("<svg")
    await say(SHUT, event("success"))
    assert len(github.comments) == 1 and "Ready to merge" in github.comments[0]["body"]


async def test_a_pull_request_that_changes_its_own_check_cannot_hide_it(github: FakeGitHub, say: Any) -> None:
    github.files = [
        {"filename": "x.yml", "previous_filename": ".github/workflows/pulli.yml"},
        {"filename": ".pulli.yaml"},
    ]
    await say(SHUT, event("success"))
    said = github.comments[0]["body"]
    assert "changes `.github`" in said and "changes `.pulli.yaml`" in said


async def test_a_stranger_with_the_same_mark_is_not_overwritten(github: FakeGitHub, say: Any) -> None:
    github.comments.append({"id": 1, "user": {"login": "stranger"}, "body": f"{MARK}{{}} -->"})
    await say(OPEN)
    assert len(github.comments) == 2 and github.comments[0]["body"] == f"{MARK}{{}} -->"


async def test_without_the_right_to_keep_pictures_the_comment_still_comes(github: FakeGitHub, say: Any) -> None:
    github.refuses.add("git")
    await say(OPEN)
    assert "<img" not in github.comments[0]["body"] and "1 of 2" in github.comments[0]["body"]


async def test_an_older_commit_gets_no_answer(github: FakeGitHub, say: Any, tmp_path: Path) -> None:
    github.head = "d" * 40
    assert "nothing to answer" in await say(OPEN)
    assert github.comments == [] and not (tmp_path / "output").exists()


async def test_a_push_to_the_main_branch_only_names_its_commit(github: FakeGitHub, say: Any, tmp_path: Path) -> None:
    await say(OPEN, event(kind="push"))
    assert github.asked == []
    assert (tmp_path / "output").read_text() == f"ref=refs/heads/main\ncommit={HEAD}\n"


async def test_a_pull_request_without_terraform_is_left_in_peace(github: FakeGitHub, say: Any) -> None:
    nothing = GateResult(benchmark="cis-aws-7.1.0")
    await say(nothing, event("success"))
    assert github.comments == []
    await say(OPEN)
    await say(nothing, event("success"))
    assert "Nothing to check" in github.comments[0]["body"]


def changed(**more: Any) -> str:
    told = json.loads(OPEN.model_dump_json())
    told["stacks"][0]["verdict"] |= more
    return json.dumps(told)


@pytest.mark.parametrize(
    "told",
    [
        None,
        "[" * 100_000,
        "{}",
        changed(run="../../evil"),
        changed(name=["x"]),
        json.dumps({**json.loads(OPEN.model_dump_json()), "benchmark": "mine"}),
        OPEN.model_dump_json().replace("s3-require-tls", "made-up"),
    ],
)
async def test_a_result_that_was_tampered_with_is_not_repeated(github: FakeGitHub, say: Any, told: str | None) -> None:
    await say(told)
    assert "Not checked" in github.comments[0]["body"] and github.pictures == {}


async def test_a_result_that_disagrees_with_its_job_is_not_believed(github: FakeGitHub, say: Any) -> None:
    await say(SHUT, event("failure"))
    assert "Ready to merge" not in github.comments[0]["body"]
