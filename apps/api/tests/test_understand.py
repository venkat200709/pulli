from typing import Any

import pytest

from pulli.events import IntentAsked, IntentOutside, IntentRead
from pulli.stages.notice import Beyond
from pulli.stages.understand import Reading, _as_said, answered, interpret, region_in, sure
from tests.fakes import BUCKET, READING


def read(request: str, **changes: Any) -> IntentRead | IntentAsked | IntentOutside:
    given = {**READING, "buckets": [{**BUCKET, **changes.pop("bucket", {})}], **changes}
    return interpret(request, Reading.model_validate(given), "us-east-1")


def thing(kind: str, name: str, purpose: str = "", online: bool = False) -> dict[str, Any]:
    return {"kind": kind, "name": name, "purpose": purpose or name, "open_to_internet": online}


def parts(request: str, *things: dict[str, Any], **changes: Any) -> dict[str, Any]:
    found = spec(request, others=list(things), **{"buckets": [], **changes})
    return {item.address: item for item in found.resources}


def spec(request: str, **changes: Any) -> Any:
    found = read(request, **changes)
    assert isinstance(found, IntentRead)
    return found.intent


def assumed(request: str, **changes: Any) -> set[str]:
    return {item.field for item in spec(request, **changes).assumptions}


def test_what_was_not_said_becomes_an_assumption() -> None:
    fields = {"region", "sensitivity", "logs.keeps_versions", "logs.expires_after_days", "exposure"}
    assert assumed("A bucket for app logs", readers="not_said") == fields


def test_what_was_said_is_not_an_assumption() -> None:
    said = "A private bucket in Mumbai for confidential logs that keeps old versions for 90 days"
    bucket = {"keeps_old_versions": True, "deletes_after_days": 90}
    found = spec(said, bucket=bucket)
    assert found.assumptions == ()
    assert (found.region, found.resources[0].keeps_versions, found.resources[0].expires_after_days) == (
        "ap-south-1",
        True,
        90,
    )


@pytest.mark.parametrize(
    ("words", "assumes"),
    [
        ("nothing is ever deleted", False),
        ("do not delete anything", False),
        ("keep them forever", False),
        ("nobody outside may read them, delete old ones", True),
    ],
)
def test_files_that_must_stay_are_not_an_assumption(words: str, assumes: bool) -> None:
    assert ("logs.expires_after_days" in assumed(f"A bucket for app logs, {words}")) == assumes


@pytest.mark.parametrize("words", ["customer invoices", "patient scans", "payroll exports"])
def test_private_matters_are_confidential_even_when_the_model_misses_it(words: str) -> None:
    assert spec(f"A bucket for {words}", sensitivity="internal").sensitivity == "confidential"


def test_a_job_the_request_never_mentions_is_dropped() -> None:
    found = spec("A bucket for app logs", bucket={"keeps_old_versions": True, "deletes_after_days": 30})
    assert (found.resources[0].keeps_versions, found.resources[0].expires_after_days) == (False, None)


@pytest.mark.parametrize(
    ("request_text", "region"),
    [("in eu-west-3 please", "eu-west-3"), ("for our London office", "eu-west-2"), ("for ukulele songs", None)],
)
def test_the_region_comes_from_the_words(request_text: str, region: str | None) -> None:
    assert region_in(request_text) == region


def test_what_pulli_does_not_build_gets_a_plain_message() -> None:
    request = "A Lambda function and an SQS queue"
    found = read(request, buckets=[], others=[thing("something_else", "lambda queue")])
    assert isinstance(found, IntentOutside)
    assert found.outside.message.startswith("This asks for a function and a queue, and it does not say enough")


def test_what_pulli_cannot_write_beside_a_bucket_is_named_and_does_not_stop_the_bucket() -> None:
    found = spec("A bucket, a Lambda function and an SQS queue", others=[thing("something_else", "lambda queue")])
    assert [item.address for item in found.resources] == ["aws_s3_bucket.logs"]
    assert found.left_out == ("a function", "a queue")


