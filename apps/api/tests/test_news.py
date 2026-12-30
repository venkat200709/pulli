import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from html import escape
from typing import Any

import httpx
import pytest
from sqlalchemy import delete, update

from pulli.gate.comment import MARK
from pulli.library import Library
from pulli.live.matching import About, Subject, bulletin, newer, why
from pulli.live.news import News, pause, touched
from pulli.live.rows import SignalRow, SourceRow
from pulli.live.sources import Unreadable, aws_bulletins, gate_source, plain, prowler, safe, security_hub, sources
from pulli.live.stacks import Facts
from pulli.live.summary import usable
from pulli.migrate import migrate
from pulli.models.base import ModelUnavailable
from pulli.store import Store
from tests.fakes import FakeModel
from tests.test_stacks import Desk
from tests.test_store import URL

HOME = "https://aws.amazon.com/security/security-bulletins/"
AT = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
SENTENCE = "Amazon S3 had an issue in the way that it checked the owner of a copied object."


def on_the_database(test: Any) -> Any:
    return pytest.mark.database(pytest.mark.xdist_group("database")(test))


def feed(*items: tuple[str, str], text: str = "A notice about object ownership") -> bytes:
    rows = "".join(
        f"<item><title>{escape(title)}</title><link>{escape(link)}</link><guid>{escape(link)}</guid>"
        f"<pubDate>{format_datetime(AT)}</pubDate><description>{escape(text)}</description></item>"
        for title, link in items
    )
    return f"<rss><channel><title>x</title>{rows}</channel></rss>".encode()


def stack(*kinds: str, engines: tuple[str, ...] = (), **tools: str) -> Subject:
    return Subject(
        facts=Facts(kinds=kinds, engines=engines, controls=()),
        tools=tools or {"checkov": "3.2.0", "aws provider": "6.1.0"},
        benchmark="cis-aws-7.1.0",
        numbers=("2.1.1",),
    )


@pytest.mark.parametrize(
    ("title", "services"),
    [
        ("Issue with Amazon S3 object ownership", ("Amazon S3",)),
        ("CVE-2026-1 - Issue in AWS KMS key policies", ("AWS KMS",)),
        ("Issue with the Amazon S3 Encryption Client for Java", ()),
        ("Issue with Mountpoint for Amazon S3", ()),
        ("Issue with AWS IAM Identity Center", ()),
        ("Issue with Amazon EC2 instance metadata", ("Amazon EC2",)),
        ("Issue with the Amazon EFS CSI Driver", ()),
        ("Unexpected behaviour in Amazon S3bucket", ()),
        ("Issue With IAM Supporting Multiple MFA Devices", ("AWS IAM",)),
        ("RDS PostgreSQL Updated to Address OpenSSL Vulnerability", ("Amazon RDS",)),
        ("Reported EKS IAM Authenticator Issue", ()),
        ("Unverified ownership of the default S3 bucket in the SageMaker Python SDK", ()),
    ],
)
def test_a_bulletin_names_a_service_or_none(title: str, services: tuple[str, ...]) -> None:
    assert bulletin(title).services == services


def test_a_bulletin_touches_only_stacks_that_use_the_service() -> None:
    about = bulletin("Issue with Amazon RDS for Oracle")
    assert about.engines == ("oracle",)
    assert why(about, stack("aws_db_instance", engines=("postgres",))) is None
    assert why(about, stack("aws_db_instance", engines=("oracle",))) == "It uses Amazon RDS"
    assert why(about, stack("aws_s3_bucket")) is None
    assert why(bulletin("Issue with Amazon S3"), stack("aws_s3_bucket")) == "It uses Amazon S3"


