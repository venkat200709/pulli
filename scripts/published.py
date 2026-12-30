import json
import re
import urllib.request
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import yaml

OUT = Path(__file__).resolve().parents[1] / "controls/published.yaml"
PROWLER = {"cis-aws-7.1.0": "cis_7.0_aws.json", "cis-aws-5.0.0": "cis_5.0_aws.json"}
SECURITY_HUB = "https://docs.aws.amazon.com/securityhub/latest/userguide/cis-aws-foundations-benchmark.md"
PYPI = "https://pypi.org/pypi/prowler/json"


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def prowler():
    release = json.loads(fetch(PYPI))
    wheel = next(item for item in release["urls"] if item["packagetype"] == "bdist_wheel")
    archive = zipfile.ZipFile(BytesIO(fetch(wheel["url"])))
    lists = {}
    for benchmark, name in PROWLER.items():
        framework = json.loads(archive.read(f"prowler/compliance/aws/{name}"))
        if benchmark.removeprefix("cis-aws-") not in framework["Name"]:
            raise SystemExit(f"{name} now describes {framework['Name']}")
        lists[benchmark] = {item["Id"]: sorted(item["Checks"]) for item in framework["Requirements"]}
    return release["info"]["version"], lists


def by_number(rows):
    numbers = {}
    for control, number in rows:
        numbers.setdefault(number, []).append(control)
    return {"cis-aws-5.0.0": {number: sorted(found) for number, found in sorted(numbers.items())}}


def security_hub():
    page = fetch(SECURITY_HUB).decode()
    rows = re.findall(r"^\| \[\[([\w.]+)\][^|]*\| ([\d.]+) \|", page, re.MULTILINE)
    ours = page.split("## Controls that apply to CIS AWS Foundations Benchmark version 5.0.0")[1].split("\n## ")[0]
    listed = re.findall(r"^\s*\[\[([\w.]+)\].*\]\(([\w-]+\.md)#", ours, re.MULTILINE)
    missing = [item for item in listed if item[0] not in dict(rows)]
    return by_number(rows), by_number(named_on_its_own_page(*item) for item in missing)


def named_on_its_own_page(control, page):
    text = fetch(f"{SECURITY_HUB.rsplit('/', 1)[0]}/{page}").decode()
    own = text.split(f"## [{control}] ")[1].split("\n## ")[0]
    return control, re.search(r"CIS AWS Foundations Benchmark v5\.0\.0/([\d.]+)", own)[1]


def found():
    version, lists = prowler()
    table, beside = security_hub()
    return {
        "fetched": datetime.now(UTC).date().isoformat(),
        "prowler": {"version": version, "source": "https://pypi.org/project/prowler/", "numbers": lists},
        "security_hub": {"source": SECURITY_HUB, "numbers": table, "beside_the_table": beside},
    }


def write(lists):
    OUT.write_text(yaml.safe_dump(lists, sort_keys=False, default_flow_style=None, width=110))


if __name__ == "__main__":
    write(found())
