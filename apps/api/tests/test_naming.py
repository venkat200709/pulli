import pytest

from pulli.assembly import tools
from pulli.intent import Bucket, Extra, Network, Role
from pulli.managed import attachment, policies_in
from pulli.settings import Settings
from pulli.stages.exact import with_exact_names
from pulli.stages.naming import count_of, names_said, tag_in
from pulli.stages.notice import Beyond

PROVIDER = tools(Settings()).library.provider


def said(request: str) -> list[tuple[str, bool]]:
    return [(item.name, item.exact) for item in names_said(request)]


@pytest.mark.parametrize(
    ("request_text", "names"),
    [
        ('Create a bucket "sample" with versioning', [("sample", True)]),
        ('An S3 bucket with bucket name = "mybucket"', [("mybucket", True)]),
        ("A MariaDB database called ledger", [("ledger", False)]),
        ('A role (with the name attribute set to "deployer") for builds', [("deployer", True)]),
        ('Name the instance profile "one", and the environments "blue" and "green".', None),
        ('Attach the "AmazonS3ReadOnlyAccess" policy', []),
        ('Tag the gateway with "permissions"', []),
    ],
)
def test_names_are_read_where_the_request_gives_them(request_text: str, names: list[tuple[str, bool]] | None) -> None:
    assert said(request_text) == (names or [("one", True), ("blue", True), ("green", True)] if names is None else names)


def test_a_name_belongs_to_the_thing_it_follows() -> None:
    role, zone = names_said('Name the IAM role "deployer" and the zone "main"')
    assert role.of("aws_iam_role") and not role.of("aws_route53_zone")
    assert zone.of("aws_route53_zone") and not zone.of("aws_iam_role")


def test_a_hash_key_is_not_an_encryption_key() -> None:
    assert [item.of("aws_kms_key") for item in names_said('a table with the hash key "id"')] == [0]


def test_numbers_and_tags_are_read() -> None:
    assert count_of("Create two basic AWS IAM users in a group", "aws_iam_user") == 2
    assert count_of("Create an IAM user", "aws_iam_user") == 1
    assert tag_in('A gateway. It is tagged with pike = "permissions".') == (
        ' It is tagged with pike = "permissions"',
        "pike",
        "permissions",
    )


def beyond(request: str, *parts: Bucket | Network | Role, extras: tuple[Extra, ...] = ()) -> Beyond:
    return with_exact_names(PROVIDER, request, parts, Beyond(extras=extras))


def test_an_exact_name_replaces_the_prefix_only_when_it_is_given_as_a_name() -> None:
    bucket = Bucket(name="reports", purpose="reports")
    assert [item.value for item in beyond('A bucket named "reports"', bucket).settings] == ['"reports"']
    assert not beyond("A bucket called reports", bucket).settings


def test_a_second_network_is_added_with_its_name_and_addresses() -> None:
    peering = Extra(type="aws_vpc_peering_connection", name="peer", asked="peering")
    found = beyond(
        'Peer two VPCs. The first VPC, named "left", has 10.0.0.0/16 and the second VPC, named "right", 10.1.0.0/16.',
        Network(name="left", purpose="left"),
        extras=(peering,),
    )
    assert [item.address for item in found.extras] == ["aws_vpc.right", peering.address]
    assert {item.id: item.value for item in found.settings if item.setting == "cidr_block"} == {
        "aws_vpc.left.cidr_block": '"10.0.0.0/16"',
        "aws_vpc.right.cidr_block": '"10.1.0.0/16"',
    }


def test_two_of_a_kind_are_built_when_two_are_asked_for() -> None:
    user = Extra(type="aws_iam_user", name="user1", asked="two IAM users")
    assert [item.name for item in beyond("Create two IAM users", extras=(user,)).extras] == ["user1", "user_2"]


def test_a_tag_goes_to_the_thing_the_sentence_is_about() -> None:
    gateway = Extra(type="aws_nat_gateway", name="way_out", asked="NAT gateway")
    network = Network(name="main", purpose="network")
    found = beyond(
        'A NAT gateway in a subnet. The NAT gateway is tagged with team = "web".', network, extras=(gateway,)
    )
    assert [(item.id, item.value) for item in found.settings] == [(f"{gateway.address}.tags", '{ "team" = "web" }')]


def test_policies_of_aws_are_attached_by_their_name() -> None:
    assert policies_in("attach the predefined Amazon EKS Fargate Pod Execution Role Policy") == [
        "AmazonEKSFargatePodExecutionRolePolicy"
    ]
    assert policies_in("a policy for S3 read-only access") == ["AmazonS3ReadOnlyAccess"]
    assert "service-role/AWSLambdaBasicExecutionRole" in (attachment("a", "AWSLambdaBasicExecutionRole", "a") or "")
    assert attachment("a", "AdministratorAccess", "a") is None
    found = beyond("A role with AmazonS3ReadOnlyAccess", Role(name="reader", purpose="reads"))
    assert [item.address for item in found.extras] == ["aws_iam_role_policy_attachment.reader"]


def test_a_setting_said_in_words_is_taken_as_given() -> None:
    options = Extra(type="aws_vpc_dhcp_options", name="main", asked="DHCP options")
    request = "DHCP options with a domain name (office.local) and a NetBIOS name server (10.0.0.4)."
    found = {item.setting: item.value for item in beyond(request, extras=(options,)).settings}
    assert found == {"domain_name": '"office.local"', "netbios_name_servers": '["10.0.0.4"]'}
    table = Extra(type="aws_dynamodb_table", name="orders", asked="a table")
    found = beyond("A table with read_capacity 5 and a write capacity that is low.", extras=(table,)).settings
    assert [(item.setting, item.value) for item in found] == [("read_capacity", "5")]