def test_a_version_touches_what_an_older_one_checked() -> None:
    checkov = About(tool="checkov", version="3.10.0")
    assert why(checkov, stack("aws_s3_bucket")) == "It was last checked with Checkov 3.2.0"
    assert why(checkov, stack("aws_s3_bucket", checkov="3.10.0")) is None
    notes = About(tool="aws provider", version="6.2.0", kinds=("aws_s3_bucket", "aws_vpc"))
    assert why(notes, stack("aws_s3_bucket")) == "The notes name aws_s3_bucket"
    assert why(notes, stack("aws_kms_key")) is None
    assert newer("6.10.0", "6.9.9") and not newer("6.9.9", "6.9.9")


def test_a_changed_mapping_touches_the_numbers_it_changed() -> None:
    about = About(benchmark="cis-aws-7.1.0", numbers=("2.1.1", "9.9"))
    assert why(about, stack("aws_s3_bucket")) == "It has a check for 2.1.1"
    assert why(About(benchmark="cis-aws-5.0.0", numbers=("2.1.1",)), stack("aws_s3_bucket")) is None


def test_text_from_a_feed_is_only_ever_plain_text(library: Library) -> None:
    title = "Issue <script>alert(1)</script> with \u202eAmazon\u200bS3 &amp; more"
    item = aws_bulletins(feed((title, "javascript:alert(1)")), library)[0]
    assert item.title == "Issue alert(1) with Amazon S3 & more"
    assert plain("a\n\n  b", 10) == "a b"


@pytest.mark.parametrize(
    "link",
    [
        "javascript:alert(1)",
        "http://aws.amazon.com/x",
        "https://aws.amazon.com.evil.test/x",
        "https://aws.amazon.com@evil.test/x",
        "https://evil.test/https://aws.amazon.com/",
        'https://aws.amazon.com/"onmouseover=x',
        "https://[aws.amazon.com/",
        "//aws.amazon.com/x",
    ],
)
def test_a_link_that_leads_somewhere_else_is_replaced(link: str) -> None:
    assert safe(link, ("aws.amazon.com",), HOME) == HOME
    assert safe(f"{HOME}one/", ("aws.amazon.com",), HOME) == f"{HOME}one/"


@pytest.mark.parametrize(
    "body", [b"", b"<html>down</html>", b"not xml", b'<!DOCTYPE a [<!ENTITY b "c">]><rss/>', b"<rss><channel/></rss>"]
)
def test_a_broken_feed_is_not_read_as_no_news(library: Library, body: bytes) -> None:
    with pytest.raises(Unreadable):
        aws_bulletins(body, library)


@pytest.mark.parametrize("body", [b"[]", b"{}", b"null", b'{"Name": "7.1", "Requirements": 3}', b"[" * 100_000])
@pytest.mark.parametrize("name", ["checkov", "aws-provider", "prowler"])
def test_an_answer_in_a_new_form_is_told_as_trouble(library: Library, name: str, body: bytes) -> None:
    source = next(source for source in sources() if source.name == name)
    with pytest.raises(Unreadable):
        source.read(body, library)


def test_a_control_list_is_compared_with_the_one_in_use(library: Library) -> None:
    ours = library.published["prowler"]["numbers"]["cis-aws-7.1.0"]
    rows = [{"Id": number, "Checks": list(checks)} for number, checks in ours.items()]
    said = {"Name": "CIS v7.1.0", "Requirements": rows}
    assert prowler(json.dumps(said).encode(), library) == []
    rows[0]["Checks"] = ["another_check"]
    found = prowler(json.dumps(said).encode(), library)
    assert found[0].about.numbers == (str(rows[0]["Id"]),) and "1 number" in found[0].title
    with pytest.raises(Unreadable):
        security_hub(b"# A page without the table", library)


def remark(pull: int, text: str, author: str = "github-actions[bot]", **more: Any) -> dict[str, Any]:
    return {
        "id": pull,
        "body": text,
        "user": {"login": author},
        "issue_url": f"https://api.github.com/repos/team/shop/issues/{pull}",
        "html_url": f"https://github.com/team/shop/pull/{pull}#issuecomment-{pull}",
        "updated_at": "2026-12-21T09:00:00Z",
    } | more


