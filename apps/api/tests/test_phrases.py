import pytest

from pulli import hcl
from pulli.intent import Extra
from pulli.library import Library
from pulli.stages.exact import with_exact_names
from pulli.stages.extend import with_references, with_targets
from pulli.stages.notice import Beyond
from pulli.stages.phrases import kinds_said, misheard, settings_said
from pulli.stages.understand import region_in

RECORD = 'resource "aws_route53_record" "www" {\n  zone_id = "Z1"\n  name = "a"\n  type = "A"\n  ttl = 300\n'


@pytest.mark.parametrize(
    ("request_", "home", "wanted"),
    [
        (
            "A database. Any changes will be applied immediately",
            "aws_db_instance",
            ("apply_immediately", "true"),
        ),
        ("A database that enables storage autoscaling", "aws_db_instance", ("max_allocated_storage", "100")),
        ("A 200 GB database with storage autoscaling", "aws_db_instance", ("max_allocated_storage", "400")),
        ("A memory optimized Postgres", "aws_db_instance", ("instance_class", '"db.r6g.large"')),
        ('A TXT record, its value is "abc"', "aws_route53_record", ("records", '["abc"]')),
    ],
)
def test_everyday_words_become_settings(request_: str, home: str, wanted: tuple[str, str]) -> None:
    assert wanted in {(item.setting, item.value) for item in settings_said(request_, [f"{home}.main"])}
    assert settings_said("A database for orders", [f"{home}.main"]) == []


def test_storage_that_grows_is_no_group_of_servers() -> None:
    group = Extra(type="aws_autoscaling_group", name="db", asked="autoscaling")
    assert misheard("A database that enables storage autoscaling", group)
    assert not misheard("Storage autoscaling, and an autoscaling group of servers", group)


def test_a_service_is_known_by_what_it_is_for() -> None:
    assert ("aws_lightsail_disk", "storage") in kinds_said("A storage unit in Lightsail")
    assert kinds_said("A storage unit for files") == []


def test_a_region_without_its_last_dash_is_still_a_region() -> None:
    assert region_in("three brokers in us-east2") == "us-east-2"


def test_single_words_and_counts_are_taken_as_said(library: Library) -> None:
    alarm = Extra(type="aws_cloudwatch_metric_alarm", name="cpu", asked="an alarm")
    said = 'An alarm. Set the metric_name to "CPUUtilization", namespace to "AWS/EC2" and period to "120"'
    found = with_exact_names(library.provider, said, [], Beyond((alarm,)))
    assert {(item.setting, item.value) for item in found.settings} >= {("namespace", '"AWS/EC2"'), ("period", "120")}
    stream = Extra(type="aws_kinesis_stream", name="clicks", asked="a stream")
    found = with_exact_names(library.provider, "A Kinesis stream with 4 shards", [], Beyond((stream,)))
    assert [(item.setting, item.value) for item in found.settings] == [("shard_count", "4")]


def test_a_named_log_group_is_added_under_its_name(library: Library) -> None:
    said = 'A query log. Name the cloudwatch log group "queries"'
    [group] = with_exact_names(library.provider, said, [], Beyond()).extras
    assert group.address == "aws_cloudwatch_log_group.queries"


@pytest.mark.parametrize(
    ("beside", "wanted"),
    [
        ('resource "aws_lb" "shop" {\n}\n', "aws_lb.shop.dns_name"),
        ('resource "aws_cloudfront_distribution" "shop" {\n}\n', "aws_cloudfront_distribution.shop.hosted_zone_id"),
        (
            'resource "aws_elastic_beanstalk_environment" "shop" {\n}\n',
            "[aws_elastic_beanstalk_environment.shop.cname]",
        ),
    ],
)
def test_a_record_points_at_what_stands_beside_it(beside: str, wanted: str) -> None:
    code = f'{beside}\n{RECORD}  records = ["192.0.2.10"]\n}}\n'
    done = with_targets(code, {"aws_route53_record.www"})
    assert wanted in done and "192.0.2.10" not in done and all(block.closed for block in hcl.blocks(done))
    assert with_targets(code, set()) == code


def test_a_record_with_a_name_for_an_address_becomes_an_alias() -> None:
    code = f'resource "aws_elb" "shop" {{\n}}\n\n{RECORD}  records = [aws_elb.shop.dns_name]\n}}\n'
    done = with_targets(code, {"aws_route53_record.www"})
    assert "alias {" in done and "records" not in done and "ttl" not in done


def test_a_name_that_stands_beside_it_becomes_a_link() -> None:
    alarm = 'resource "aws_cloudwatch_metric_alarm" "cpu" {\n  alarm_name = "cpu"\n}\n'
    check = (
        'resource "aws_route53_health_check" "web" {\n  cloudwatch_alarm_name = "cpu"\n  reference_name = "cpu"\n}\n'
    )
    done = with_references(f"{alarm}\n{check}", {"aws_route53_health_check.web"})
    assert "cloudwatch_alarm_name = aws_cloudwatch_metric_alarm.cpu.alarm_name" in done
    assert 'reference_name = "cpu"' in done


@pytest.mark.parametrize(
    ("request_", "kinds"),
    [
        (
            "Turn on Security Hub, GuardDuty and Inspector",
            ["guardduty_detector", "inspector2_enabler", "securityhub_account"],
        ),
        ("An SFTP server for our partners", ["transfer_server"]),
        ("A monthly budget of 50 dollars that mails me", ["budgets_budget"]),
        ("A small site on a tight budget", []),
        ("A role that may read from Kendra", []),
        ("IAM Access Analyzer for the account", ["accessanalyzer_analyzer"]),
    ],
)
def test_a_service_is_known_by_its_own_name(request_: str, kinds: list[str]) -> None:
    assert [kind for kind, _ in kinds_said(request_)] == [f"aws_{kind}" for kind in kinds]


@pytest.mark.parametrize(
    ("request_", "kind", "engine"),
    [
        ("A function with a Redis cache", "aws_elasticache_replication_group", '"redis"'),
        ("A Valkey cache for sessions", "aws_elasticache_replication_group", '"valkey"'),
        ("An ElastiCache cluster that runs Redis", "aws_elasticache_cluster", '"redis"'),
        ("A Memcached cache", "aws_elasticache_cluster", None),
    ],
)
def test_a_cache_runs_the_engine_that_was_asked_for(
    library: Library, request_: str, kind: str, engine: str | None
) -> None:
    asked = Beyond((Extra(type="aws_elasticache_cluster", name="cache", asked="cache"),), (), False)
    found = with_exact_names(library.provider, request_, (), asked)
    assert [item.type for item in found.extras] == [kind]
    values = {item.setting: item.value for item in found.settings}
    assert values.get("engine") == engine
    assert ("num_cache_nodes" in values) == (engine is not None and kind == "aws_elasticache_cluster")
