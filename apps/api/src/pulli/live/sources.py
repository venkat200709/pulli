import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html import unescape
from typing import Any
from urllib.parse import urlsplit
from xml.etree import ElementTree

from pulli.gate.comment import MARK
from pulli.library import Library
from pulli.live.matching import About, bulletin
from pulli.shapes import Frozen

MINUTE = 60
NEWEST = "cis-aws-7.1.0"
HUB = "cis-aws-5.0.0"
MAX_TITLE = 300
BOT = "github-actions[bot]"
GATE = re.compile(re.escape(MARK) + r"\r?\n### ((?:Not r|R)eady to merge.*|Not checked)")
GATES = 10
MOST_FOLDERS = 20
FOLDER = re.compile(r"^#### `([^`\r\n]{1,200})`\r?$", re.MULTILINE)
UNSEEN = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]+")
KIND = re.compile(r"\b(?:resource|data-source|data|ephemeral)/(aws_[a-z0-9_]+)")
HUB_ROW = re.compile(r"^\| \[\[([\w.]+)\][^|]*\| ([\d.]+) \|", re.MULTILINE)


class Item(Frozen):
    key: str
    title: str
    link: str
    published_at: datetime | None = None
    about: About = About()
    text: str = ""


class Unreadable(Exception):
    pass


@dataclass(frozen=True)
class Source:
    name: str
    title: str
    page: str
    url: str
    every: int
    read: Callable[[bytes, Library], list[Item]]
    links: tuple[str, ...]
    headers: Mapping[str, str] = field(default_factory=dict[str, str])
    most: int = 2_000_000
    standing: bool = False


def plain(text: str, most: int) -> str:
    said = UNSEEN.sub(" ", unescape(re.sub(r"<[^>]*>", " ", text)))
    return re.sub(r"\s+", " ", said).strip()[:most]


def safe(link: str, hosts: tuple[str, ...], instead: str) -> str:
    try:
        found = urlsplit(link.strip())
    except ValueError:
        return instead
    known = found.scheme == "https" and found.netloc in hosts and not re.search(r"[\s<>\"'\\]", link.strip())
    return link.strip()[:500] if known else instead


