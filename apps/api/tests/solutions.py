from collections.abc import Callable

EC2, TRAIL, LOGS = "ec2.amazonaws.com", "cloudtrail.amazonaws.com", "logging.s3.amazonaws.com"
ACCOUNT = 'data "aws_caller_identity" "me" {}\n'
OURS = '"arn:aws:iam::${data.aws_caller_identity.me.account_id}:root"'
WHOLE_KEY = f'{{ Effect = "Allow", Principal = {{ AWS = {OURS} }}, Action = "kms:*", Resource = "*" }}'


def service(name: str, *actions: str, resource: str) -> str:
    listed = ", ".join(f'"{action}"' for action in actions)
    return f'{{ Effect = "Allow", Principal = {{ Service = "{name}" }}, Action = [{listed}], Resource = {resource} }}'


def key(name: str, *statements: str, more: str = "") -> str:
    policy = f"policy = jsonencode({{ Statement = [{', '.join([WHOLE_KEY, *statements])}] }})" if statements else ""
    return f'resource "aws_kms_key" "{name}" {{\n  enable_key_rotation = true\n  {policy}\n  {more}\n}}\n'


def bucket(name: str, *statements: str, own_key: str = "", plain: bool = False, more: str = "") -> str:
    me = f"aws_s3_bucket.{name}"
    deny = (
        '{ Effect = "Deny", Principal = "*", Action = "s3:*", '
        f'Resource = [{me}.arn, "${{{me}.arn}}/*"], Condition = {{ Bool = {{ "aws:SecureTransport" = "false" }} }} }}'
    )
    chosen = f"kms_master_key_id = aws_kms_key.{own_key}.arn" if own_key else ""
    return f"""
resource "aws_s3_bucket" "{name}" {{
  bucket = "acme-{name.replace("_", "-")}"
}}
resource "aws_s3_bucket_public_access_block" "{name}" {{
  bucket                  = {me}.bucket
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}}
resource "aws_s3_bucket_policy" "{name}" {{
  bucket = {me}.bucket
  policy = jsonencode({{ Version = "2012-10-17", Statement = [{", ".join([deny, *statements])}] }})
}}
resource "aws_s3_bucket_server_side_encryption_configuration" "{name}" {{
  bucket = {me}.bucket
  rule {{
    apply_server_side_encryption_by_default {{
      sse_algorithm = "{"AES256" if plain else "aws:kms"}"
      {chosen}
    }}
  }}
}}
{more}"""


def versions(name: str) -> str:
    return f"""
resource "aws_s3_bucket_versioning" "{name}" {{
  bucket = aws_s3_bucket.{name}.id
  versioning_configuration {{
    status = "Enabled"
  }}
}}
"""


def expires(name: str, days: int, more: str = "") -> str:
    return f"""
resource "aws_s3_bucket_lifecycle_configuration" "{name}" {{
  bucket = aws_s3_bucket.{name}.id
  rule {{
    id     = "old"
    status = "Enabled"
    filter {{}}
    expiration {{
      days = {days}
    }}
    {more}
  }}
}}
"""


def role(name: str, trust: str, *allowed: str, more: str = "") -> str:
    rights = f"""
resource "aws_iam_policy" "{name}" {{
  policy = jsonencode({{ Version = "2012-10-17", Statement = [{", ".join(allowed)}] }})
}}
resource "aws_iam_role_policy_attachment" "{name}" {{
  role       = aws_iam_role.{name}.name
  policy_arn = aws_iam_policy.{name}.arn
}}
"""
    return f"""
resource "aws_iam_role" "{name}" {{
  assume_role_policy = jsonencode({{ Version = "2012-10-17", Statement = [{trust}] }})
}}
{rights if allowed else ""}{more}"""


def assumed_by(who: str, kind: str = "Service") -> str:
    return f'{{ Effect = "Allow", Action = "sts:AssumeRole", Principal = {{ {kind} = "{who}" }} }}'


def allow(resource: str, *actions: str) -> str:
    listed = ", ".join(f'"{action}"' for action in actions)
    return f'{{ Effect = "Allow", Action = [{listed}], Resource = {resource} }}'


