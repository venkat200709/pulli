import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SOURCE = Path("/in")
POLICY = Path("/policy")
WORK = Path("/work/stack")
STATE = Path("/state/terraform.tfstate")

OFFLINE = """
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "offline"
  secret_key                  = "offline"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_region_validation      = true
  skip_requesting_account_id  = true
}
"""

EMULATED = """
provider "aws" {
  region                   = "us-east-1"
  shared_credentials_files = ["/connection/9297/emulator_credentials"]
  custom_ca_bundle         = "/connection/9297/ca.pem"
  s3_use_path_style        = true

  endpoints {
    s3        = "https://127.0.0.1:9297"
    s3control = "https://127.0.0.1:9297"
    sts       = "https://127.0.0.1:9297"
  }

  skip_metadata_api_check  = true
  skip_region_validation   = true
}
"""

ARN = {
    "aws_s3_bucket": "arn:aws:s3:::{name}",
    "aws_kms_key": "arn:aws:kms:us-east-1:000000000000:key/{name}",
    "aws_iam_role": "arn:aws:iam::000000000000:role/{name}",
    "aws_cloudwatch_log_group": "arn:aws:logs:us-east-1:000000000000:log-group:{name}",
}


class StageFailed(Exception):
    def __init__(self, stage, detail):
        super().__init__(detail)
        self.stage = stage
        self.detail = detail


class Log:
    def __init__(self):
        self.seconds = {}

    def run(self, stage, args, ok=(0,)):
        started = time.monotonic()
        done = subprocess.run(args, cwd=WORK, capture_output=True, text=True)
        self.seconds[stage] = round(time.monotonic() - started, 2)
        if done.returncode not in ok:
            raise StageFailed(stage, (done.stderr or done.stdout)[-6000:])
        return done


def prepare(provider):
    shutil.copytree(SOURCE, WORK)
    source = "\n".join(path.read_text() for path in WORK.glob("*.tf"))
    declared = re.search(r'^\s*provider\s+"aws"', source, re.MULTILINE)
    name = "pulli_provider_override.tf" if declared else "pulli_provider.tf"
    (WORK / name).write_text(provider)


def resources(module):
    yield from module.get("resources", [])
    for child in module.get("child_modules", []):
        yield from resources(child)


def configured(module, prefix=""):
    for item in module.get("resources", []):
        yield prefix + item["address"], item.get("expressions", {})
    for name, call in module.get("module_calls", {}).items():
        yield from configured(call["module"], f"{prefix}module.{name}.")


def without_index(address):
    return re.sub(r"\[[^\]]*\]", "", address)


def overrides(plan):
    seen = set()
    for item in resources(plan["planned_values"]["root_module"]):
        address = without_index(item["address"])
        if item["mode"] != "managed" or address in seen:
            continue
        seen.add(address)
        name = item["values"].get("bucket") or item["values"].get("name") or f"{item['name']}-offline"
        values = {"id": name}
        if item["type"] in ARN:
            values["arn"] = ARN[item["type"]].format(name=name)
        if item["type"] == "aws_s3_bucket":
            values["bucket"] = name
        lines = "\n".join(f"    {key} = {json.dumps(value)}" for key, value in values.items())
        yield f"override_resource {{\n  target = {address}\n  values = {{\n{lines}\n  }}\n}}\n"


def resolve(plan, log):
    test = WORK / "pulli_resolve.tftest.hcl"
    test.write_text("\n".join(overrides(plan)) + '\nrun "resolve" {\n  command = apply\n}\n')
    done = log.run("resolve", ["terraform", "test", "-json", "-verbose", f"-filter={test.name}"])
    test.unlink()
    states = [json.loads(line) for line in done.stdout.splitlines()]
    state = next(item["test_state"] for item in states if item["type"] == "test_state")
    known = {item["address"]: item["values"] for item in resources(state["root_module"])}
    written = dict(configured(plan["configuration"]["root_module"]))

    def fill(address, values):
        for key in written.get(without_index(address), {}):
            if values.get(key) is None and known.get(address, {}).get(key) is not None:
                values[key] = known[address][key]

    for item in resources(plan["planned_values"]["root_module"]):
        fill(item["address"], item["values"])
    for item in plan["resource_changes"]:
        if item["change"].get("after") is not None:
            fill(item["address"], item["change"]["after"])
    return plan


