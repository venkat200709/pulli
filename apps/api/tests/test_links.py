import re
from typing import Any

import pytest
from links import fill, links, made_up, stand_ins


def planned(address: str, after: dict[str, Any], unknown: dict[str, Any], written: dict[str, Any]) -> dict[str, Any]:
    kind = address.split(".")[0]
    change = {"after": after, "after_unknown": unknown}
    return {"address": address, "mode": "managed", "type": kind, "change": change, "written": written}


def plan(*items: dict[str, Any]) -> dict[str, Any]:
    values = [{**item, "values": item["change"]["after"]} for item in items]
    blocks = [{"address": item["address"].split("[")[0], "expressions": item["written"]} for item in items]
    return {
        "planned_values": {"root_module": {"resources": values}},
        "resource_changes": list(items),
        "configuration": {"root_module": {"resources": blocks}},
    }


def settled(built: dict[str, Any], known: dict[str, Any]) -> dict[str, Any]:
    given = stand_ins(built, "us-east-1")
    return fill(built, {name: given.get(name, {}) | values for name, values in known.items()}, given)


def test_counted_resources_are_told_apart() -> None:
    names = ("aws_s3_bucket.b[0]", "aws_s3_bucket.b[1]", 'aws_s3_bucket.b["a.b"]')
    buckets = [planned(name, {}, {"id": True, "bucket": True}, {}) for name in names]
    ids = [made_up(name) for name in names]
    assert len(set(ids)) == 3
    policy = planned("aws_s3_bucket_policy.p", {}, {"bucket": True}, {"bucket": {"references": ["local.second"]}})
    built = settled(
        plan(*buckets, policy), {**{name: {} for name in names}, "aws_s3_bucket_policy.p": {"bucket": ids[1]}}
    )
    assert links(built) == {"aws_s3_bucket_policy.p": {"bucket": ["aws_s3_bucket.b[1]"]}}


def test_a_drawn_name_is_one_that_every_service_takes() -> None:
    pet = planned("random_pet.suffix", {"length": 2}, {"id": True}, {})
    text = planned("random_string.suffix", {"length": 8}, {"id": True, "result": True}, {})
    zones = planned("random_shuffle.z", {"input": ["a", "b", "c"], "result_count": 2}, {"id": True, "result": True}, {})
    port = planned("random_integer.port", {"min": 8000, "max": 9000}, {"id": True, "result": True}, {})
    found = stand_ins(plan(pet, text, zones, port), "us-east-1")
    assert re.fullmatch(r"[a-z][a-z0-9]{7}", found["random_pet.suffix"]["id"])
    assert found["random_string.suffix"]["result"] != found["random_pet.suffix"]["id"]
    assert found["random_shuffle.z"] == {"result": ["a", "b"]}
    assert found["random_integer.port"] == {"result": 8000}


def test_a_made_up_value_never_becomes_evidence() -> None:
    server = planned(
        "aws_instance.web",
        {"root_block_device": [{"volume_size": 8}]},
        {"root_block_device": [{"encrypted": True, "kms_key_id": True}]},
        {
            "root_block_device": [
                {"volume_size": {"constant_value": 8}, "kms_key_id": {"references": ["aws_kms_key.k.arn"]}}
            ]
        },
    )
    known = {"aws_instance.web": {"root_block_device": [{"volume_size": 8, "encrypted": True, "kms_key_id": "key"}]}}
    values = settled(plan(server), known)["planned_values"]["root_module"]["resources"][0]["values"]
    assert values["root_block_device"] == [{"volume_size": 8, "encrypted": None, "kms_key_id": "key"}]


def test_values_inside_a_set_find_their_own_entry() -> None:
    written = {"ingress": {"references": ["aws_security_group.web.id"]}}
    after = {"ingress": [{"from_port": 5432, "cidr_blocks": []}, {"from_port": 443, "cidr_blocks": ["10.0.0.0/8"]}]}
    unknown = {"ingress": [{"security_groups": True, "cidr_blocks": []}, {"cidr_blocks": [False]}]}
    group = planned("aws_security_group.db", after, unknown, written)
    known = [
        {"from_port": 443, "cidr_blocks": ["10.0.0.0/8"], "security_groups": None},
        {"from_port": 5432, "cidr_blocks": None, "security_groups": ["web"]},
    ]
    values = settled(plan(group), {"aws_security_group.db": {"ingress": known}})
    first, second = values["planned_values"]["root_module"]["resources"][0]["values"]["ingress"]
    assert first["security_groups"] == ["web"]
    assert "security_groups" not in second


@pytest.mark.parametrize("address", ["aws_s3_bucket." + "x" * 200, 'aws_s3_bucket.b["a/b c"]'])
def test_a_made_up_name_fits_a_bucket(address: str) -> None:
    assert len(made_up(address)) <= 63
    assert " " not in made_up(address)


def test_two_resources_with_the_same_name_are_both_linked() -> None:
    names = ("aws_iam_group.one", "aws_iam_group.two")
    groups = [planned(name, {"name": "team"}, {}, {}) for name in names]
    attachment = planned("aws_iam_group_policy_attachment.a", {"group": "team"}, {}, {})
    assert links(plan(*groups, attachment))["aws_iam_group_policy_attachment.a"]["group"] == list(names)