def subnet(name: str, block: int, zone: str, online: bool = False) -> str:
    route = f"""
resource "aws_route_table_association" "{name}" {{
  subnet_id      = aws_subnet.{name}.id
  route_table_id = aws_route_table.online.id
}}
"""
    return f"""
resource "aws_subnet" "{name}" {{
  vpc_id            = aws_vpc.net.id
  cidr_block        = cidrsubnet(aws_vpc.net.cidr_block, 8, {block})
  availability_zone = "us-east-1{zone}"
}}
{route if online else ""}"""


ONLINE = """
resource "aws_internet_gateway" "net" {
  vpc_id = aws_vpc.net.id
}
resource "aws_route_table" "online" {
  vpc_id = aws_vpc.net.id
}
resource "aws_route" "online" {
  route_table_id         = aws_route_table.online.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.net.id
}
"""


def network(*subnets: str, cidr: str = "10.0.0.0/16", online: bool = False) -> str:
    flow = service("vpc-flow-logs.amazonaws.com", "sts:AssumeRole", resource="null").replace(", Resource = null", "")
    writes = allow('"${aws_cloudwatch_log_group.flow.arn}:*"', "logs:CreateLogStream", "logs:PutLogEvents")
    return f"""
resource "aws_vpc" "net" {{
  cidr_block = "{cidr}"
}}
resource "aws_default_security_group" "net" {{
  vpc_id = aws_vpc.net.id
}}
resource "aws_default_network_acl" "net" {{
  default_network_acl_id = aws_vpc.net.default_network_acl_id
  ingress {{
    rule_no    = 100
    action     = "allow"
    protocol   = "-1"
    cidr_block = aws_vpc.net.cidr_block
    from_port  = 0
    to_port    = 0
  }}
  ingress {{
    rule_no    = 200
    action     = "allow"
    protocol   = "tcp"
    cidr_block = "0.0.0.0/0"
    from_port  = 443
    to_port    = 443
  }}
  ingress {{
    rule_no    = 300
    action     = "allow"
    protocol   = "udp"
    cidr_block = "0.0.0.0/0"
    from_port  = 7777
    to_port    = 7777
  }}
  egress {{
    rule_no    = 100
    action     = "allow"
    protocol   = "-1"
    cidr_block = "0.0.0.0/0"
    from_port  = 0
    to_port    = 0
  }}
}}
resource "aws_cloudwatch_log_group" "flow" {{
  retention_in_days = 365
}}
resource "aws_flow_log" "net" {{
  vpc_id          = aws_vpc.net.id
  traffic_type    = "ALL"
  iam_role_arn    = aws_iam_role.flow.arn
  log_destination = aws_cloudwatch_log_group.flow.arn
}}
{role("flow", flow, writes)}{ONLINE if online else ""}{"".join(subnets)}"""


INSIDE = (subnet("inside_a", 10, "a"), subnet("inside_b", 11, "b"))
OUTSIDE = subnet("outside", 1, "a", online=True)


def group(name: str, *rules: str) -> str:
    listed = "\n".join(rules)
    return f"""
resource "aws_security_group" "{name}" {{
  name   = "{name}"
  vpc_id = aws_vpc.net.id
{listed}
}}
"""


def ingress(port: int, source: str, protocol: str = "tcp") -> str:
    return f"""  ingress {{
    from_port = {port}
    to_port   = {port}
    protocol  = "{protocol}"
    {source}
  }}"""


EVERYONE = 'cidr_blocks = ["0.0.0.0/0"]'


def server(name: str, *rules: str, public: bool = False, more: str = "", profile: str = "", size: int = 20) -> str:
    own = role(name, assumed_by(EC2)) if not profile else ""
    return f"""
data "aws_ami" "{name}" {{
  most_recent = true
  owners      = ["amazon"]
  filter {{
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }}
}}
{own}{group(name, *rules)}
resource "aws_iam_instance_profile" "{name}" {{
  role = aws_iam_role.{profile or name}.name
}}
resource "aws_instance" "{name}" {{
  ami                         = data.aws_ami.{name}.id
  instance_type               = "t3.small"
  subnet_id                   = aws_subnet.{"outside" if public else "inside_a"}.id
  associate_public_ip_address = {str(public).lower()}
  vpc_security_group_ids      = [aws_security_group.{name}.id]
  iam_instance_profile        = aws_iam_instance_profile.{name}.name
  metadata_options {{
    http_endpoint = "enabled"
    http_tokens   = "required"
  }}
  root_block_device {{
    encrypted   = true
    volume_size = {size}
  }}
  {more}
}}
"""


