import asyncio
from collections.abc import Sequence
from typing import Any

from pulli.live.watchroom import Command, Note, silent
from pulli.sandbox import SandboxUnavailable
from tests.fakes import FakeSandbox

POLICY = {"name": "policy", "before": "{}", "after": '{"Principal": "*"}'}


class FakeRoom:
    def __init__(self) -> None:
        self.open: set[str] = set()
        self.told: list[str] = []
        self.errors: list[dict[str, str]] = []
        self.without: str | None = None
        self.weaker = False
        self.breaks: Command | None = None
        self.looks = 0
        self._code = ""
        self._public = self._news = False

    async def begin(self, watch: str) -> str:
        self.open.add(watch)
        return "AWS Emulator test"

    async def alive(self, watch: str) -> bool:
        return watch in self.open

    async def end(self, watch: str) -> None:
        self.open.discard(watch)

    async def sweep(self, keep: Sequence[str]) -> None:
        self.open &= set(keep)

    async def tell(self, watch: str, command: Command, given: dict[str, Any], note: Note = silent) -> dict[str, Any]:
        if watch not in self.open:
            raise SandboxUnavailable("The watch stopped before it finished")
        self.told.append(command)
        await asyncio.sleep(0)
        if command == self.breaks:
            return {"ok": False, "failed_stage": command, "error": "The emulator said no", "problems": []}
        if command == "make_public":
            self._public = self._news = True
            return {"ok": True}
        if command == "look":
            self.looks += 1
            news, self._news = self._news, False
            if not (self._public and news):
                return {"ok": True, "changed": self._public, "news": news}
            drift = [{"resource": "aws_s3_bucket_policy.logs", "how": "changed", "settings": [POLICY]}]
            return {"ok": True, "changed": True, "news": True, "drift": drift, **self._found()}
        self._code = given["files"]["main.tf"] if given else self._code
        self._public = self._news = False
        await note({"parts": 4})
        await note({"part": "aws_s3_bucket.logs", "seconds": 1})
        return {"ok": True, "errors": self.errors, **self._found()}

    def _found(self) -> dict[str, Any]:
        code = self._code.replace("TLS", "TLS PUBLIC") if self._public else self._code
        if self.without:
            code = code.replace(self.without, "")
        sandbox = FakeSandbox()
        findings = sandbox._findings(code)
        if self.weaker:
            for item in findings["opa"]:
                item["result"] = "fail" if item["check"] == "pulli.s3_encryption" else item["result"]
        return {"plan": sandbox._validate(code, {"main.tf": code})["plan"], "findings": findings}