def test_only_the_gate_itself_speaks_for_the_gate(library: Library) -> None:
    gate = gate_source("aaaa-aaaa", "team/shop", "secret")
    blocked = f"{MARK}\n### Not ready to merge. 3 of 25 checks are open\n\n#### `stacks/shop`\n\nMore\n#### `.`"
    listed = [
        remark(4, blocked),
        remark(5, blocked, author="somebody"),
        remark(6, f"Look:\n{blocked}"),
        remark(7, f"{MARK}\n### Nothing to check. No Terraform changed\n"),
        remark(8, blocked, html_url="https://evil.test/"),
    ]
    found = gate.read(json.dumps(listed).encode(), library)
    assert [item.title for item in found] == [
        "Pull request 4. Not ready to merge. 3 of 25 checks are open",
        "Pull request 8. Not ready to merge. 3 of 25 checks are open",
    ]
    assert (found[0].about.repository, found[0].about.folders) == ("team/shop", ("stacks/shop", "."))
    assert safe(found[1].link, gate.links, gate.page) == "https://github.com/team/shop/pulls"
    assert gate.headers["Authorization"] == "Bearer secret" and gate.every == 300
    for body in (b"{}", b"null", b"[3]", b'[{"id": 1}]'):
        with pytest.raises(Unreadable):
            gate.read(body, library)


def test_a_summary_is_one_plain_sentence_without_a_verdict() -> None:
    assert usable(SENTENCE) == SENTENCE
    assert usable(SENTENCE.removesuffix(".")) == SENTENCE
    for bad in (
        "Too short.",
        f"{SENTENCE} {SENTENCE}",
        "This is a critical issue in the way that Amazon S3 checks the owner.",
        "You should update the client library that is used with Amazon S3.",
        "Read more about this on https://evil.test before the end of the day.",
        "Amazon S3 had **an issue** in the way it checked the owner of objects.",
        "Write to someone@evil.test to learn more about this issue in S3.",
        SENTENCE * 5,
    ):
        assert usable(bad) is None, bad


def test_a_source_that_is_down_is_asked_less_and_less_often() -> None:
    source = sources()[0]
    waits = [pause(source, failures).total_seconds() for failures in (1, 2, 3, 9)]
    assert waits == [60, 120, 240, 900]


def test_a_token_goes_to_github_only() -> None:
    with_token = {source.name for source in sources("secret") if "Authorization" in source.headers}
    assert with_token == {"aws-provider"}
    assert all("Authorization" not in source.headers for source in sources())


class Web:
    def __init__(self) -> None:
        self.bodies: dict[str, Any] = {}
        self.asked: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        body = self.bodies.get(request.url.host, 503)
        if isinstance(body, Exception):
            raise body
        if isinstance(body, int):
            return httpx.Response(body, headers={"location": "http://169.254.169.254/"})
        if request.headers.get("if-none-match") == '"one"':
            return httpx.Response(304)
        return httpx.Response(200, content=body, headers={"etag": '"one"'})


class Room(Desk):
    def __init__(self, store: Store, library: Library, index: Any, kolam: Any) -> None:
        super().__init__(store, library, index, kolam)
        self.web = Web()
        self.news = News(store, library, sources()[:1], transport=httpx.MockTransport(self.web))

    def says(self, *items: tuple[str, str], **more: Any) -> None:
        self.web.bodies["aws.amazon.com"] = feed(*items, **more)

    async def soon(self) -> None:
        async with self.store.session.begin() as session:
            await session.execute(update(SourceRow).values(next_at=datetime.now(UTC) - timedelta(seconds=1)))

    async def round(self, *answers: str | Exception) -> FakeModel:
        await self.soon()
        model = FakeModel(*answers)
        await self.news.round(self.stacks, model)
        return model

    async def source(self) -> SourceRow:
        return (await self.news.known())["aws-bulletins"]


