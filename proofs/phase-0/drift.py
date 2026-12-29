import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from pulli.dots import dots_for, judge
from pulli.library import Library
from pulli.plan import managed

ROOT = Path(__file__).resolve().parents[2]
STACK = ROOT / "proofs/phase-0/stacks/s3-only"
LIBRARY = Library(ROOT / "controls")
CODE = (STACK / "main.tf").read_text()


def docker(*args, check=True):
    return subprocess.run(["docker", *args], check=check, capture_output=True, text=True)


def stop():
    docker("rm", "--force", "pulli-emulator", check=False)
    docker("volume", "rm", "pulli-connection", "pulli-state", check=False)


def start():
    stop()
    docker(
        "run", "--detach", "--name", "pulli-emulator", "--network", "none",
        "--memory", "2g", "--memory-swap", "2g", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "-v", "pulli-connection:/home/emulator/.aws/emulator", "pulli/emulator:local",
    )
    health = "curl -fs --cacert $HOME/.aws/emulator/9297/ca.pem https://127.0.0.1:9297/__admin/health"
    for _ in range(120):
        if docker("exec", "pulli-emulator", "sh", "-c", health, check=False).returncode == 0:
            return
        time.sleep(0.5)
    raise SystemExit(docker("logs", "pulli-emulator", check=False).stdout[-3000:])


def stage(name):
    started = time.monotonic()
    done = subprocess.run([ROOT / "scripts/sandbox.sh", name, STACK], capture_output=True, text=True)
    if not done.stdout:
        raise SystemExit(done.stderr[-3000:])
    result = json.loads(done.stdout)
    if not result["ok"]:
        raise SystemExit(f"{name} failed at {result['failed_stage']}: {result['error']}")
    result["wall"] = round(time.monotonic() - started, 2)
    return result


def look():
    result = stage("recheck")
    dots = [dot for item in managed(result["plan"]) for dot in dots_for(LIBRARY, LIBRARY.default_benchmark, item["address"])]
    judged = judge(LIBRARY, dots, result["plan"], result["findings"]["plan"] + result["findings"]["opa"], CODE)
    return {
        "changed": result["changed"],
        "drift": [{key: item[key] for key in ("address", "actions")} | {
            "fields": sorted(k for k, v in (item["after"] or {}).items() if (item["before"] or {}).get(k) != v)
        } for item in result["drift"]],
        "dots": {item.dot.replace("@", " on "): item.state for item in judged},
        "seconds": result["seconds"], "wall": result["wall"],
    }


def main(out, where):
    report = {"started": datetime.now(UTC).isoformat(timespec="seconds"), "where": where, "steps": {}}
    steps = report["steps"]
    began = time.monotonic()
    start()
    report["emulator_ready_seconds"] = round(time.monotonic() - began, 2)
    report["emulator"] = docker("exec", "pulli-emulator", "aws-emulator", "--version").stdout.split("\n")[0]
    try:
        steps["deploy"] = {key: stage("deploy")[key] for key in ("seconds", "wall")}
        steps["unchanged"] = look()
        steps["expose"] = {key: stage("expose")[key] for key in ("buckets", "wall")}
        steps["after_change"] = look()
        steps["put_back"] = {key: stage("deploy")[key] for key in ("seconds", "wall")}
        steps["restored"] = look()
        report["emulator_memory"] = docker(
            "stats", "--no-stream", "--format", "{{.MemUsage}}", "pulli-emulator"
        ).stdout.strip()
    finally:
        out.write_text(json.dumps(report, indent=2) + "\n")
        stop()
    key = "s3-block-public-access on aws_s3_bucket.logs"
    states = [steps[name]["dots"][key] for name in ("unchanged", "after_change", "restored")]
    changes = [steps[name]["changed"] for name in ("unchanged", "after_change", "restored")]
    report["ok"] = states == ["holds", "open", "holds"] and changes == [False, True, False]
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1))
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