def _date(text: str | None) -> datetime | None:
    if not text:
        return None
    for shape in ("%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return min(datetime.strptime(text.strip(), shape), datetime.now(UTC))
        except ValueError:
            continue
    return None


def _json(body: bytes) -> Any:
    try:
        return json.loads(body)
    except (ValueError, RecursionError) as error:
        raise Unreadable("It sent something that is not JSON") from error


def aws_bulletins(body: bytes, library: Library) -> list[Item]:
    if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
        raise Unreadable("It sent a feed with its own definitions")
    try:
        root = ElementTree.fromstring(body)  # noqa: S314
    except ElementTree.ParseError as error:
        raise Unreadable("It sent something that is not a feed") from error
    found: list[Item] = []
    for item in root.findall("./channel/item")[:100]:
        title = plain(item.findtext("title") or "", MAX_TITLE)
        link = item.findtext("link") or ""
        if title:
            found.append(
                Item(
                    key=(item.findtext("guid") or link or title)[:300],
                    title=title,
                    link=link,
                    published_at=_date(item.findtext("pubDate")),
                    about=bulletin(title),
                    text=plain(item.findtext("description") or "", 3000),
                )
            )
    if not found:
        raise Unreadable("It sent a feed without any news")
    return found


def checkov(body: bytes, library: Library) -> list[Item]:
    release = _json(body)
    try:
        version = str(release["info"]["version"])
        files = release["releases"][version]
    except (KeyError, TypeError) as error:
        raise Unreadable("It did not name a version") from error
    return [
        _version(
            "checkov",
            "Checkov",
            version,
            f"https://pypi.org/project/checkov/{version}/",
            files[0]["upload_time_iso_8601"] if files else None,
        )
    ]


def _version(tool: str, name: str, version: str, link: str, at: str | None, notes: str = "") -> Item:
    if not re.fullmatch(r"\d+(\.\d+){1,3}", version):
        raise Unreadable("It named a version that Pulli cannot read")
    kinds = tuple(sorted(set(KIND.findall(notes))))
    lines = "\n".join(line.strip() for line in notes.splitlines() if KIND.search(line))
    return Item(
        key=version,
        title=f"{name} {version} is out",
        link=link,
        published_at=_date(at),
        about=About(tool=tool, version=version, kinds=kinds),
        text=lines[:6000],
    )


def aws_provider(body: bytes, library: Library) -> list[Item]:
    found: list[Item] = []
    try:
        for item in _json(body):
            if not item["draft"] and not item["prerelease"]:
                version = str(item["tag_name"]).removeprefix("v")
                name = "The AWS provider for Terraform"
                found.append(
                    _version("aws provider", name, version, item["html_url"], item["published_at"], item["body"] or "")
                )
    except (KeyError, TypeError) as error:
        raise Unreadable("It did not list any releases") from error
    if not found:
        raise Unreadable("It did not list any releases")
    return found


def _mapping(library: Library, whose: str, name: str, benchmark: str, now: dict[str, list[str]]) -> list[Item]:
    ours: dict[str, list[str]] = library.published[whose]["numbers"][benchmark]
    before = {str(number): sorted(found) for number, found in ours.items()}
    changed = tuple(number for number in dict.fromkeys([*before, *now]) if before.get(number) != now.get(number))
    if not changed:
        return []
    digest = hashlib.sha256(json.dumps([changed, [now.get(number) for number in changed]]).encode()).hexdigest()[:16]
    many = "1 number" if len(changed) == 1 else f"{len(changed)} numbers"
    title = f"{name} maps {many} of CIS v{benchmark.removeprefix('cis-aws-')} differently from the list that Pulli uses"
    about = About(benchmark=benchmark, numbers=changed)
    return [Item(key=digest, title=title, link=library.published[whose]["source"], about=about)]


def prowler(body: bytes, library: Library) -> list[Item]:
    said = _json(body)
    try:
        if NEWEST.removeprefix("cis-aws-") not in said["Name"]:
            raise Unreadable("Its list is for another version of the benchmark")
        now = {str(item["Id"]): sorted(map(str, item["Checks"])) for item in said["Requirements"]}
    except (KeyError, TypeError) as error:
        raise Unreadable("Its list has a new form") from error
    return _mapping(library, "prowler", "Prowler", NEWEST, now)


def security_hub(body: bytes, library: Library) -> list[Item]:
    now: dict[str, list[str]] = {}
    for control, number in HUB_ROW.findall(body.decode(errors="replace")):
        now.setdefault(number, []).append(control)
    if not now:
        raise Unreadable("Its list has a new form")
    return _mapping(
        library, "security_hub", "AWS Security Hub", HUB, {key: sorted(found) for key, found in now.items()}
    )


def gate_results(body: bytes, repository: str) -> list[Item]:
    found: list[Item] = []
    comments = _json(body)
    if not isinstance(comments, list):
        raise Unreadable("It did not list any comments")
    try:
        for item in comments:
            said = GATE.match(item["body"] or "")
            if said and item["user"]["login"] == BOT:
                pull = int(item["issue_url"].rsplit("/", 1)[1])
                found.append(
                    Item(
                        key=f"{item['id']} {item['updated_at']}",
                        title=plain(f"Pull request {pull}. {said[1]}", MAX_TITLE),
                        link=item["html_url"],
                        published_at=_date(item["updated_at"]),
                        about=About(repository=repository, folders=tuple(FOLDER.findall(item["body"]))[:MOST_FOLDERS]),
                    )
                )
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as error:
        raise Unreadable("Its list of comments has a new form") from error
    return found[:GATES]


def github_headers(token: str) -> dict[str, str]:
    return {"Accept": "application/vnd.github+json"} | ({"Authorization": f"Bearer {token}"} if token else {})


def gate_source(name: str, repository: str, token: str) -> Source:
    github = github_headers(token)
    return Source(
        name=f"gate:{name}",
        title=f"Gate of {repository}",
        page=f"https://github.com/{repository}/pulls",
        url=f"https://api.github.com/repos/{repository}/issues/comments?sort=updated&direction=desc&per_page=50",
        every=(5 if "Authorization" in github else 15) * MINUTE,
        read=lambda body, _: gate_results(body, repository),
        links=("github.com",),
        headers=github,
        most=10_000_000,
        standing=True,
    )


def sources(token: str = "") -> tuple[Source, ...]:
    github = github_headers(token)
    provider = "github.com/hashicorp/terraform-provider-aws"
    return (
        Source(
            name="aws-bulletins",
            title="AWS security bulletins",
            page="https://aws.amazon.com/security/security-bulletins/",
            url="https://aws.amazon.com/security/security-bulletins/rss/feed/",
            every=15 * MINUTE,
            read=aws_bulletins,
            links=("aws.amazon.com",),
        ),
        Source(
            name="checkov",
            title="Checkov releases",
            page="https://pypi.org/project/checkov/",
            url="https://pypi.org/pypi/checkov/json",
            every=30 * MINUTE,
            read=checkov,
            links=("pypi.org",),
            most=30_000_000,
        ),
        Source(
            name="aws-provider",
            title="Terraform AWS provider releases",
            page=f"https://{provider}/releases",
            url="https://api.github.com/repos/hashicorp/terraform-provider-aws/releases?per_page=5",
            every=30 * MINUTE,
            read=aws_provider,
            links=("github.com",),
            headers=github,
        ),
        Source(
            name="prowler",
            title="Prowler's control list",
            page="https://github.com/prowler-cloud/prowler",
            url="https://raw.githubusercontent.com/prowler-cloud/prowler/master/prowler/compliance/aws/cis_7.0_aws.json",
            every=24 * 60 * MINUTE,
            read=prowler,
            links=("pypi.org",),
            most=5_000_000,
            standing=True,
        ),
        Source(
            name="security-hub",
            title="AWS Security Hub's control list",
            page="https://docs.aws.amazon.com/securityhub/latest/userguide/cis-aws-foundations-benchmark.html",
            url="https://docs.aws.amazon.com/securityhub/latest/userguide/cis-aws-foundations-benchmark.md",
            every=24 * 60 * MINUTE,
            read=security_hub,
            links=("docs.aws.amazon.com",),
            standing=True,
        ),
    )