def database(name: str, engine: str, *rules: str, more: str = "", own_key: str = "") -> str:
    chosen = f"kms_key_id = aws_kms_key.{own_key}.arn" if own_key else ""
    return f"""
{group(name, *rules)}
resource "aws_db_subnet_group" "{name}" {{
  subnet_ids = [aws_subnet.inside_a.id, aws_subnet.inside_b.id]
}}
resource "aws_db_instance" "{name}" {{
  identifier                  = "{name}"
  engine                      = "{engine}"
  instance_class              = "db.t4g.micro"
  allocated_storage           = 100
  username                    = "keeper"
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.{name}.name
  vpc_security_group_ids      = [aws_security_group.{name}.id]
  storage_encrypted           = true
  multi_az                    = true
  auto_minor_version_upgrade  = true
  deletion_protection         = true
  publicly_accessible         = false
  {chosen}
  {more}
}}
"""


def trail(more: str = "", days: int = 0) -> str:
    return (
        ACCOUNT
        + key("trail", service(TRAIL, "kms:GenerateDataKey*", "kms:DescribeKey", resource='"*"'))
        + bucket(
            "trail",
            service(TRAIL, "s3:GetBucketAcl", resource="aws_s3_bucket.trail.arn"),
            service(TRAIL, "s3:PutObject", resource='"${aws_s3_bucket.trail.arn}/*"'),
            own_key="trail",
            more=expires("trail", days) if days else "",
        )
        + bucket("access", service(LOGS, "s3:PutObject", resource='"${aws_s3_bucket.access.arn}/*"'), plain=True)
        + f"""
resource "aws_s3_bucket_logging" "trail" {{
  bucket        = aws_s3_bucket.trail.id
  target_bucket = aws_s3_bucket.access.id
  target_prefix = "trail/"
}}
resource "aws_cloudtrail" "all" {{
  name                       = "all"
  s3_bucket_name             = aws_s3_bucket.trail.id
  is_multi_region_trail      = true
  enable_log_file_validation = true
  kms_key_id                 = aws_kms_key.trail.arn
  event_selector {{
    read_write_type           = "All"
    include_management_events = true
    data_resource {{
      type   = "AWS::S3::Object"
      values = ["arn:aws:s3"]
    }}
  }}
  {more}
}}
"""
    )


READS_CONFIG = allow(
    '["arn:aws:s3:::company-config", "arn:aws:s3:::company-config/*"]', "s3:GetObject", "s3:ListBucket"
)
READS_RESEARCH = allow('"arn:aws:s3:::research-datasets/*"', "s3:GetObject")
PARTNER = (
    '{ Effect = "Allow", Principal = { AWS = "arn:aws:iam::210987654321:root" }, Action = ["s3:GetObject"], '
    'Resource = "${aws_s3_bucket.prices.arn}/*" }'
)
OPENS_FOR_PARTNER = (
    '{ Effect = "Allow", Principal = { AWS = "arn:aws:iam::210987654321:root" }, Action = ["kms:Decrypt"], '
    'Resource = "*" }'
)
ARCHIVES = 'transition {\n      days          = 30\n      storage_class = "GLACIER"\n    }'
LOCK = """
resource "aws_s3_bucket_object_lock_configuration" "reports" {
  bucket = aws_s3_bucket.reports.id
  rule {
    default_retention {
      mode = "COMPLIANCE"
      years = 1
    }
  }
}
"""
NAT = """
resource "aws_eip" "nat" {
  domain = "vpc"
}
resource "aws_nat_gateway" "nat" {
  allocation_id = aws_eip.nat.id
  subnet_id     = aws_subnet.outside.id
}
resource "aws_route_table" "inside" {
  vpc_id = aws_vpc.net.id
  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.nat.id
  }
}
resource "aws_route_table_association" "inside_a" {
  subnet_id      = aws_subnet.inside_a.id
  route_table_id = aws_route_table.inside.id
}
"""
GITHUB = (
    '{ Effect = "Allow", Action = "sts:AssumeRoleWithWebIdentity", '
    "Principal = { Federated = aws_iam_openid_connect_provider.github.arn }, Condition = { "
    'StringEquals = { "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com" }, '
    'StringLike = { "token.actions.githubusercontent.com:sub" = "repo:acme/website:*" } } }'
)
PROVIDER = """
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}
"""
TO_CLOUDWATCH = """cloud_watch_logs_group_arn = "${aws_cloudwatch_log_group.trail.arn}:*"
  cloud_watch_logs_role_arn  = aws_iam_role.trail.arn"""
