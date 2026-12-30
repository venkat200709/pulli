import asyncio
import csv
import json
import random
import sys
import time
from pathlib import Path

import yaml
from pulli import actions
from pulli.assembly import tools
from pulli.intake import File, NotReadable
from pulli.local import checking_tools
from pulli.places import squeezed
from pulli.settings import Settings

HOME = Path(__file__).resolve().parents[2]
SEED = 6
MANY = 24


def drawn(data: Path) -> dict[int, str]:
    rows = list(csv.DictReader(data.open()))
    frozen = yaml.safe_load((HOME / "benchmark/iac-eval.yaml").read_text())
    used = {int(item["id"].rsplit("-", 1)[1]) for item in frozen["prompts"]}
    left = [number for number in frozen["eligible_rows"] if number not in used]
    return {number: rows[number]["Reference output"] for number in random.Random(SEED).sample(left, MANY)}


def told(result: actions.Result) -> dict[str, object]:
    found = result.verdict
    assert found is not None
    return {
        "checks": len(found.checks),
        "open": sorted(item.control for item in found.open),
        "faults": [fault.summary for fault in found.faults],
    }


async def before(texts: dict[int, str]) -> dict[int, dict[str, object]]:
    given, places = checking_tools(Settings()), asyncio.Semaphore(3)

    async def one(number: int, text: str) -> tuple[int, dict[str, object]]:
        async with places:
            try:
                return number, told(await actions.check(given, [File(name="main.tf", text=text)]))
            except (actions.Stopped, NotReadable) as error:
                return number, {"refused": error.message}

    return dict(await asyncio.gather(*(one(number, text) for number, text in texts.items())))


async def after(texts: dict[int, str], found: dict[int, dict[str, object]], out: Path) -> None:
    given = tools(Settings())
    for number, text in texts.items():
        kept = found[number]
        if not kept.get("open") or "after" in kept:
            continue
        started = time.monotonic()
        try:
            result = await actions.fix(given, [File(name="main.tf", text=text)])
            again = told(result) | {"rounds": result.rounds, "files": sorted(result.files)}
            if result.files:
                left = {squeezed(line) for body in result.code.values() for line in body.splitlines()}
                again["lines_of_theirs_gone"] = [
                    line.strip() for line in text.splitlines() if squeezed(line) not in left
                ]
                again["checked_again"] = told(
                    await actions.check(given, [File(name=name, text=body) for name, body in result.code.items()])
                )
                (out.parent / f"{number:03d}.tf").write_text("\n".join(result.code.values()))
        except (actions.Stopped, NotReadable) as error:
            again = {"refused": error.message}
        kept["after"] = again | {"seconds": round(time.monotonic() - started)}
        out.write_text(json.dumps(found, indent=1))
        print(number, len(kept["open"]), "->", len(again.get("open", kept["open"])), kept["after"], flush=True)


async def main() -> None:
    texts, out = drawn(Path(sys.argv[2])), Path(sys.argv[3])
    out.parent.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "check":
        out.write_text(json.dumps(await before(texts), indent=1))
    else:
        await after(texts, {int(key): item for key, item in json.loads(out.read_text()).items()}, out)


asyncio.run(main())
