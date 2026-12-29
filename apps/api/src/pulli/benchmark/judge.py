import asyncio
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Literal

from pulli.benchmark.cases import Case
from pulli.benchmark.code import inputs_without_value, ready_to_plan, region_of
from pulli.benchmark.needs import UnmetNeed, missing
from pulli.dots import Finding, advice, judge, newcomers
from pulli.library import Library
from pulli.plan import Plan, managed
from pulli.sandbox import Sandbox, ToolFault
from pulli.screen import screen
from pulli.shapes import Frozen
from pulli.stages.check import merged
from pulli.stages.understand import region_in
from pulli.stages.validate import validate

OPA = "openpolicyagent/opa@sha256:897ef5d4b6620fdefbf24cc2bcb82d1fddc66d0f89235f4ca723710b722323a2"
NEVER_RUN = {"module", "provider", "hidden_resources", "runs_code", "data_source", "provisioner", "block"}
OFFLINE = "needs a real AWS account"

Why = Literal["no_code", "not_allowed", "not_valid", "needs_lookup", "tool_fault"]


class OpenCheck(Frozen):
    number: str
    control: str
    resource: str


class Verdict(Frozen):
    valid: bool
    why: Why | None = None
    says: str = ""
    dots: int = 0
    open: tuple[OpenCheck, ...] = ()
    missing: tuple[UnmetNeed, ...] = ()
    failed_requirements: tuple[str, ...] = ()
    resources: int = 0
    advice: int = 0
    holds_a_secret: bool = False
    stand_ins: tuple[str, ...] = ()

    @property
    def secure(self) -> bool:
        return self.valid and not self.open

    @property
    def intact(self) -> bool:
        return self.valid and not self.missing and not self.failed_requirements

    @property
    def passed(self) -> bool:
        return self.secure and self.intact


async def _quiet(step: str, seconds: float) -> None:
    return None


def _requirements(rego: str, plan: Plan) -> tuple[str, ...]:
    with tempfile.TemporaryDirectory() as home:
        policy = Path(home) / "policy.rego"
        policy.write_text(rego)
        Path(home).chmod(0o755)
        policy.chmod(0o644)
        command = [
            *("docker", "run", "--rm", "--interactive", "--network", "none", "--read-only", "--cap-drop", "ALL"),
            *("--memory", "512m", "--volume", f"{home}:/policy:ro", OPA),
            *("eval", "--v0-compatible", "--stdin-input", "--data", "/policy/policy.rego", "--format", "json", "data"),
        ]
        done = subprocess.run(command, input=json.dumps(plan), capture_output=True, text=True, timeout=60)  # noqa: S603
    report = json.loads(done.stdout) if done.stdout else {}
    if "result" not in report:
        raise ToolFault(f"OPA could not read the check: {(done.stdout or done.stderr)[:300]}")
    return tuple(sorted(_untrue(report["result"][0]["expressions"][0]["value"])))


def _untrue(value: Any, path: str = "") -> list[str]:
    if isinstance(value, dict):
        return [name for key, inner in value.items() for name in _untrue(inner, f"{path}.{key}" if path else key)]
    return [path] if value is False else []


class Judge:
    def __init__(self, sandbox: Sandbox, library: Library, default_region: str) -> None:
        self.sandbox = sandbox
        self.library = library
        self.region = default_region

    async def judge(self, case: Case, answer: str) -> Verdict:
        code = ready_to_plan(answer)
        if not code:
            return Verdict(valid=False, why="no_code", says="The answer holds no Terraform block")
        refusals = screen(code)
        secret, inputs = any(item.rule == "secret" for item in refusals), inputs_without_value(answer)

        def failed(why: Why, says: str) -> Verdict:
            return Verdict(valid=False, why=why, says=says[:500], holds_a_secret=secret, stand_ins=inputs)

        if stopped := next((item for item in refusals if item.rule in NEVER_RUN), None):
            return failed("not_allowed", stopped.message)
        region = region_of(answer) or region_in(case.request) or self.region
        try:
            result = await validate(self.sandbox, region, code, _quiet)
        except ToolFault as error:
            return failed("tool_fault", str(error))
        if result.plan is None:
            says = "; ".join(f"{item.summary} {item.detail}".strip() for item in result.problems)
            return failed("needs_lookup" if OFFLINE in says else "not_valid", says)
        given = {"files": {"main.tf": result.code}, "policies": self.library.policies, "plan": result.plan}
        checked = await self.sandbox.run("judge", given, _quiet)
        if not checked["ok"]:
            return failed("tool_fault", checked["error"][-500:])
        found = checked["findings"]
        judged = await self.judged(case, result.code, result.plan, found["plan"] + found["opa"], found["source"])
        return judged.model_copy(update={"holds_a_secret": secret, "stand_ins": inputs})

    async def judged(
        self, case: Case, code: str, plan: Plan, on_plan: list[Finding], on_source: list[Finding]
    ) -> Verdict:
        benchmark = self.library.default_benchmark
        dots = newcomers(self.library, benchmark, plan, ())
        states = judge(self.library, dots, plan, on_plan, code)
        return Verdict(
            valid=True,
            dots=len(dots),
            open=tuple(
                OpenCheck(number=dot.number, control=dot.control, resource=dot.resource)
                for dot, state in zip(dots, states, strict=True)
                if state.state == "open"
            ),
            missing=missing(plan, case.needs),
            failed_requirements=await asyncio.to_thread(_requirements, case.rego, plan) if case.rego else (),
            resources=len(managed(plan)),
            advice=len(advice(self.library, benchmark, merged(on_plan, on_source), code)),
        )
