import json
import os
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import yaml
from dots import evaluate, resources

ROOT = Path(__file__).resolve().parents[2]
PROOF = ROOT / "proofs/phase-0"
CONTROLS = yaml.safe_load((ROOT / "controls/mapping.yaml").read_text())["controls"]
CANDIDATES = yaml.safe_load((ROOT / "controls/candidates.yaml").read_text())


def check(folder):
    done = subprocess.run([ROOT / "scripts/sandbox.sh", "check", folder], capture_output=True, text=True)
    if not done.stdout:
        return {"ok": False, "failed_stage": "sandbox", "error": done.stderr[-2000:], "seconds": {}}
    return json.loads(done.stdout)


def judged(result):
    return evaluate(CONTROLS, result["plan"], result["findings"]["plan"] + result["findings"]["opa"])


def fixture(folder):
    slug, expected = folder.parent.name, "holds" if folder.name.startswith("pass") else "open"
    result = check(folder)
    states = [dot["state"] for dot in judged(result) if dot["control"] == slug] if result["ok"] else []
    return {"expected": expected, "states": states, "ok": states == [expected], "seconds": result["seconds"]}


def possible_dots(plan):
    counts = {"cis-aws-7.1.0": Counter(), "cis-aws-5.0.0": Counter()}
    for item in resources(plan["planned_values"]["root_module"]):
        for control in CANDIDATES.get(item["type"], []):
            for version, count in counts.items():
                count[item["address"]] += version in control
    return {version: {"total": count.total(), "by_resource": dict(count)} for version, count in counts.items()}


def stack(folder):
    result = check(folder)
    if not result["ok"]:
        return {"ok": False, "failed_stage": result["failed_stage"], "error": result["error"][-900:].strip()}
    advice = {item["check"] for item in result["findings"]["plan"] if item["result"] == "fail"}
    mapped = {check["id"] for control in CONTROLS for check in control["checks"]}
    return {
        "ok": True,
        "dots": {f"{dot['control']} on {dot['resource']}": dot["state"] for dot in judged(result)},
        "possible_dots": possible_dots(result["plan"]),
        "failed_checks_without_a_mapping": len(advice - mapped),
        "seconds": result["seconds"],
    }


def refused(folder):
    result = check(folder)
    return {"ok": not result["ok"], "failed_stage": result.get("failed_stage"), "error": result.get("error", "")[:400]}


def stops_on_time(seconds=3):
    started = time.monotonic()
    done = subprocess.run(
        [ROOT / "scripts/sandbox.sh", "check", PROOF / "stacks/s3-only"],
        capture_output=True, env={**os.environ, "PULLI_TIMEOUT": str(seconds)},
    )
    took = round(time.monotonic() - started, 1)
    return {"ok": done.returncode == 124 and took < seconds + 3, "limit": seconds, "stopped_after": took}


def main(out, where):
    work = {
        "fixtures": (fixture, sorted((ROOT / "controls/fixtures").glob("*/*"))),
        "stacks": (stack, sorted((PROOF / "stacks").iterdir())),
        "hostile": (refused, sorted((PROOF / "hostile").iterdir())),
        "generated": (stack, sorted((PROOF / "results/generated").iterdir())),
    }
    report = {"started": datetime.now(UTC).isoformat(timespec="seconds"), "where": where}
    report["time_limit"] = stops_on_time()
    with ThreadPoolExecutor(2) as pool:
        for name, (run, folders) in work.items():
            results = pool.map(run, folders)
            report[name] = {str(folder.relative_to(ROOT)): result for folder, result in zip(folders, results)}
    report["ok"] = report["time_limit"]["ok"] and all(item["ok"] for name in ("fixtures", "stacks", "hostile") for item in report[name].values())
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1))
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