@pytest.mark.parametrize(
    ("request_text", "given", "needs"),
    [
        ("A DynamoDB table for carts", thing("database", "carts"), ("a DynamoDB table",)),
        ("An Aurora database for carts", thing("database", "carts"), ("an Aurora cluster",)),
        ("A Kubernetes cluster for the shop", thing("server", "shop", "kubernetes cluster"), ("containers",)),
        ("An Aurora cluster with MySQL", thing("database", "carts"), ("an Aurora cluster",)),
        ("A small Lightsail server", thing("server", "blog"), ("a Lightsail instance",)),
        ("An Elastic Beanstalk environment", thing("server", "web"), ("an Elastic Beanstalk environment",)),
    ],
)
def test_a_thing_under_the_wrong_name_is_still_outside(
    request_text: str, given: dict[str, Any], needs: tuple[str, ...]
) -> None:
    found = read(request_text, buckets=[], others=[given])
    assert isinstance(found, IntentOutside)
    assert found.outside.needs == needs


def test_a_thing_nobody_mentioned_is_dropped() -> None:
    found = spec("A bucket for app logs", others=[thing("database", "orders"), thing("something_else", "queue")])
    assert [item.address for item in found.resources] == ["aws_s3_bucket.logs"]


def test_a_web_server_and_its_database_share_an_added_network() -> None:
    request = "A public web server and a MySQL database for orders"
    given = (thing("server", "web", "public shop", online=True), thing("database", "orders", "MySQL for orders"))
    found = spec(request, buckets=[], others=list(given))
    assert [item.address for item in found.resources] == ["aws_vpc.main", "aws_instance.web", "aws_db_instance.orders"]
    assert {item.field for item in found.assumptions} >= {"main"}
    jobs = {duty.address: [] for part in found.resources for duty in found.duties(part)}
    for duty in (duty for part in found.resources for duty in found.duties(part)):
        jobs[duty.address].append(str(duty.job))
    assert jobs == {
        "aws_instance.web": ["answer HTTPS from the internet"],
        "aws_db_instance.orders": [
            "run mysql",
            "accept connections on port 3306 from aws_instance.web and not from the internet",
        ],
    }


def test_a_server_opens_only_when_the_words_say_so_too() -> None:
    found = parts("A server for nightly jobs", thing("server", "jobs", online=True))
    assert found["aws_instance.jobs"].open_to_internet is False


def test_a_named_network_is_used_and_not_doubled() -> None:
    found = parts("A VPC with a server in it", thing("server", "app"), thing("network", "office"))
    assert list(found) == ["aws_vpc.office", "aws_instance.app"]


def test_the_bucket_for_an_audit_trail_becomes_part_of_the_trail() -> None:
    bucket = {**BUCKET, "name": "audit_logs", "purpose": "API call records", "deletes_after_days": 365}
    found = parts("Record all API calls and keep them for a year", thing("audit_trail", "audit"), buckets=[bucket])
    assert list(found) == ["aws_cloudtrail.audit"]
    assert found["aws_cloudtrail.audit"].expires_after_days == 365


@pytest.mark.parametrize(
    ("words", "days"),
    [("for a year", 365), ("for 90 days", 90), ("for six months", 180), ("a 2-week history", 14), ("for ever", None)],
)
def test_a_trail_without_a_bucket_still_knows_how_long_to_keep_its_records(words: str, days: int | None) -> None:
    found = parts(f"Record all API calls and keep them {words}", thing("audit_trail", "audit"))
    assert found["aws_cloudtrail.audit"].expires_after_days == days


def test_a_name_that_belongs_to_the_account_is_not_taken_twice() -> None:
    bucket = {**BUCKET, "name": "account"}
    rules = thing("password_policy", "rules")
    assert [item.name for item in parts("Files and password rules", rules, buckets=[bucket]).values()] == [
        "account_2",
        "account",
    ]


def test_what_pulli_does_not_build_is_named_and_not_dropped_in_silence() -> None:
    server = thing("server", "web")
    extra = [thing("something_else", "waf"), thing("something_else", "backup_vault")]
    found = spec("A public web server behind a WAF", buckets=[], others=[server, *extra])
    assert [item.name for item in found.resources] == ["main", "web"]
    assert found.left_out == ("waf",)