@pytest.fixture
async def room(library: Library, index: Any, kolam: Any) -> AsyncIterator[Room]:
    migrate(URL)
    store = Store(URL)
    async with store.session.begin() as session:
        await session.execute(delete(SignalRow))
        await session.execute(delete(SourceRow))
    yield Room(store, library, index, kolam)
    await store.close()


@on_the_database
async def test_a_new_item_appears_once_with_its_date_and_what_it_touches(room: Room) -> None:
    mine = await room.stacks.save(await room.finished())
    room.says(("Issue with Amazon S3 ownership", f"{HOME}one/"), ("Issue with AWS Glue", f"{HOME}two/"))
    await room.round(json.dumps({"sentence": SENTENCE}))
    signals = {signal.title: signal for signal in await room.news.signals()}
    first = signals["Issue with Amazon S3 ownership"]
    assert (first.published_at, first.link, first.summary) == (AT, f"{HOME}one/", SENTENCE)
    assert signals["Issue with AWS Glue"].summary is None
    row = await room.stacks.get(mine)
    assert row
    about = [About.model_validate(signals[title].facts) for title in signals]
    assert [len(touched(room.library, item, [row])) for item in about].count(1) == 1
    await room.round()
    assert room.web.asked[-1].headers["if-none-match"] == '"one"'
    assert len(await room.news.signals()) == 2


@on_the_database
async def test_only_the_title_link_date_and_summary_are_kept(room: Room) -> None:
    await room.stacks.save(await room.finished())
    text = "A long notice that belongs to its author"
    room.says(("Issue with Amazon S3 ownership", f"{HOME}one/"), text=text)
    model = await room.round(json.dumps({"sentence": SENTENCE}))
    assert text in model.prompts[0].user
    kept = (await room.news.signals())[0]
    assert text not in json.dumps({name: str(getattr(kept, name)) for name in SignalRow.__table__.columns.keys()})  # noqa: SIM118


@on_the_database
@pytest.mark.parametrize("trouble", [503, 302, b"<html>down</html>", httpx.ConnectTimeout("slow"), b"x" * 2_100_000])
async def test_a_source_that_is_down_keeps_its_last_good_news(room: Room, trouble: Any) -> None:
    room.says(("Issue with Amazon S3 ownership", f"{HOME}one/"))
    await room.round(ModelUnavailable("off"))
    worked = await room.source()
    async with room.store.session.begin() as session:
        await session.execute(update(SourceRow).values(marks={}))
    room.web.bodies["aws.amazon.com"] = trouble
    await room.round(ModelUnavailable("off"))
    now = await room.source()
    assert now.trouble and now.failures == 1
    assert now.worked_at == worked.worked_at and now.checked_at != worked.checked_at
    assert len(await room.news.signals()) == 1
    assert {request.url.host for request in room.web.asked} == {"aws.amazon.com"}
    room.says(("Issue with Amazon S3 ownership", f"{HOME}one/"))
    await room.round(ModelUnavailable("off"))
    assert (await room.source()).trouble is None


@on_the_database
async def test_a_model_that_keeps_giving_verdicts_is_asked_three_times(room: Room) -> None:
    await room.stacks.save(await room.finished())
    room.says(("Issue with Amazon S3 ownership", f"{HOME}one/"))
    verdict = json.dumps({"sentence": "This is a critical issue that you must fix immediately in Amazon S3."})
    asked = [len((await room.round(*[verdict] * 3)).prompts) for _ in range(4)]
    assert asked == [1, 1, 1, 0]
    assert (await room.news.signals())[0].summary is None


@on_the_database
async def test_nothing_is_asked_when_no_saved_stack_is_affected(room: Room) -> None:
    room.says(("Issue with AWS Glue", f"{HOME}two/"))
    assert not (await room.round()).prompts
