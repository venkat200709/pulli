import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as xml
from datetime import UTC, datetime
from pathlib import Path


def bulletins(body):
    items = xml.fromstring(body).findall("./channel/item")
    newest = max(items, key=lambda item: datetime.strptime(item.findtext("pubDate"), "%a, %d %b %Y %H:%M:%S %z"))
    return {"items": len(items), "newest": newest.findtext("title"), "published": newest.findtext("pubDate")}


def pypi(body):
    release = json.loads(body)
    version = release["info"]["version"]
    return {"newest": version, "published": release["releases"][version][0]["upload_time_iso_8601"]}


def github_release(body):
    release = json.loads(body)
    return {"newest": release["tag_name"], "published": release["published_at"]}


def prowler(body):
    framework = json.loads(body)
    return {"newest": framework["Name"], "items": len(framework["Requirements"])}


def security_hub(body):
    rows = re.findall(r"^\| \[\[([\w.]+)\][^|]*\| ([^|]+) \|", body.decode(), re.MULTILINE)
    current = [control for control, requirement in rows if not requirement.startswith("Not supported")]
    return {"newest": "CIS v5.0.0", "items": len(current)}


def pulls(body):
    return {"items": len(json.loads(body))}


GITHUB = {"Accept": "application/vnd.github+json"}
if os.environ.get("GITHUB_TOKEN"):
    GITHUB["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"

FEEDS = {
    "aws-bulletins": ("https://aws.amazon.com/security/security-bulletins/rss/feed/", {}, bulletins),
    "checkov": ("https://pypi.org/pypi/checkov/json", {}, pypi),
    "aws-provider": (
        "https://api.github.com/repos/hashicorp/terraform-provider-aws/releases/latest", GITHUB, github_release,
    ),
    "prowler-controls": (
        "https://raw.githubusercontent.com/prowler-cloud/prowler/master/prowler/compliance/aws/cis_7.0_aws.json",
        {}, prowler,
    ),
    "security-hub-controls": (
        "https://docs.aws.amazon.com/securityhub/latest/userguide/cis-aws-foundations-benchmark.md", {}, security_hub,
    ),
    "pull-requests": ("https://api.github.com/repos/venkat200709/pulli/pulls?state=all", GITHUB, pulls),
}


def fetch(url, headers):
    request = urllib.request.Request(url, headers={"User-Agent": "pulli", **headers})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.headers, response.read(), round(time.monotonic() - started, 2)
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read(), round(time.monotonic() - started, 2)


def probe(url, headers, read):
    try:
        status, received, body, seconds = fetch(url, headers)
    except OSError as error:
        return {"ok": False, "error": str(error)}
    if status != 200:
        return {"ok": False, "status": status, "seconds": seconds}
    result = {"ok": True, "status": status, "seconds": seconds, "bytes": len(body), **read(body)}
    marks = {"If-None-Match": received["ETag"], "If-Modified-Since": received["Last-Modified"]}
    marks = {name: value for name, value in marks.items() if value}
    result["conditional_request"] = fetch(url, {**headers, **marks})[0] if marks else "not offered"
    return result


def main(out, where):
    report = {"fetched": datetime.now(UTC).isoformat(timespec="seconds"), "where": where, "feeds": {}}
    for name, (url, headers, read) in FEEDS.items():
        report["feeds"][name] = {"url": url, **probe(url, headers, read)}
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["feeds"], indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
