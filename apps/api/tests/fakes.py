import json
from collections.abc import AsyncIterator, Callable
from typing import Any

from pulli import events as ev
from pulli import hcl
from pulli.library import Library
from pulli.local import MemoryJournal
from pulli.models.base import Finished, ModelInfo, ModelUnavailable, Prompt
from pulli.pipeline import Pipeline, Tools
from pulli.sandbox import Mode, OnStep
from pulli.seal import Kolam
from pulli.stages.retrieve import Index
from tests.builders import bucket, finding, plan, resource

BUCKET = {
    "name": "logs",
    "purpose": "app logs",
    "keeps_old_versions": None,
    "deletes_after_days": None,
    "read_by_accounts": [],
}
READING = {
    "stack_name": "app logs",
    "buckets": [BUCKET],
    "others": [],
    "readers": "only_us",
    "sensitivity": "internal",
}
TOOLS = {"terraform": "test", "checkov": "test"}


class FakeModel:
    def __init__(self, *answers: str | Exception) -> None:
        self.answers = list(answers)
        self.prompts: list[Prompt] = []

    async def info(self) -> ModelInfo:
        return ModelInfo(name="fake", digest="0", options={})

    async def stream(self, prompt: Prompt) -> AsyncIterator[str | Finished]:
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        for at in range(0, len(answer), 40):
            yield answer[at : at + 40]
        yield Finished(text=answer, cut_off=False, prompt_tokens=1, output_tokens=1, seconds=0.1)


class FakeSandbox:
    def __init__(self, broken: Callable[[str], bool] = lambda code: "BROKEN" in code) -> None:
        self.broken = broken
        self.calls: list[Mode] = []
        self.found = TOOLS

    async def tools(self) -> dict[str, str]:
        return self.found

    async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
        self.calls.append(mode)
        code = given["files"]["main.tf"]
        await on_step(mode, 0.1)
        if mode == "validate":
            return self._validate(code, given["files"])
        return {"ok": True, "findings": self._findings(code), "tools": self.found}

    def _validate(self, code: str, files: dict[str, str]) -> dict[str, Any]:
        if self.broken(code):
            problem = {
                "summary": "Unsupported argument",
                "detail": "BROKEN",
                "file": "main.tf",
                "line": code.count("\n", 0, code.find("BROKEN")) + 1,
                "block": None,
            }
            return {"ok": False, "failed_stage": "validate", "error": "", "problems": [problem]}
        items = []
        for block in hcl.blocks(code):
            if block.kind != "resource":
                continue
            kind, name = block.labels
            status = "Suspended" if "SUSPENDED" in block.text else "Enabled"
            values = {"versioning_configuration": [{"status": status}]} if kind.endswith("_versioning") else {}
            items.append(bucket(name) if kind == "aws_s3_bucket" else resource(block.address, bucket=name, **values))
        return {"ok": True, "files": files, "plan": plan(*items)}

    def _findings(self, code: str) -> dict[str, Any]:
        on_plan, opa = [], []
        texts = {block.address: block.text for block in hcl.blocks(code) if block.kind == "resource"}
        for address, text in texts.items():
            kind, name = address.split(".")
            has = {other.split(".")[0] for other in texts if other.endswith(f".{name}")}
            if kind == "aws_s3_bucket":
                blocked = "aws_s3_bucket_public_access_block" in has
                opa.append(finding("pulli.s3_public_access_block", address, _result(blocked), "opa"))
                encrypted = "aws_s3_bucket_server_side_encryption_configuration" in has
                policy = texts.get(f"aws_s3_bucket_policy.{name}", "")
                opa.append(finding("pulli.s3_encryption", address, _result(encrypted), "opa"))
                opa.append(
                    finding(
                        "pulli.s3_require_tls",
                        address,
                        _result("TLS" in policy or "aws:SecureTransport" in policy),
                        "opa",
                    )
                )
                opa.append(finding("pulli.s3_no_public_principal", address, _result("PUBLIC" not in policy), "opa"))
            if kind == "aws_s3_bucket_public_access_block":
                checks = ("CKV_AWS_53", "CKV_AWS_54", "CKV_AWS_55", "CKV_AWS_56")
                on_plan += [finding(check, address, _result("OFF" not in text)) for check in checks]
            if kind == "aws_kms_key":
                opa.append(finding("pulli.kms_rotation", address, _result("OFF" not in text), "opa"))
                opa.append(finding("pulli.kms_no_public_principal", address, _result("PUBLIC" not in text), "opa"))
        return {"plan": on_plan, "source": [], "opa": opa}


def _result(passed: bool) -> str:
    return "pass" if passed else "fail"


def block(kind: str, name: str = "logs", body: str = "") -> str:
    return f'resource "aws_s3_bucket{kind}" "{name}" {{\n  {body}\n}}\n'


ACCESS = block("_public_access_block")
TLS = block("_policy", body="TLS")
KMS = block("_server_side_encryption_configuration")
CLOSED = "\n".join([block(""), ACCESS, TLS, KMS])


def fenced(code: str) -> str:
    return f"```hcl\n{code}```"


class FailingJournal(MemoryJournal):
    def __init__(self, run: str, stop_after: int) -> None:
        super().__init__(run)
        self.stop_after = stop_after

    async def append(self, payload: ev.Payload) -> ev.Event:
        if len(self._events) >= self.stop_after:
            raise ConnectionError("the worker stopped")
        return await super().append(payload)


class Bench:
    def __init__(self, library: Library, index: Index, kolam: Kolam) -> None:
        self.library, self.index, self.kolam = library, index, kolam

    def pipeline(self, model: Any, journal: MemoryJournal, sandbox: Any = None) -> Pipeline:
        tools = Tools(model, sandbox or FakeSandbox(), self.library, self.index, self.kolam, "us-east-1")
        return Pipeline(tools, journal)

    async def run(
        self,
        *answers: str | Exception,
        sandbox: Any = None,
        request: str = "A bucket for app logs",
        reading: dict[str, Any] = READING,
    ) -> tuple[Any, MemoryJournal, FakeModel]:
        model, journal = FakeModel(json.dumps(reading), *answers), MemoryJournal("run-1")
        await journal.append(ev.RunCreated(request=request, benchmark="cis-aws-7.1.0"))
        return await self.pipeline(model, journal, sandbox).run(), journal, model


__all__ = ["ModelUnavailable"]
