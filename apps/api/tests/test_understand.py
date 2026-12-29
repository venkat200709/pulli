from typing import Any

import pytest

from pulli.events import IntentAsked, IntentOutside, IntentRead
from pulli.stages.understand import Reading, answered, interpret, region_in


def read(request: str, **changes: Any) -> IntentRead | IntentAsked | IntentOutside:
    bucket = {"name": "logs", "purpose": "app logs", "keeps_old_versions": None, "deletes_after_days": None}
    given = {
        "stack_name": "app logs",
        "buckets": [{**bucket, **changes.pop("bucket", {})}],
        "readers": "only_us",
        "sensitivity": "internal",
        "other_services": [],
        **changes,
    }
    return interpret(request, Reading.model_validate(given), "us-east-1")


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


def test_more_than_storage_gets_a_plain_message() -> None:
    found = read("A bucket, a web server and a Postgres database", other_services=["web server", "database"])
    assert isinstance(found, IntentOutside)
    assert found.outside.message.startswith("This also needs a database and a server.")


def test_a_service_nobody_mentioned_does_not_stop_the_run() -> None:
    assert isinstance(read("A bucket for app logs", other_services=["database", "IAM access"]), IntentRead)


def test_an_empty_reading_asks_for_a_description() -> None:
    found = read("hello", buckets=[])
    assert isinstance(found, IntentOutside)
    assert found.outside.needs == ()


def test_public_files_raise_the_one_question_that_changes_the_design() -> None:
    found = read("Photos anyone can open", readers="everyone")
    assert isinstance(found, IntentAsked)
    assert isinstance(answered(found.draft, "private"), IntentRead)
    assert isinstance(answered(found.draft, "public"), IntentOutside)


def test_names_are_made_safe_and_unique() -> None:
    bucket = {"name": "2024 App-Logs!", "purpose": "x", "keeps_old_versions": None, "deletes_after_days": None}
    found = spec("two buckets", buckets=[bucket, bucket])
    assert [item.name for item in found.resources] == ["app_logs", "app_logs_2"]
