import json
import platform
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

HOST = "http://127.0.0.1:11434"
MODEL = "qwen2.5-coder:7b"
OPTIONS = {"num_ctx": 8192, "num_predict": 2048, "temperature": 0.2, "seed": 7}
SYSTEM = (
    "You write Terraform for AWS with the hashicorp/aws provider, version 6. "
    "Return one HCL code block and nothing else. "
    "Leave out the terraform and provider blocks. Do not use modules, provisioners or placeholders."
)
PROMPTS = {
    "log-bucket": "A private bucket for app logs.",
    "invoice-bucket": "A bucket for customer invoices that keeps old versions and that nobody outside the account can read.",
    "orders-database": "A Postgres database for orders in a private network.",
    "web-server": "A web server reachable over HTTPS, with SSH only from the office network 203.0.113.0/24.",
    "audit-trail": "A record of every API call in the account, stored in an encrypted bucket.",
}


def call(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(HOST + path, data, {"Content-Type": "application/json"})
    return urllib.request.urlopen(request, timeout=1800)


def generate(prompt):
    body = {"model": MODEL, "system": SYSTEM, "prompt": prompt, "truncate": False, "options": OPTIONS}
    started = time.monotonic()
    first = None
    text = ""
    with call("/api/generate", body) as response:
        for line in response:
            event = json.loads(line)
            if "error" in event:
                raise RuntimeError(event["error"])
            if event["response"] and first is None:
                first = time.monotonic() - started
            text += event["response"]
            if event["done"]:
                return text, first, time.monotonic() - started, event


def prompt_speed():
    words = " ".join(f"control {number} says block public access" for number in range(260))
    body = {
        "model": MODEL, "prompt": words, "truncate": False, "stream": False,
        "options": {**OPTIONS, "num_predict": 1},
    }
    with call("/api/generate", body) as response:
        event = json.load(response)
    rate = event["prompt_eval_count"] / event["prompt_eval_duration"] * 1e9
    return {"prompt_tokens": event["prompt_eval_count"], "tokens_per_second": round(rate, 1)}


def refuses_long_prompts():
    body = {
        "model": MODEL, "prompt": "bucket " * (OPTIONS["num_ctx"] + 500), "truncate": False,
        "stream": False, "options": {**OPTIONS, "num_predict": 1},
    }
    try:
        with call("/api/generate", body) as response:
            return {"refused": False, "prompt_tokens_kept": json.load(response)["prompt_eval_count"]}
    except urllib.error.HTTPError as error:
        return {"refused": True, "status": error.code, "message": json.load(error)["error"]}


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    with call("/api/version") as response:
        version = json.load(response)["version"]
    with call("/api/tags") as response:
        digest = next(item["digest"] for item in json.load(response)["models"] if item["name"] == MODEL)
    report = {
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "where": sys.argv[2], "machine": platform.platform(), "ollama": version,
        "model": MODEL, "digest": digest, "options": OPTIONS, "system": SYSTEM,
        "long_prompt": refuses_long_prompts(), "prompt_speed": prompt_speed(), "runs": [],
    }
    for name, prompt in PROMPTS.items():
        text, first, total, event = generate(prompt)
        blocks = re.findall(r"```(?:hcl|terraform)?\n(.*?)```", text, re.DOTALL)
        folder = out / "generated" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "main.tf").write_text("\n".join(blocks) or text)
        report["runs"].append({
            "name": name, "prompt": prompt, "code_blocks": len(blocks), "stopped": event["done_reason"],
            "prompt_tokens": event["prompt_eval_count"], "output_tokens": event["eval_count"],
            "seconds_to_first_token": round(first, 2), "seconds": round(total, 1),
            "tokens_per_second": round(event["eval_count"] / event["eval_duration"] * 1e9, 2),
        })
        (out / "model.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
