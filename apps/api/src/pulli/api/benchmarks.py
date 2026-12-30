from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field

from pulli.api.access import OPEN
from pulli.api.site import Site
from pulli.benchmark.results import Result
from pulli.benchmark.runs import Attempt
from pulli.benchmark.words import SAID

Name = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9.-]{0,60}$")]


class Lack(BaseModel):
    need: int
    kind: str
    says: list[str]


class BenchmarkRun(BaseModel):
    request: str
    attempt: Attempt
    lacks: list[Lack] = Field(description="What the request asked for and the plan does not show, in words")
    titles: dict[str, str] = Field(description="The name of each control that is open")


results = APIRouter(dependencies=OPEN)


@results.get("/api/benchmarks")
async def benchmarks(given: Site) -> list[Result]:
    return list(given.results.found.values())


@results.get("/api/benchmarks/{name}/{run}")
async def benchmark_run(name: Name, run: Name, given: Site) -> BenchmarkRun:
    record = given.results.run(name, run)
    if record is None:
        raise HTTPException(
            404, {"message": "There is no benchmark run with this name", "next_step": "Pick one from the list."}
        )
    controls = given.library.controls
    return BenchmarkRun(
        request=next(case.request for case in given.results.found[name].cases if case.id == record.case),
        attempt=record,
        lacks=[
            Lack(need=item.need, kind=item.kind, says=[SAID[name] for name in item.unmet])
            for item in record.verdict.missing
        ],
        titles={item.control: controls[item.control].title for item in record.verdict.open if item.control in controls},
    )