@pytest.mark.parametrize(
    ("words", "refused"),
    [
        ("in one zone and easy to delete", ("one zone", "easy deletion")),
        ("in a single availability zone, without deletion protection", ("one zone", "easy deletion")),
        ("single-AZ, no encryption", ("one zone", "no encryption")),
        ("with no encryption key of our own", ()),
        ("that must not run in one zone or be easily deleted", ()),
        ("that keeps running when one server fails", ()),
    ],
)
def test_a_wish_that_the_checks_forbid_is_named_as_left_out(words: str, refused: tuple[str, ...]) -> None:
    found = spec(f"A MySQL database for a test shop, {words}", buckets=[], others=[thing("database", "shop")])
    assert found.left_out == refused


def test_a_bucket_has_no_zone_to_leave_out() -> None:
    assert spec("A bucket in one zone").left_out == ()


def test_a_part_that_the_words_do_not_support_is_named_as_left_out() -> None:
    things = [thing("server", "app"), thing("audit_trail", "app-journal"), thing("database", "orders")]
    found = spec("A server for our app with a journal", buckets=[], others=things)
    assert [item.name for item in found.resources] == ["main", "app"]
    assert found.left_out == ("app journal",)


def test_a_setting_of_a_part_is_not_called_left_out() -> None:
    bucket = {**BUCKET, "name": "press_photos", "purpose": "press photos"}
    encryption = thing("encryption_key", "press_photos_encryption")
    found = spec("A bucket for press photos, encrypted with a key", buckets=[bucket], others=[encryption])
    assert found.left_out == ()


@pytest.mark.parametrize("words", ["encrypted with AES256", "with AES-256 encryption", "using SSE-S3"])
def test_a_request_for_aes256_is_overruled_and_the_page_says_so(words: str) -> None:
    assert spec(f"A bucket for press photos, {words}").left_out == ("AES256 instead of a KMS key",)
    logs = {**BUCKET, "name": "logs", "purpose": "S3 access logs"}
    assert spec(f"A bucket for S3 access logs, {words}", buckets=[logs]).left_out == ()


def test_a_server_may_use_the_bucket_beside_it_but_not_one_for_access_logs() -> None:
    logs = {**BUCKET, "name": "logs", "purpose": "S3 access logs"}
    request = "A server that stores uploads in a private bucket, and a bucket for its S3 access logs"
    uploads = {**BUCKET, "name": "uploads", "purpose": "uploads"}
    found = spec(request, buckets=[uploads, logs], others=[thing("server", "app")])
    server = next(part for part in found.resources if part.type == "aws_instance")
    assert server.stores_in == ("uploads",)
    assert f"{server.name}.stores_in" in {item.field for item in found.assumptions}
    assert found.left_out == ()


def test_only_a_stack_with_several_servers_assumes_who_reaches_the_database() -> None:
    def assumed(*names: str) -> bool:
        servers = [thing("server", name) for name in names]
        found = spec("Servers and a database", buckets=[], others=[*servers, thing("database", "orders")])
        return "orders.reached_by" in {item.field for item in found.assumptions}

    assert assumed("web", "jobs")
    assert not assumed("web")


def test_a_server_with_open_ssh_stays_closed_and_the_page_says_why() -> None:
    found = spec("A Linux server with SSH open for remote work", buckets=[], others=[thing("server", "work")])
    reasons = {item.field: item.because for item in found.assumptions}
    assert "SSH" in reasons["work.open_to_internet"]


def test_two_servers_that_share_a_folder_get_one_folder() -> None:
    things = [thing("server", "app"), thing("shared_folder", "shared-folder")]
    found = spec("Two private app servers that share a folder", buckets=[], others=things)
    assert [item.name for item in found.resources] == ["main", "app", "app_2", "shared_folder"]