SHARED_KEY = (
    '{ Effect = "Allow", Principal = { AWS = "arn:aws:iam::456789012345:root" }, '
    'Action = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey*", "kms:DescribeKey"], Resource = "*" }'
)


def support() -> str:
    policies = ("AmazonEC2ReadOnlyAccess", "CloudWatchReadOnlyAccess")
    return 'resource "aws_iam_group" "support" {\n  name = "support"\n}\n' + "".join(
        f"""resource "aws_iam_group_policy_attachment" "{name.lower()}" {{
  group      = aws_iam_group.support.name
  policy_arn = "arn:aws:iam::aws:policy/{name}"
}}
"""
        for name in policies
    )


def developers() -> str:
    files = allow('"arn:aws:s3:::dev-sandbox-files/*"', "s3:GetObject", "s3:PutObject")
    return f"""
resource "aws_iam_group" "developers" {{
  name = "developers"
}}
resource "aws_iam_group_policy" "developers" {{
  group  = aws_iam_group.developers.name
  policy = jsonencode({{ Version = "2012-10-17", Statement = [{files}] }})
}}
resource "aws_iam_user" "people" {{
  for_each = toset(["anita", "bala"])
  name     = each.key
}}
resource "aws_iam_group_membership" "developers" {{
  name  = "developers"
  group = aws_iam_group.developers.name
  users = [for person in aws_iam_user.people : person.name]
}}
"""


def from_group(name: str) -> str:
    return f"security_groups = [aws_security_group.{name}.id]"


