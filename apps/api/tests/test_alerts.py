import re
from pathlib import Path
from typing import Any

import yaml

from pulli import measures
from tests.conftest import ROOT

BOOKS = ROOT / "docs/runbooks"
PLACE = "https://github.com/venkat200709/pulli/blob/main/docs/runbooks/"


def rules() -> list[dict[str, Any]]:
    given = yaml.safe_load((ROOT / "infra/monitoring/alerts.yml").read_text())
    return [rule for group in given["groups"] for rule in group["rules"]]


def test_every_alert_has_a_runbook_and_every_runbook_an_alert() -> None:
    linked = {rule["annotations"]["runbook_url"] for rule in rules() if "alert" in rule}
    assert linked == {f"{PLACE}{path.name}" for path in BOOKS.glob("*.md")}


def test_every_alert_reads_a_number_that_pulli_sends() -> None:
    names = re.findall(r'"(pulli\.[\w.]+)"', Path(measures.__file__).read_text())
    sent = {name.replace(".", "_") for name in names}
    for rule in rules():
        asked = set(re.findall(r"\bpulli_\w+", rule["expr"]))
        assert all(any(name.startswith(one) for one in sent) for name in asked), rule
