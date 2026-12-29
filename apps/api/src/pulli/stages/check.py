from collections.abc import Iterable

from pulli.dots import Advice, Dot, DotResult, Finding, advice, judge, newcomers
from pulli.intent import IntentSpec
from pulli.jobs import losses
from pulli.library import Library
from pulli.plan import Plan
from pulli.repair_rule import Judged, judged, key
from pulli.sandbox import OnStep, Sandbox, SandboxUnavailable
from pulli.shapes import Frozen


class Checked(Frozen):
    judged: Judged
    newcomers: tuple[Dot, ...]
    newcomer_results: tuple[DotResult, ...]
    advice: tuple[Advice, ...]
    findings: list[Finding]
    tools: dict[str, str]


def _merged(on_plan: Iterable[Finding], on_source: Iterable[Finding]) -> list[Finding]:
    planned = list(on_plan)
    known = {key(item) for item in planned}
    return planned + [item for item in on_source if key(item) not in known]


def assess(
    library: Library,
    benchmark: str,
    intent: IntentSpec,
    dots: tuple[Dot, ...],
    code: str,
    plan: Plan,
    result: dict[str, list[Finding]],
    tools: dict[str, str],
) -> Checked:
    findings = _merged(result["plan"] + result["opa"], result["source"])
    joining = newcomers(library, benchmark, plan, dots)
    evidence = result["plan"] + result["opa"]
    return Checked(
        judged=judged(judge(library, dots, plan, evidence, code), findings, plan, losses(intent, plan)),
        newcomers=joining,
        newcomer_results=judge(library, joining, plan, evidence, code),
        advice=advice(library, benchmark, findings, code),
        findings=findings,
        tools=tools,
    )


async def check(
    sandbox: Sandbox,
    library: Library,
    benchmark: str,
    intent: IntentSpec,
    dots: tuple[Dot, ...],
    code: str,
    plan: Plan,
    on_step: OnStep,
) -> Checked:
    given = {"files": {"main.tf": code}, "policies": library.policies, "plan": plan}
    result = await sandbox.run("judge", given, on_step)
    if not result["ok"]:
        raise SandboxUnavailable(f"The checks did not run: {result['error'][-300:]}")
    return assess(library, benchmark, intent, dots, code, plan, result["findings"], result["tools"])
