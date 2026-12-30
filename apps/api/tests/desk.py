from dataclasses import replace
from typing import Any

from pulli.library import Library
from pulli.local import EveryControl, NoModel
from pulli.pipeline import Tools
from pulli.seal import Kolam
from tests.fakes import FakeModel, FakeSandbox


def desk(library: Library, kolam: Kolam, model: Any = None, sandbox: Any = None) -> Tools:
    return Tools(
        model=model or NoModel(),
        sandbox=sandbox or FakeSandbox(),
        library=library,
        index=EveryControl(library),
        kolam=kolam,
        default_region="us-east-1",
    )


def with_answers(tools: Tools, *answers: str | Exception) -> Tools:
    return replace(tools, model=FakeModel(*answers))