def test_a_group_or_role_that_the_model_missed_is_built_all_the_same() -> None:
    found = spec("A testers group that may read the bucket nightly-builds, with three members", buckets=[BUCKET])
    assert [(item.address, item.purpose) for item in found.resources] == [
        ("aws_iam_group.testers", "that may read the bucket nightly-builds")
    ]
    assert found.left_out == ("its users",)
    role = spec("A bucket for app logs and a role for our importer that adds files", others=[])
    assert [item.address for item in role.resources] == ["aws_s3_bucket.logs", "aws_iam_role.role"]
    assert [item.address for item in spec("Logs have an important role in our audits").resources] == [
        "aws_s3_bucket.logs"
    ]
    for words in ("A bucket for logs of a security group", "A bucket for a group of websites"):
        assert [item.address for item in spec(words).resources] == ["aws_s3_bucket.logs"]
    server = parts("A server with a role that may read our old bucket", thing("server", "app"))
    assert list(server) == ["aws_vpc.main", "aws_instance.app"]


def test_a_trail_uses_its_own_key_and_no_second_one() -> None:
    things = [thing("audit_trail", "calls"), thing("encryption_key", "calls_key")]
    assert list(parts("An audit trail, encrypted with a KMS key", *things)) == ["aws_cloudtrail.calls"]


def test_a_trail_that_the_model_took_for_a_bucket_is_built_all_the_same() -> None:
    logs = [{**BUCKET, "name": "cloudtrail_logs", "purpose": "CloudTrail logs"}]
    assert [item.type for item in spec("CloudTrail for all regions", buckets=logs).resources] == ["aws_cloudtrail"]
    kept = spec("A bucket for the CloudTrail logs of our group", buckets=logs)
    assert [item.type for item in kept.resources] == ["aws_s3_bucket"]
    assert kept.left_out == ("a trail in CloudTrail",)


def test_details_reach_the_parts_they_belong_to() -> None:
    bucket = {**BUCKET, "deletes_after_days": 365}
    request = "Logs that move to Glacier after 30 days and are deleted after a year"
    assert spec(request, buckets=[bucket]).resources[0].archives_after_days == 30
    named = [thing("something_else", "glacier_transfer")]
    assert spec(request, buckets=[bucket], others=named).left_out == ()
    late = spec(
        "Logs that move to Glacier after 30 days and are deleted after a week",
        buckets=[{**BUCKET, "deletes_after_days": 7}],
    )
    assert (late.resources[0].archives_after_days, late.left_out) == (None, ("a move to Glacier",))
    replica = parts("A Postgres database and a read replica", thing("database", "orders"), thing("database", "replica"))
    assert list(replica) == ["aws_vpc.main", "aws_db_instance.orders"]
    keys = parts("A key with the alias tokens", thing("encryption_key", "tokens"))
    assert keys["aws_kms_key.tokens"].alias == "tokens"
    given = "A key for backups that account 111122223333 may use, and one more for tokens"
    shared = parts(given, thing("encryption_key", "backups"), thing("encryption_key", "tokens"))
    assert [item.used_by for item in shared.values()] == [("111122223333",), ()]
    networks = parts("An isolated VPC with 3 private subnets in 3 zones", thing("network", "lab"))
    assert (networks["aws_vpc.lab"].isolated, networks["aws_vpc.lab"].subnets.private) == (True, 3)


def test_the_names_of_buckets_in_a_request_are_kept() -> None:
    def named(request: str) -> tuple[str, ...]:
        return spec(f"A group for analysts. {request}", others=[thing("group", "analysts")]).named_buckets

    assert "sales-reports" in named("They read the bucket sales-reports")
    assert {"archive", "old-sales"} <= set(named("They read the archive bucket and old-sales"))
    assert "photos" in named('They read the bucket called "photos"')


@pytest.mark.parametrize(
    ("request_text", "built"),
    [
        ("A group for analysts that may only read the bucket sales-reports", ["analysts"]),
        ("A group for analysts that may read our old sales bucket", ["analysts"]),
        ("A bucket for sales reports, and a group for analysts that may read the bucket", ["logs", "analysts"]),
        ("Storage for sales reports, and a group for analysts that may read it", ["logs", "analysts"]),
    ],
)
def test_a_bucket_that_already_exists_is_not_built_again(request_text: str, built: list[str]) -> None:
    found = spec(request_text, others=[thing("group", "analysts")])
    assert [item.name for item in found.resources] == built


def test_a_group_that_reads_a_bucket_is_not_asked_for_an_account_number() -> None:
    request = "Storage for sales reports, and a group for analysts that may read it"
    found = spec(request, others=[thing("group", "analysts")], readers="named_others")
    assert "exposure" not in {item.field for item in found.assumptions}