def checkov(log, stage, args):
    done = log.run(
        stage,
        ["checkov", *args, "--output", "json", "--skip-download", "--compact"],
        ok=(0, 1),
    )
    report = json.loads(done.stdout)
    report = report[0] if isinstance(report, list) else report
    if "results" not in report:
        return []
    if report["results"]["parsing_errors"]:
        raise StageFailed(stage, f"Checkov could not read {report['results']['parsing_errors']}")
    return [
        {
            "tool": "checkov",
            "check": item["check_id"],
            "name": item["check_name"],
            "resource": item["resource"],
            "result": result,
            "file": item["file_path"].lstrip("/"),
            "lines": item["file_line_range"],
        }
        for result, key in (("pass", "passed_checks"), ("fail", "failed_checks"), ("skip", "skipped_checks"))
        for item in report["results"][key]
    ]


def conftest(log, plan_path):
    if not any(POLICY.glob("*.rego")):
        return []
    done = log.run(
        "opa",
        ["conftest", "test", str(plan_path), "--policy", str(POLICY), "--all-namespaces", "--output", "json"],
        ok=(0, 1),
    )
    findings = []
    for group in json.loads(done.stdout):
        for item in group.get("failures") or []:
            findings.append({"tool": "opa", "result": "fail", **item["metadata"]["details"], "message": item["msg"]})
        for item in group.get("warnings") or []:
            findings.append({"tool": "opa", "result": "pass", **item["metadata"]["details"], "message": item["msg"]})
    return findings


def scan(log, plan):
    path = WORK / "pulli_plan.json"
    path.write_text(json.dumps(plan))
    with ThreadPoolExecutor(3) as pool:
        on_plan = pool.submit(
            checkov, log, "checkov_plan", ["--file", str(path), "--framework", "terraform_plan"]
        )
        on_source = pool.submit(
            checkov, log, "checkov_source", ["--directory", str(SOURCE), "--framework", "terraform"]
        )
        policies = pool.submit(conftest, log, path)
        return {"plan": on_plan.result(), "source": on_source.result(), "opa": policies.result()}


def show(log, name):
    return json.loads(log.run("show", ["terraform", "show", "-json", name]).stdout)


def init(log):
    log.run("init", ["terraform", "init", "-backend=false", "-no-color"])


def check(log):
    prepare(OFFLINE)
    formatted = log.run("fmt", ["terraform", "fmt", "-check", "-recursive", str(SOURCE)], ok=(0, 3)).returncode == 0
    init(log)
    log.run("validate", ["terraform", "validate", "-no-color"])
    log.run("plan", ["terraform", "plan", "-refresh=false", "-no-color", "-out=pulli.tfplan"])
    plan = resolve(show(log, "pulli.tfplan"), log)
    return {"formatted": formatted, "plan": plan, "findings": scan(log, plan)}


def deploy(log):
    prepare(EMULATED)
    init(log)
    log.run("apply", ["terraform", "apply", "-auto-approve", "-no-color", f"-state={STATE}"])
    return {}


def watch(log):
    prepare(EMULATED)
    init(log)
    done = log.run(
        "refresh",
        [
            "terraform", "plan", "-refresh-only", "-detailed-exitcode", "-no-color",
            f"-state={STATE}", "-out=pulli.tfplan",
        ],
        ok=(0, 2),
    )
    plan = show(log, "pulli.tfplan")
    drift = [
        {"address": item["address"], "actions": item["change"]["actions"],
         "before": item["change"]["before"], "after": item["change"]["after"]}
        for item in plan.get("resource_drift", [])
    ]
    return {"changed": done.returncode == 2, "drift": drift, "plan": plan}


def recheck(log):
    result = watch(log)
    return {**result, "findings": scan(log, result["plan"])}


STAGES = {"check": check, "deploy": deploy, "watch": watch, "recheck": recheck}


def main(mode):
    log = Log()
    started = time.monotonic()
    try:
        result = {"ok": True, **STAGES[mode](log)}
    except StageFailed as failure:
        result = {"ok": False, "failed_stage": failure.stage, "error": failure.detail}
    result["seconds"] = {**log.seconds, "total": round(time.monotonic() - started, 2)}
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main(sys.argv[1])