SOLUTIONS: dict[str, Callable[[], str]] = {
    "s3-01": lambda: bucket("exports", more=versions("exports") + expires("exports", 400)),
    "s3-02": lambda: bucket("footage", more=expires("footage", 30)),
    "s3-03": lambda: bucket("training"),
    "s3-04": lambda: bucket("raw", more=expires("raw", 7)) + bucket("clean"),
    "s3-05": lambda: bucket("contracts", more=versions("contracts")),
    "s3-06": lambda: ACCOUNT + key("prices", OPENS_FOR_PARTNER) + bucket("prices", PARTNER, own_key="prices"),
    "s3-07": lambda: bucket(
        "logs",
        service(LOGS, "s3:PutObject", resource='"${aws_s3_bucket.logs.arn}/*"'),
        plain=True,
        more=expires("logs", 180),
    ),
    "s3-08": lambda: bucket("dumps", more=expires("dumps", 730, ARCHIVES)),
    "s3-09": lambda: bucket("reports", more=versions("reports") + LOCK),
    "s3-10": lambda: bucket("avatars"),
    "s3-11": lambda: key("lab") + bucket("lab", own_key="lab", more=versions("lab")),
    "s3-12": lambda: (
        bucket("meetings")
        + role("uploader", assumed_by(EC2), allow('"${aws_s3_bucket.meetings.arn}/*"', "s3:PutObject"))
    ),
    "ec2-01": lambda: network(*INSIDE) + server("wiki"),
    "ec2-02": lambda: network(OUTSIDE, online=True) + server("home", ingress(443, EVERYONE), public=True),
    "ec2-03": lambda: network(*INSIDE) + server("jobs_a") + server("jobs_b"),
    "ec2-04": lambda: network(*INSIDE) + server("build", size=200),
    "ec2-05": lambda: network(OUTSIDE, online=True) + server("game", ingress(7777, EVERYONE, "udp"), public=True),
    "ec2-06": lambda: (
        network(*INSIDE) + role("reader", assumed_by(EC2), READS_RESEARCH) + server("lab", profile="reader")
    ),
    "ec2-07": lambda: (
        network(OUTSIDE, *INSIDE, online=True)
        + server("web", ingress(443, EVERYONE), public=True)
        + server("worker", ingress(8080, from_group("web")))
    ),
    "rds-01": lambda: network(*INSIDE) + database("shop", "mysql", more="backup_retention_period = 14"),
    "rds-02": lambda: network(*INSIDE) + database("tool", "postgres"),
    "rds-03": lambda: key("ledger") + network(*INSIDE) + database("ledger", "mariadb", own_key="ledger"),
    "rds-04": lambda: (
        network(*INSIDE) + database("main", "postgres", ingress(5432, "cidr_blocks = [aws_vpc.net.cidr_block]"))
    ),
    "rds-05": lambda: (
        network(OUTSIDE, *INSIDE, online=True)
        + server("web", ingress(443, EVERYONE), public=True)
        + database("shop", "mysql", ingress(3306, from_group("web")))
    ),
    "rds-06": lambda: (
        network(*INSIDE)
        + database("main", "postgres", more="backup_retention_period = 7")
        + """
resource "aws_db_instance" "copy" {
  identifier                 = "copy"
  replicate_source_db        = aws_db_instance.main.identifier
  instance_class             = "db.t4g.micro"
  storage_encrypted          = true
  multi_az                   = true
  auto_minor_version_upgrade = true
  deletion_protection        = true
  skip_final_snapshot        = true
}
"""
    ),
    "rds-07": lambda: network(*INSIDE) + database("visits", "postgres", more='engine_version = "16.4"'),
    "rds-08": lambda: (
        network(*INSIDE)
        + server("app_a")
        + server("app_b")
        + database("both", "postgres", ingress(5432, from_group("app_a")), ingress(5432, from_group("app_b")))
    ),
    "vpc-01": lambda: network(OUTSIDE, subnet("outside_b", 2, "b", online=True), *INSIDE, online=True),
    "vpc-02": lambda: network(OUTSIDE, *INSIDE, online=True).replace("us-east-1", "ap-southeast-1"),
    "vpc-03": lambda: network(*INSIDE),
    "vpc-04": lambda: network(cidr="10.20.0.0/16"),
    "vpc-05": lambda: network(OUTSIDE, *INSIDE, online=True) + NAT,
    "vpc-06": lambda: network() + group("office", ingress(443, 'cidr_blocks = ["203.0.113.0/24"]')),
    "iam-01": lambda: role("config", assumed_by(EC2), READS_CONFIG),
    "iam-02": support,
    "iam-03": lambda: (
        """
resource "aws_iam_account_password_policy" "all" {
  minimum_password_length   = 16
  password_reuse_prevention = 24
}
"""
    ),
    "iam-04": lambda: role(
        "auditors",
        assumed_by("arn:aws:iam::345678901234:root", "AWS"),
        more="""
resource "aws_iam_role_policy_attachment" "reads" {
  role       = aws_iam_role.auditors.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}
""",
    ),
    "iam-05": lambda: PROVIDER + role("deploy", GITHUB, allow('"arn:aws:s3:::web-assets-prod/*"', "s3:PutObject")),
    "iam-06": developers,
    "iam-07": lambda: role("backup", assumed_by(EC2), allow('"*"', "ec2:CreateSnapshot", "ec2:DeleteSnapshot")),
    "trail-01": lambda: trail(days=2557),
    "trail-02": trail,
    "trail-03": trail,
    "trail-04": trail,
    "trail-05": lambda: (
        trail(TO_CLOUDWATCH)
        + 'resource "aws_cloudwatch_log_group" "trail" {\n  retention_in_days = 90\n}\n'
        + role("trail", assumed_by(TRAIL), allow('"${aws_cloudwatch_log_group.trail.arn}:*"', "logs:PutLogEvents"))
    ),
    "kms-01": lambda: key("payroll"),
    "kms-02": lambda: (
        key("secrets")
        + 'resource "aws_kms_alias" "secrets" {\n  name = "alias/app-secrets"\n'
        + "  target_key_id = aws_kms_key.secrets.id\n}\n"
        + role("app", assumed_by(EC2), allow("aws_kms_key.secrets.arn", "kms:Decrypt"))
    ),
    "kms-03": lambda: key("data") + network(*INSIDE) + database("data", "postgres", own_key="data"),
    "kms-04": lambda: ACCOUNT + key("shared", SHARED_KEY),
    "kms-05": lambda: key("prod", more="deletion_window_in_days = 30") + key("test"),
}
