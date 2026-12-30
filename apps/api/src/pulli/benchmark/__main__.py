import argparse
import asyncio
import hashlib
import re
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

from pulli.assembly import tools
from pulli.benchmark.answers import AnsweredModel, Answers
from pulli.benchmark.cases import Case, cases
from pulli.benchmark.judge import Judge
from pulli.benchmark.numbers import compared
from pulli.benchmark.readme import write
from pulli.benchmark.results import GROUPS, WRITERS, Results, result, store
from pulli.benchmark.runs import Attempt, Bench, StoredSandbox
from pulli.library import Library
from pulli.models import ollama, openai
from pulli.prompting import prompt
from pulli.settings import ROOT, Settings

HOME = ROOT / "benchmark"


def _records(work: Path) -> list[Attempt]:
    return [Attempt.model_validate_json(path.read_text()) for path in sorted((work / "records").glob("*.json"))]


def _place(given: argparse.Namespace) -> Path:
    library = Library(Settings().controls_dir)
    versions = [library.version, *(prompt(name, "").version for name in WRITERS)]
    return (
        given.work
        / f"{re.sub(r'[^a-z0-9.-]', '-', given.model)}-{hashlib.sha256(' '.join(versions).encode()).hexdigest()[:8]}"
    )


def _chosen(given: argparse.Namespace) -> list[Case]:
    return [
        case
        for case in cases(HOME)
        if (not given.only or case.id in given.only.split(",")) and (not given.group or case.group == given.group)
    ]


async def advance(given: argparse.Namespace) -> None:
    settings = Settings()
    kept = tools(settings)
    sandbox = StoredSandbox(kept.sandbox, given.work / "sandbox")
    kept = replace(kept, sandbox=sandbox)
    answers = Answers(given.batches)
    extra: list[tuple[str, Any]] = [("think", False)] if given.no_thinking else []
    if given.little_thinking:
        extra.append(("reasoning_effort", "low"))
    model = AnsweredModel(answers, given.model, 0, extra, given.hosted)
    judge = Judge(sandbox, kept.library, settings.default_region)
    work = _place(given)
    bench = Bench(kept, judge, model, work, kept.library.default_benchmark)
    chosen = _chosen(given)
    limit = asyncio.Semaphore(given.parallel)
    waiting = await asyncio.gather(
        *(bench.work(case, repeat, limit, given.half) for repeat in range(1, given.repeats + 1) for case in chosen)
    )
    count = answers.write_batch(given.batch) if given.batch else len(answers.open)
    print(f"{sum(waiting)} runs wait for answers, {count} new questions, {len(_records(work))} records")
    seconds = sum(item["expected_seconds"] for item in answers.open.values())
    print(f"about {seconds / 3600:.1f} hours of model time")


def show(given: argparse.Namespace) -> None:
    records = _records(_place(given))
    for group in (given.group,) if given.group else GROUPS:
        some = [item for item in records if item.group == group]
        if len({item.arm for item in some}) < 4:
            continue
        arms, pairs = compared(some)
        print(group)
        for item in arms:
            print(" ", item.arm, item.runs, item.passed, "valid", item.valid.value, "secure", item.secure.value)
        for pair in pairs:
            print("  ", pair)
    print(Counter((item.arm, item.verdict.why or "judged") for item in records))


def publish(given: argparse.Namespace) -> None:
    kept = Library(Settings().controls_dir)
    records, answers = _records(_place(given)), Answers(given.batches)
    options = {key: value for key, value in (openai if given.hosted else ollama).OPTIONS.items() if key != "seed"}
    thinking = "off" if given.no_thinking else "low" if given.little_thinking else None
    found = result(given.name, records, _chosen(given), answers, options, kept.version, given.source, thinking)
    store(given.out, found, records)
    if given.out == HOME / "results":
        write(ROOT / "README.md", list(Results(given.out).found.values()))
    print(f"{len(records)} runs in {given.out / given.name}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pulli.benchmark")
    parser.add_argument("command", choices=["advance", "show", "publish"])
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--batches", type=Path)
    parser.add_argument("--batch")
    parser.add_argument("--model", default="qwen2.5-coder:7b")
    parser.add_argument("--no-thinking", action="store_true")
    parser.add_argument("--little-thinking", action="store_true")
    parser.add_argument("--hosted", action="store_true", help="ask for the OpenAI format instead of the one of Ollama")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--half", choices=["alone", "pulli"], help="run only the arms without Pulli, or only its own")
    parser.add_argument("--only")
    parser.add_argument("--group", choices=GROUPS)
    parser.add_argument("--name")
    parser.add_argument("--source", help="address of the commit that holds the questions and answers")
    parser.add_argument("--out", type=Path, default=HOME / "results")
    given = parser.parse_args()
    if given.command == "show":
        return show(given)
    if given.batches is None:
        sys.exit("--batches names the folder with the questions and answers")
    if given.command == "publish":
        return publish(given)
    return asyncio.run(advance(given))


if __name__ == "__main__":
    main()