def test_a_key_for_a_bucket_is_that_buckets_own_key() -> None:
    given = {"buckets": [BUCKET]}
    own = parts("A bucket for logs encrypted with our own KMS key", thing("encryption_key", "logs_key"), **given)
    assert list(own) == ["aws_s3_bucket.logs"]
    assert own["aws_s3_bucket.logs"].own_key is True
    apart = parts("A bucket for logs, and a KMS key to sign releases", thing("encryption_key", "signing"), **given)
    assert list(apart) == ["aws_s3_bucket.logs", "aws_kms_key.signing"]


def test_a_named_account_becomes_a_reader_only_when_the_request_holds_its_number() -> None:
    bucket = {"read_by_accounts": ["111122223333", "999999999999", "partner"]}
    found = spec("Logs that account 111122223333 can read", bucket=bucket, readers="named_others")
    assert found.resources[0].read_by == ("111122223333",)
    assert "exposure" not in {item.field for item in found.assumptions}


def test_readers_without_an_account_number_stay_outside_and_the_page_says_so() -> None:
    found = spec("Logs that our partner can read", readers="named_others")
    said = next(item.because for item in found.assumptions if item.field == "exposure")
    assert "12-digit" in said


def test_a_bucket_for_access_logs_cannot_have_its_own_key() -> None:
    found = spec("A bucket for S3 access logs of confidential files", bucket={"purpose": "S3 access logs"})
    assert [duty.job.kind for duty in found.duties(found.resources[0])] == ["stays_private", "receives_access_logs"]


def test_names_are_unique_across_kinds() -> None:
    found = parts("A server and a database", thing("server", "shop"), thing("database", "shop"))
    assert [item.name for item in found.values()] == ["main", "shop", "shop_2"]


def test_nothing_is_dropped_in_silence_when_a_request_is_too_large() -> None:
    found = read("Nine buckets", buckets=[{**BUCKET, "name": f"b{number}"} for number in range(9)])
    assert isinstance(found, IntentOutside)
    assert "more than 8 things" in found.outside.message


def test_the_password_policy_belongs_to_the_account() -> None:
    assert list(parts("Strong passwords for everyone", thing("password_policy", "strong"))) == [
        "aws_iam_account_password_policy.account"
    ]


def test_an_empty_reading_asks_for_a_description() -> None:
    found = read("hello", buckets=[])
    assert isinstance(found, IntentOutside)
    assert found.outside.needs == ()


def test_public_files_raise_the_one_question_that_changes_the_design() -> None:
    found = read("Photos anyone can open", readers="everyone")
    assert isinstance(found, IntentAsked)
    assert isinstance(answered(found.draft, "private"), IntentRead)
    assert isinstance(answered(found.draft, "public"), IntentOutside)


@pytest.mark.parametrize(
    ("request_text", "asked"),
    [
        ("A public web server that keeps customer uploads in a private bucket", False),
        ("A public site with private S3 storage", False),
        ("A private server and photos anyone can open", True),
    ],
)
def test_a_request_that_calls_its_files_private_is_not_asked_again(request_text: str, asked: bool) -> None:
    assert isinstance(read(request_text, readers="everyone"), IntentAsked) == asked


def test_names_are_made_safe_and_unique() -> None:
    bucket = {**BUCKET, "name": "2024 App-Logs!"}
    found = spec("two buckets", buckets=[bucket, bucket])
    assert [item.name for item in found.resources] == ["app_logs", "app_logs_2"]


@pytest.mark.parametrize(
    ("words", "opened", "port"),
    [
        ("listens on UDP port 27015, open to people from anywhere", True, "UDP port 27015"),
        ("answers from everywhere on port 8443/tcp", True, "TCP port 8443"),
        ("takes requests from anywhere on port 443", True, None),
        ("must not be reached from anywhere on port 5000", False, None),
        ("takes SSH on port 22 from anywhere", False, None),
        ("talks to an API on port 9000", False, None),
    ],
)
def test_the_port_that_everybody_may_use_is_read_from_the_words(words: str, opened: bool, port: str | None) -> None:
    server = parts(f"A chat server that {words}", thing("server", "chat"))["aws_instance.chat"]
    assert (server.open_to_internet, str(server.port) if server.port else None) == (opened, port)


