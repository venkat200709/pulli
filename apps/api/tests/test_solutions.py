from pathlib import Path

import pytest

from pulli.benchmark.cases import Case, cases
from pulli.benchmark.judge import Judge
from pulli.library import Library
from pulli.sandbox import DockerSandbox
from pulli.settings import ROOT, Settings
from tests.solutions import SOLUTIONS

OWN = [case for case in cases(ROOT / "benchmark") if case.group == "open_own"]


def test_every_own_prompt_has_a_solution() -> None:
    assert {case.id for case in OWN} == set(SOLUTIONS)


@pytest.mark.solutions
@pytest.mark.parametrize("case", OWN, ids=lambda case: case.id)
async def test_a_good_answer_passes(case: Case, tmp_path: Path) -> None:
    judge = Judge(DockerSandbox("pulli/sandbox:local", 120), Library(Settings().controls_dir), "us-east-1")
    verdict = await judge.judge(case, f"```hcl\n{SOLUTIONS[case.id]()}\n```")
    assert verdict.passed, verdict.model_dump_json(indent=1)
