from collections.abc import Sequence

import pytest

from pulli.intent import Bucket, Database, Key, Network, Required, Server, Subnets, Trail
from pulli.library import Library
from pulli.stages.details import (
    alias_in,
    archived_after,
    how_many,
    is_replica,
    isolated,
    not_covered,
    period,
    subnets_in,
)
from tests.builders import intent

BUCKET, NETWORK = Bucket(name="logs", purpose="logs"), Network(name="main", purpose="main")


@pytest.mark.parametrize(
    ("request_text", "kind", "count"),
    [
        ("Three app servers behind a firewall", "server", 3),
        ("2 private EC2 instances, t3.small each", "server", 2),
        ("A web server and two MySQL databases", "database", 2),
        ("A web server and two MySQL databases", "server", 1),
        ("One server for two databases", "server", 1),
        ("A server with 10 GB for instances of our app", "server", 1),
        ("Servers in two zones", "server", 1),
        ("Two groups for analysts", "group", 1),
    ],
)
def test_the_number_of_things_comes_from_the_words(request_text: str, kind: str, count: int) -> None:
    assert how_many(request_text, kind) == count


@pytest.mark.parametrize(
    ("request_text", "days"),
    [
        ("Move them to Glacier after 90 days and delete them after 7 years", 90),
        ("After six months the files go to cold storage", 180),
        ("Archive the files after a year", 365),
        ("An archive for invoices, deleted after 30 days", None),
        ("Archive logs, delete them after 30 days", None),
        ("After 30 days they are removed from the archive, never archived", None),
        ("Files in Glacier", None),
    ],
)
def test_files_move_to_glacier_when_the_words_say_so(request_text: str, days: int | None) -> None:
    assert archived_after(request_text) == days


@pytest.mark.parametrize(
    ("request_text", "alias"),
    [
        ("A key with the alias payments", "payments"),
        ('A key, alias "alias/Billing-2", for the billing app', "Billing-2"),
        ("Its alias is team/tokens.", "team/tokens"),
        ("A key with an alias for our app", None),
        ("A key", None),
    ],
)
def test_the_name_of_a_key_comes_from_the_words(request_text: str, alias: str | None) -> None:
    assert alias_in(request_text) == alias


@pytest.mark.parametrize(
    ("request_text", "subnets"),
    [
        ("A VPC with 3 public and 3 private subnets in three availability zones", (3, 3, 3)),
        ("Two public subnets, four private subnets", (2, 4, 2)),
        ("Public and private subnets in 3 AZs", (3, 3, 3)),
        ("A network with subnets in three zones", (1, 3, 3)),
        ("A public and a private subnet", None),
        ("A VPC with private subnets", None),
        ("A VPC with two private servers", None),
        ("Nine public subnets", (6, 2, 2)),
    ],
)
def test_the_subnets_come_from_the_words(request_text: str, subnets: tuple[int, int, int] | None) -> None:
    found = subnets_in(request_text)
    assert (found and (found.public, found.private, found.zones)) == subnets


@pytest.mark.parametrize(
    ("request_text", "alone"),
    [
        ("An isolated VPC for the lab", True),
        ("A network with no internet access", True),
        ("A VPC without an internet gateway", True),
        ("A network for the lab that is cut off from the internet", True),
        ("A private network for our servers", False),
        ("A VPC with an internet gateway", False),
    ],
)
def test_a_network_is_cut_off_only_when_the_words_say_so(request_text: str, alone: bool) -> None:
    assert isolated(request_text) == alone


def test_a_period_is_a_number_of_days() -> None:
    assert [period(text) for text in ("two weeks", "90-day rule", "a month", "soon")] == [14, 90, 30, None]
    assert is_replica("orders_replica")
    assert not is_replica("replicated orders")


SERVER = Server(name="web", purpose="web", open_to_internet=True)
DATABASE = Database(name="orders", purpose="orders")
TRAIL = Trail(name="calls", purpose="calls")


@pytest.mark.parametrize(
    ("request_text", "built", "left_out"),
    [
        ("A database with a read replica", [DATABASE], ["a read replica"]),
        ("A database, no read replica", [DATABASE], []),
        ("A VPC with a NAT gateway", [NETWORK], ["a NAT gateway"]),
        (
            "A bucket copied to another region with object lock",
            [BUCKET],
            ["a copy in another region", "a lock on the files"],
        ),
        ("Files go to Glacier", [BUCKET], ["a move to Glacier"]),
        ("Files go to Glacier after 9 days", [BUCKET.model_copy(update={"archives_after_days": 9})], []),
        ("API calls in CloudWatch", [TRAIL], ["CloudWatch Logs"]),
        ("A VPC with a security group", [NETWORK], ["a security group of its own"]),
        ("A server with a security group", [NETWORK, SERVER], []),
        ("A server that installs nginx when it starts", [SERVER], ["a script that installs software"]),
        ("A server, do not install anything on it", [SERVER], []),
        ("A key with the alias payments", [BUCKET], ["the alias payments"]),
        ("A key with the alias payments", [Key(name="pay", purpose="pay", alias="payments")], []),
        ("An isolated VPC with a website", [NETWORK, SERVER], ["a network without the internet"]),
        ("Nine public subnets in five zones", [NETWORK], ["9 public subnets", "5 zones"]),
        ("8 public subnets", [NETWORK], ["8 public subnets"]),
        ("Only 198.51.100.7 may connect", [SERVER], ["the address range 198.51.100.7"]),
        ("A VPC with the range 10.0.0.0/16", [NETWORK], []),
        ("Version 1.2.3.4.5 of our app", [SERVER], []),
    ],
)
def test_what_a_request_names_and_the_stack_lacks_is_said(
    request_text: str, built: Sequence[Required], left_out: list[str]
) -> None:
    assert not_covered(request_text, built) == left_out


def test_files_cannot_be_archived_after_they_are_gone() -> None:
    with pytest.raises(ValueError, match="before they are deleted"):
        Bucket(name="logs", purpose="logs", archives_after_days=30, expires_after_days=30)


def test_both_rules_about_the_age_of_files_stand_in_one_block(library: Library) -> None:
    part = Bucket(name="dumps", purpose="dumps", archives_after_days=45, expires_after_days=730)
    spec = intent().model_copy(update={"resources": (part,)})
    code = library.patterns.example(spec, part)
    assert code.count('"aws_s3_bucket_lifecycle_configuration"') == 1
    assert "days = 730" in code
    assert "days          = 45" in code
    assert any("and move objects to Glacier after 45 days" in item.title for item in library.patterns.of(spec, part))


def test_subnets_are_spread_over_the_zones(library: Library) -> None:
    part = Network(name="office", purpose="office", subnets=Subnets(public=3, private=4, zones=3))
    code = library.patterns.example(intent().model_copy(update={"resources": (part,)}), part)
    ranges = ["10.20.0.0", "10.20.1.0", "10.20.2.0", "10.20.10.0", "10.20.11.0", "10.20.12.0", "10.20.13.0"]
    assert all(code.count(f'"{item}/24"') == 1 for item in ranges)
    assert [code.count(f"names[{at}]") for at in range(3)] == [3, 2, 2]


def test_an_isolated_network_opens_again_for_a_public_server(library: Library) -> None:
    part = Network(name="office", purpose="office", isolated=True)
    alone = intent().model_copy(update={"resources": (part,)})
    shared = intent().model_copy(update={"resources": (part, SERVER)})
    assert "aws_internet_gateway" not in library.patterns.example(alone, part)
    assert "aws_internet_gateway" in library.patterns.example(shared, part)
