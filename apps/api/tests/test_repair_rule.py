from hypothesis import given
from hypothesis import strategies as st

from pulli.jobs import Loss
from pulli.repair_rule import Judged, Problem, reasons_to_reject
from tests.builders import dot, judged

RESOURCES = ("a.x", "a.y", "a.z")
CHECKS = tuple(f"checkov:{check}@{name}" for check in ("C1", "C2") for name in RESOURCES)
LOSSES = tuple(Loss(resource=name, job=job, does=job) for name in RESOURCES for job in ("exists", "keeps_versions"))


@st.composite
def judgements(draw: st.DrawFn) -> Judged:
    resources = draw(st.sets(st.sampled_from(RESOURCES)))
    possible = [name for name in CHECKS if name.split("@")[1] in resources]
    results = {name: draw(st.booleans()) for name in possible}
    dots = tuple(dot(f"d{number}", draw(st.sampled_from(("holds", "open")))) for number in range(3))
    return judged(
        held={name for name, passed in results.items() if passed},
        failed={name for name, passed in results.items() if not passed},
        resources=resources,
        losses=tuple(draw(st.sets(st.sampled_from(LOSSES)))),
        dots=dots,
    )


@given(judgements(), judgements())
def test_a_repair_is_accepted_only_when_nothing_got_worse(before: Judged, after: Judged) -> None:
    broke_a_check = set(before.held) & set(after.failed)
    lost_a_job = {(item.resource, item.job) for item in after.losses} - {
        (item.resource, item.job) for item in before.losses
    }
    held = {item.dot for item in before.dots if item.state == "holds"}
    opened = held & set(after.open_dots)
    accepted = not reasons_to_reject(before, (), after, ())
    assert accepted == (not broke_a_check and not lost_a_job and not opened)


@given(judgements())
def test_changing_nothing_is_never_rejected(same: Judged) -> None:
    assert reasons_to_reject(same, (), same, ()) == ()


@given(st.none() | judgements())
def test_code_that_does_not_validate_is_always_rejected(before: Judged | None) -> None:
    problem = Problem(stage="validate", summary="Unsupported argument.", line=3)
    reasons = reasons_to_reject(before, (), None, (problem,))
    assert [reason.message for reason in reasons] == ["It did not validate: Unsupported argument on line 3"]


@given(judgements())
def test_after_an_invalid_draft_every_required_resource_must_exist(after: Judged) -> None:
    accepted = not reasons_to_reject(None, (), after, ())
    assert accepted == (not after.losses)


def test_a_check_that_goes_quiet_on_a_resource_that_stays_is_a_loss() -> None:
    before = judged(held={"checkov:C1@a.x"}, resources={"a.x"})
    assert reasons_to_reject(before, (), judged(resources={"a.x"}), ())
    assert not reasons_to_reject(before, (), judged(resources=set()), ())


def test_the_reasons_read_like_sentences() -> None:
    before = judged(held={"checkov:CKV_AWS_53@a.x"}, resources={"a.x"})
    lost = (Loss(resource="a.y", job="exists", does="exist"), Loss(resource="a.x", job="v", does="keep old versions"))
    after = judged(failed={"checkov:CKV_AWS_53@a.x"}, resources={"a.x"}, losses=lost)
    assert [reason.message for reason in reasons_to_reject(before, (), after, ())] == [
        "It deleted a.y",
        "a.x would no longer keep old versions",
        "CKV_AWS_53 on a.x held before and does not now",
    ]
