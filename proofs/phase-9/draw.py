import asyncio
import csv
import json
import random
import re
import sys
from pathlib import Path

import yaml
from pulli.benchmark.code import ready_to_plan, region_of
from pulli.benchmark.judge import NEVER_RUN, _requirements
from pulli.benchmark.runs import StoredSandbox
from pulli.sandbox import DockerSandbox, quiet
from pulli.screen import screen
from pulli.settings import Settings
from pulli.stages.understand import region_in
from pulli.stages.validate import validate

HOME = Path(__file__).resolve().parents[2]
SEED = 2027
FOREIGN_SEED, FOREIGN = 6, 24
OURS = re.compile(
    r"^(aws_(s3_|iam_|kms_|db_|cloudtrail|instance$|ami|vpc|subnet|security_group|internet_gateway|route_table|route$"
    r"|nat_gateway|eip|network_acl|network_interface|flow_log|default_|key_pair|ebs_|egress|main_route|availability)"
    r"|random_)"
)
SERVICES = (
    ("aws_cloudtrail", "CloudTrail"),
    ("aws_db", "RDS"),
    ("aws_s3", "S3"),
    ("aws_iam", "IAM"),
    ("aws_instance", "EC2"),
    ("aws_ami", "EC2"),
    ("aws_kms", "KMS"),
)
SOURCE = {
    "name": "IaC-Eval v1.1",
    "by": "Kon et al., NeurIPS 2024",
    "link": "https://huggingface.co/datasets/autoiac-project/iac-eval",
    "revision": "4a4e68a48d1d2bf3cb553a0afbcd173e1b519ff8",
    "licence": "CC BY 4.0, https://creativecommons.org/licenses/by/4.0/",
    "changes": "Line breaks and doubled spaces in the prompts, and tabs and trailing spaces in the checks, were "
    "normalised.",
}


class Text(str):
    pass


def as_block(dumper: yaml.SafeDumper, value: Text) -> yaml.Node:
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|")


yaml.add_representer(Text, as_block, Dumper=yaml.SafeDumper)


def kinds(row: dict[str, str]) -> list[str]:
    return [item.strip() for item in re.split(r"[,\n]", row["Resource"]) if item.strip()]


def words(text: str) -> str:
    return " ".join(text.split())


def tidy(text: str) -> Text:
    lines = text.strip().replace("\r", "").split("\n")
    return Text("\n".join(line.replace("\t", "    ").rstrip() for line in lines) + "\n")


def is_ours(row: dict[str, str]) -> bool:
    return bool(kinds(row)) and all(OURS.match(kind) for kind in kinds(row))


async def passes(sandbox: StoredSandbox, row: dict[str, str]) -> bool:
    answer = row["Reference output"]
    code = ready_to_plan(answer)
    if not code or any(item.rule in NEVER_RUN for item in screen(code)):
        return False
    region = region_of(answer) or region_in(row["Prompt"]) or "us-east-1"
    try:
        result = await validate(sandbox, region, code, quiet)
        return result.plan is not None and not await asyncio.to_thread(_requirements, tidy(row["Rego intent"]), result.plan)
    except Exception as error:
        print(type(error).__name__, str(error)[:80], flush=True)
        return False


async def passing(rows: list[dict[str, str]], numbers: list[int], work: Path) -> list[int]:
    settings = Settings()
    sandbox = StoredSandbox(DockerSandbox(settings.sandbox_image, 120), work / "sandbox")
    places, kept = asyncio.Semaphore(5), work / "passes.json"
    known: dict[str, bool] = json.loads(kept.read_text()) if kept.exists() else {}

    async def one(number: int) -> None:
        if str(number) not in known:
            async with places:
                known[str(number)] = await passes(sandbox, rows[number])
                kept.write_text(json.dumps(known))

    await asyncio.gather(*(one(number) for number in numbers))
    return [number for number in numbers if known[str(number)]]


def once(rows: list[dict[str, str]], numbers: list[int], seen: set[str]) -> list[int]:
    found: list[int] = []
    for number in numbers:
        text = words(rows[number]["Prompt"]).lower()
        if text not in seen:
            seen.add(text)
            found.append(number)
    return found


def service(row: dict[str, str]) -> str:
    if not is_ours(row):
        return "Other"
    return next((name for kind, name in SERVICES if kind in row["Resource"]), "VPC")


def written(rows: list[dict[str, str]], numbers: list[int]) -> list[dict[str, str]]:
    return [
        {
            "id": f"iac-{number:03d}",
            "service": service(rows[number]),
            "request": words(rows[number]["Prompt"]),
            "rego": tidy(rows[number]["Rego intent"]),
        }
        for number in sorted(numbers)
    ]


async def main() -> None:
    data, work = Path(sys.argv[1]), Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(data.open()))
    first = yaml.safe_load((HOME / "benchmark/iac-eval.yaml").read_text())
    used = {int(item["id"].rsplit("-", 1)[1]) for item in first["prompts"]}
    left = [number for number in first["eligible_rows"] if number not in used]
    foreign = set(random.Random(FOREIGN_SEED).sample(left, FOREIGN))
    untouched = [number for number in left if number not in foreign]
    seen = {words(rows[number]["Prompt"]).lower() for number in first["eligible_rows"]}
    others = [number for number, row in enumerate(rows) if kinds(row) and not is_ours(row)]
    others = once(rows, await passing(rows, others, work), seen)
    draw = random.Random(SEED)
    fresh, elsewhere = draw.sample(untouched, 30), draw.sample(others, 40)
    out = {
        "source": SOURCE,
        "seed": SEED,
        "never_read_before": untouched,
        "eligible_for_other_services": others,
        "held_out": [f"iac-{number:03d}" for number in sorted([*fresh, *elsewhere[:20]])],
        "prompts": written(rows, [*fresh, *elsewhere]),
    }
    place = HOME / "benchmark/iac-eval-2.yaml"
    place.write_text(yaml.safe_dump(out, sort_keys=False, width=110, allow_unicode=True))
    print(len(untouched), "untouched for our services,", len(others), "eligible for others,", len(out["prompts"]), "drawn")


if __name__ == "__main__":
    asyncio.run(main())
