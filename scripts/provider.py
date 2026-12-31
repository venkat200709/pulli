import gzip
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PLACE = ROOT / "controls/provider.json.gz"
VERSIONS = ROOT / "infra/sandbox/versions.json"
NAME = "registry.terraform.io/hashicorp/aws"
NEVER_SET = {"id", "tags_all", "region"}
DEEPEST = 6
ASK = """
printf 'terraform {\\n required_providers {\\n aws = {\\n source = "hashicorp/aws"\\n }\\n }\\n}\\n' >/work/main.tf
cd /work && terraform init -backend=false >/dev/null && terraform providers schema -json
"""


def _kind(given: Any) -> str:
    if isinstance(given, str):
        return given
    return "object" if given[0] == "object" else f"{given[0]} of {_kind(given[1])}"


def _shape(block: dict[str, Any], deep: int = 0) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for name, item in block.get("attributes", {}).items():
        only_told = item.get("computed") and not item.get("optional")
        if only_told or item.get("deprecated") or (not deep and name in NEVER_SET):
            continue
        found[name] = ("!" if item.get("required") else "") + _kind(item.get("type", "object"))
    for name, item in block.get("block_types", {}).items() if deep < DEEPEST else ():
        if name != "timeouts" and not item["block"].get("deprecated"):
            found[name] = [bool(item.get("min_items")), _shape(item["block"], deep + 1)]
    return found


def _old(block: dict[str, Any]) -> dict[str, str]:
    return {
        name: _kind(item.get("type", "object"))
        for name, item in block.get("attributes", {}).items()
        if item.get("deprecated") and (item.get("optional") or item.get("required"))
    }


def main() -> None:
    image = sys.argv[1] if len(sys.argv) > 1 else "pulli/sandbox:local"
    box = ["--rm", "--network", "none", "--tmpfs", "/work:rw,exec,size=1g,uid=10001,gid=10001"]
    said = subprocess.run(
        ["docker", "run", *box, "--entrypoint", "sh", image, "-c", ASK], capture_output=True, check=True
    )
    resources = json.loads(said.stdout)["provider_schemas"][NAME]["resource_schemas"]
    kept = {
        "version": json.loads(VERSIONS.read_text())["providers"]["hashicorp/aws"]["version"],
        "kinds": {
            name: _shape(item["block"]) for name, item in resources.items() if not item["block"].get("deprecated")
        },
        "old": {name: old for name, item in resources.items() if (old := _old(item["block"]))},
    }
    PLACE.write_bytes(gzip.compress(json.dumps(kept, separators=(",", ":"), sort_keys=True).encode(), 9, mtime=0))
    print(f"{len(kept['kinds'])} kinds of resources, {PLACE.stat().st_size // 1000} KB")


if __name__ == "__main__":
    main()
