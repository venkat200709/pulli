import json
from dataclasses import replace

import pytest

from pulli import events as ev
from pulli.assembly import tools
from pulli.intake import File, named, take_in
from pulli.library import Library
from pulli.local import MemoryJournal
from pulli.pipeline import Pipeline
from pulli.recipe import VERSION, recipe
from pulli.seal import Kolam
from pulli.settings import Settings
from pulli.stages.prove import report
from tests.desk import desk
from tests.fakes import CLOSED

GIVEN = {"model": "a", "options": {"seed": 7}, "library": "1", "index": "words"}


@pytest.mark.parametrize("changed", [{"model": "b"}, {"options": {"seed": 8}}, {"library": "2"}, {"index": "other"}])
def test_any_other_part_is_another_recipe(changed: dict[str, object]) -> None:
    assert recipe(**GIVEN) == recipe(**GIVEN)
    assert recipe(**{**GIVEN, **changed}).id != recipe(**GIVEN).id


async def test_a_run_keeps_what_made_it(library: Library, kolam: Kolam) -> None:
    given = replace(desk(library, kolam), recipe=tools(Settings(_env_file=None)).recipe)
    script = 'resource "aws_instance" "web" {\n  user_data = "#!/bin/sh"\n}\n'
    code = take_in([File(name="main.tf", text=CLOSED + script)], repair=False)
    journal = MemoryJournal("run-1")
    await journal.append(ev.RunCreated(request=named(code), benchmark=library.default_benchmark, given=code))
    state = await Pipeline(given, journal).run()
    told = json.loads(json.dumps(report(library, state, await journal.events(), {})))
    assert told["recipe"]["pulli"] == VERSION
    assert told["recipe"]["library"] == library.version
    assert told["recipe"]["model"] == "qwen2.5-coder:7b"
    assert told["scripts_unread"] == ["aws_instance.web"]
