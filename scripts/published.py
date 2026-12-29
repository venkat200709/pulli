import json
import re
import sys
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


def security_hub():
    numbers = {}
    rows = re.findall(r"^\| \[\[([\w.]+)\][^|]*\| ([\d.]+) \|", fetch(SECURITY_HUB).decode(), re.MULTILINE)
    for control, number in rows:
        numbers.setdefault(number, []).append(control)
    return {"cis-aws-5.0.0": {number: sorted(found) for number, found in sorted(numbers.items())}}


def main():
    version, lists = prowler()
    found = {
        "fetched": datetime.now(UTC).date().isoformat(),
        "prowler": {"version": version, "source": "https://pypi.org/project/prowler/", "numbers": lists},
        "security_hub": {"source": SECURITY_HUB, "numbers": security_hub()},
    }
    OUT.write_text(yaml.safe_dump(found, sort_keys=False, default_flow_style=None, width=110))
    print({name: len(numbers) for name, numbers in lists.items()}, file=sys.stderr)


if __name__ == "__main__":
    main()
