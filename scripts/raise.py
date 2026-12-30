import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

import published
import yaml

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ROOT / "infra/sandbox/versions.json"
REQUIREMENTS = ROOT / "infra/sandbox/requirements.txt"
SETTINGS = ROOT / "apps/api/src/pulli/stages/validate.py"
PROVIDER = "terraform-provider-aws"
RELEASES = f"https://releases.hashicorp.com/{PROVIDER}"


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def order(version):
    return tuple(int(part) for part in version.split("."))


def newest(versions):
    return max((version for version in versions if re.fullmatch(r"\d+\.\d+\.\d+", version)), key=order)


def checkov():
    found = json.loads(fetch("https://pypi.org/pypi/checkov/json"))["info"]["version"]
    now = re.search(r"^checkov==(\S+)", REQUIREMENTS.read_text(), re.MULTILINE)[1]
    if order(found) <= order(now):
        return None
    subprocess.run(
        [
            *("uv", "pip", "compile", "-", "--quiet", "--generate-hashes", "--only-binary", ":all:"),
            *("--python-version", "3.13", "--python-platform", "x86_64-manylinux_2_28"),
            *("--no-header", "--no-annotate", "--output-file", REQUIREMENTS),
        ],
        input=f"checkov=={found}\n",
        text=True,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return f"Checkov {now} to {found}", f"https://github.com/bridgecrewio/checkov/releases/tag/{found}"


def provider():
    pins = json.loads(VERSIONS.read_text())
    pin = pins["providers"]["hashicorp/aws"]
    now, found = pin["version"], newest(json.loads(fetch(f"{RELEASES}/index.json"))["versions"])
    if order(found) <= order(now):
        return None
    sums = fetch(f"{RELEASES}/{found}/{PROVIDER}_{found}_SHA256SUMS").decode()
    pin["version"] = found
    pin["linux_amd64"] = re.search(rf"^(\w{{64}})  {PROVIDER}_{found}_linux_amd64\.zip$", sums, re.MULTILINE)[1]
    VERSIONS.write_text(json.dumps(pins, indent=2) + "\n")
    if order(found)[0] != order(now)[0]:
        major, minor, _ = order(found)
        SETTINGS.write_text(re.sub(r'"~> \d+\.\d+"', f'"~> {major}.{minor}"', SETTINGS.read_text()))
    return (
        f"the Terraform AWS provider {now} to {found}",
        f"https://github.com/hashicorp/{PROVIDER}/releases/tag/v{found}",
    )


def lists():
    before = yaml.safe_load(published.OUT.read_text())
    found = published.found()
    if before["prowler"]["numbers"] == found["prowler"]["numbers"] and before["security_hub"] == found["security_hub"]:
        return None
    published.write(found)
    return f"the control lists to Prowler {found['prowler']['version']}", found["prowler"]["source"]


if __name__ == "__main__":
    if raised := {"checkov": checkov, "provider": provider, "lists": lists}[sys.argv[1]]():
        print("\n".join(raised))