@pytest.mark.parametrize(
    ("request_", "opened"),
    [
        ("An EC2 instance with an Elastic IP", True),
        ("A server with a static public IP address", True),
        ("A server without a public IP", False),
        ("A server in a private subnet behind a NAT gateway with an Elastic IP", False),
    ],
)
def test_a_server_with_a_public_address_is_outside(request_: str, opened: bool) -> None:
    server = parts(request_, thing("server", "app"))["aws_instance.app"]
    assert server.open_to_internet is opened


def test_a_port_with_two_answers_is_left_to_the_person() -> None:
    server = parts("A server, from anywhere on port 7000 and port 7001", thing("server", "chat"))["aws_instance.chat"]
    assert server.open_to_internet and server.port is None


def test_a_role_for_another_account_that_reads_everything() -> None:
    said = "Inspectors in account 210987654321 may assume a role that can see all resources and edit none of them"
    role = parts(said, thing("role", "inspectors"))["aws_iam_role.inspectors"]
    assert (role.used_by, role.reads_everything) == (("210987654321",), True)
    plain = parts("A role that reads the bucket reports", thing("role", "reader"))["aws_iam_role.reader"]
    assert (plain.used_by, plain.reads_everything) == ((), False)


def test_the_bucket_to_create_is_built_beside_its_role() -> None:
    said = "We keep podcasts in S3. Create the bucket, plus a role that lets a server add podcasts to it."
    found = parts(said, thing("role", "adds"), buckets=[{**BUCKET, "name": "podcasts"}])
    assert list(found) == ["aws_s3_bucket.podcasts", "aws_iam_role.adds"]
    assert "the" not in spec(said, others=[thing("role", "adds")]).named_buckets


@pytest.mark.parametrize(
    ("words", "kinds"),
    [
        ("Run our tests with AWS CodeBuild inside a VPC", ["aws_codebuild_project"]),
        ("Deliver the clicks through Amazon Kinesis Firehose", ["aws_kinesis_firehose_delivery_stream"]),
        ("A server that may read passwords from AWS Secrets Manager", []),
        ("A bucket for our backup files", []),
        ("Manage our domain with Route 53", ["aws_route53_zone"]),
        ("Use Route 53 to direct traffic to the shop", ["aws_route53_record"]),
        ("A Route 53 resolver endpoint for our domain", []),
    ],
)
def test_a_service_that_the_request_names_is_never_overlooked(words: str, kinds: list[str]) -> None:
    reading = Reading.model_validate({**READING, "buckets": [], "others": []})
    assert [item.type for item in sure(words, reading, Beyond()).extras] == kinds


@pytest.mark.parametrize(
    ("request_text", "name", "said"),
    [
        ("A budget that emails me when we spend more than 50 dollars", "budget alert", "budget"),
        ("A function that writes its results to a DynamoDB table", "lambda results", "lambda"),
        ("Set up a basic Neptune cluster", "neptune db", "neptune"),
        ("Users log in to our app", "app", ""),
        ("A function that reads from SQS", "lambda queue", "lambda queue"),
        ("Every function reads the orders", "lambda read orders", "lambda read orders"),
    ],
)
def test_what_is_left_out_is_named_in_words_of_the_request(request_text: str, name: str, said: str) -> None:
    assert _as_said(request_text, name) == said


@pytest.mark.parametrize(
    ("words", "kinds"),
    [
        ("Provide a Memcached cluster", ["aws_elasticache_cluster"]),
        ("An ElastiCache cluster with Memcached", ["aws_elasticache_cluster"]),
        ("A Valkey cache", ["aws_elasticache_replication_group"]),
        ("Something fast for our cache", []),
    ],
)
def test_a_cache_with_an_engine_says_enough(words: str, kinds: list[str]) -> None:
    others = [thing("something_else", "cache")]
    reading = Reading.model_validate({**READING, "buckets": [], "others": others})
    assert [item.type for item in sure(words, reading, Beyond()).extras] == kinds
